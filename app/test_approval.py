import datetime
import pathlib
import re
import tempfile

from fastapi.testclient import TestClient

from ytsys import approval as ap
from ytsys import auth
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate


def future(days=2):
    t = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=days)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def err(fn, *a, **k):
    try:
        fn(*a, **k)
    except ap.ApprovalError as e:
        return str(e)
    raise AssertionError("expected a refusal")


def blocked(con, sql):
    try:
        con.execute(sql)
    except Exception as e:
        return str(e)
    raise AssertionError("should have been blocked: " + sql[:70])


def status(con, vid):
    return con.execute("SELECT status FROM videos WHERE id=?", (vid,)).fetchone()[0]


def pub(con, vid, ver):
    h = con.execute("SELECT content_hash FROM video_versions WHERE id=?", (ver,)).fetchone()[0]
    return ("INSERT INTO publications(channel_id,video_id,version_id,content_hash) "
            "VALUES(1,%d,%d,'%s')" % (vid, ver, h))


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    td = pathlib.Path(td)
    data = td / "data"
    (data / "videos").mkdir(parents=True)
    vfile, tfile = data / "videos" / "v.mp4", data / "videos" / "t.png"
    vfile.write_bytes(b"video-bytes-" * 50)
    tfile.write_bytes(b"png-bytes-" * 10)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    con.execute("INSERT INTO channels(slug,name) VALUES('a','Chan A')")
    for n in range(1, 8):
        con.execute("INSERT INTO videos(channel_id,title,format) VALUES(1,?, 'short')", ("V%d" % n,))
    META = {"title": "A title", "description": "d", "tags": ["x"], "script": "words",
            "sources": [{"title": "S", "url": "https://example.org", "note": "n"}],
            "licences": [{"asset": "a", "licence": "own work"}], "claims_flagged": ["check this"]}
    FILES = {"video": "videos/v.mp4", "thumbnail": "videos/t.png"}

    v1 = ap.create_version(con, 1, META, FILES, data)
    assert ap.verify_version(con, v1, data) == (True, "ok")
    vfile.write_bytes(vfile.read_bytes() + b"x")
    ok, why = ap.verify_version(con, v1, data)
    assert not ok and "changed" in why
    vfile.write_bytes(vfile.read_bytes()[:-1])
    assert ap.verify_version(con, v1, data)[0] and status(con, 1) == "awaiting_approval"
    print("1 ok: a version gets a fingerprint; a changed file is detected")

    D = {"data_dir": data}
    assert "APPROVE" in err(ap.decide, con, 1, v1, "approved", confirm="approve", publish_at=future(), **D)
    assert "APPROVE" in err(ap.decide, con, 1, v1, "approved", confirm="", publish_at=future(), **D)
    assert "at least" in err(ap.decide, con, 1, v1, "approved", confirm="APPROVE", publish_at=future(0), **D)
    assert "valid" in err(ap.decide, con, 1, v1, "approved", confirm="APPROVE", publish_at="soon", **D)
    assert status(con, 1) == "awaiting_approval"
    assert con.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 0
    res = ap.decide(con, 1, v1, "approved", confirm="APPROVE", publish_at=future(), actor="alice", **D)
    assert status(con, 1) == "approved" and res["publish_at"].endswith("Z")
    row = con.execute("SELECT decision, publish_at, method FROM approvals").fetchone()
    assert row[0] == "approved" and row[1] == res["publish_at"] and "APPROVE" in row[2]
    assert {"version_created", "decision_approved"} <= {r[0] for r in con.execute("SELECT action FROM audit_log")}
    print("2 ok: approval needs the typed word and a valid future time, and is recorded with the time")

    con.execute(pub(con, 1, v1))
    assert "queue" in err(ap.decide, con, 1, v1, "rejected", note="too late", **D)
    print("3 ok: with a matching approval the video can be queued, and then it can no longer be changed")

    d2 = ap.create_version(con, 2, dict(META, demo=True), FILES, data)
    ap.decide(con, 2, d2, "approved", confirm="APPROVE", publish_at=future(), **D)
    assert "demo" in blocked(con, pub(con, 2, d2)).lower()
    print("4 ok: a demo video can be approved but can never be published")

    a = ap.create_version(con, 3, META, FILES, data)
    ap.decide(con, 3, a, "approved", confirm="APPROVE", publish_at=future(), **D)
    b = ap.create_version(con, 3, dict(META, title="Changed"), FILES, data)
    assert b != a and status(con, 3) == "awaiting_approval"
    assert "newer" in err(ap.decide, con, 3, a, "approved", confirm="APPROVE", publish_at=future(), **D)
    assert "latest" in blocked(con, pub(con, 3, a))
    assert "approval" in blocked(con, pub(con, 3, b))
    print("5 ok: a new version voids the old approval; only the latest approved version can be published")

    a = ap.create_version(con, 4, META, FILES, data)
    assert "note" in err(ap.decide, con, 4, a, "rejected", **D).lower()
    ap.decide(con, 4, a, "approved", confirm="APPROVE", publish_at=future(), **D)
    ap.decide(con, 4, a, "rejected", note="changed my mind", **D)
    assert status(con, 4) == "rejected" and "approval" in blocked(con, pub(con, 4, a))
    b = ap.create_version(con, 4, dict(META, title="Fixed"), FILES, data)
    ap.decide(con, 4, b, "changes_requested", note="shorten the intro", **D)
    assert status(con, 4) == "scripted"
    print("6 ok: reject and request-changes need a note; rejecting after approving blocks publishing")

    a = ap.create_version(con, 5, META, FILES, data)
    vfile.write_bytes(vfile.read_bytes() + b"!")
    assert "changed" in err(ap.decide, con, 5, a, "approved", confirm="APPROVE", publish_at=future(), **D)
    vfile.write_bytes(vfile.read_bytes()[:-1])
    assert status(con, 5) == "awaiting_approval"
    (td / "outside.mp4").write_bytes(b"x")
    assert "outside" in err(ap.create_version, con, 5, META, {"video": "../outside.mp4"}, data)
    print("7 ok: a file changed after review cannot be approved; paths outside the data folder are refused")

    v6 = ap.create_version(con, 6, dict(META, title="<b>Real</b> title"), FILES, data)
    c = TestClient(create_app(db, td / "PAUSE", td / "b", require_login=False, data_dir=data),
                   base_url="http://127.0.0.1")
    page = c.get("/videos/6")
    assert page.status_code == 200 and "&lt;b&gt;Real&lt;/b&gt; title" in page.text and "<b>Real</b>" not in page.text
    assert "/media/%d/video" % v6 in page.text
    assert page.text.count('role="tab"') == 5 and 'role="tabpanel"' in page.text
    assert "Files match the fingerprint" in page.text and 'id="panel-decision"' in page.text
    assert c.get("/media/%d/video" % v6).content == vfile.read_bytes()
    assert c.get("/media/%d/other" % v6).status_code == 404
    assert c.get("/media/9999/video").status_code == 404 and c.get("/videos/999").status_code == 404
    print("8 ok: the review page escapes text, serves the preview files, and refuses unknown ones")

    body = {"version_id": v6, "decision": "approved", "confirm": "yes", "publish_at": future()}
    r = c.post("/videos/6/decide", data=body)
    assert r.status_code == 400 and "Type the word APPROVE" in r.text and status(con, 6) == "awaiting_approval"
    assert "data-error" in r.text
    r = c.post("/videos/6/decide", data=dict(body, confirm="APPROVE"), follow_redirects=False)
    assert r.status_code == 303 and status(con, 6) == "approved"
    assert "Approved for publishing at" in c.get("/videos/6").text
    print("9 ok: a wrong confirmation is refused with a message; the right one approves and shows the schedule")

    v7 = ap.create_version(con, 7, META, FILES, data)
    PW = "correct horse battery"
    auth.create_user(con, "alice", PW)
    c2 = TestClient(create_app(db, td / "PAUSE", td / "b", data_dir=data), base_url="http://127.0.0.1")
    body = {"version_id": v7, "decision": "approved", "confirm": "APPROVE", "publish_at": future()}
    assert c2.get("/videos/7", follow_redirects=False).status_code == 303
    assert c2.get("/media/%d/video" % v7, follow_redirects=False).status_code == 303
    assert c2.post("/videos/7/decide", data=body, follow_redirects=False).status_code == 303
    assert status(con, 7) == "awaiting_approval"
    c2.post("/login", data={"username": "alice", "password": PW})
    tok = re.search(r'name="csrf" value="([^"]+)"', c2.get("/videos/7").text).group(1)
    assert c2.post("/videos/7/decide", data=body, follow_redirects=False).status_code == 403
    assert c2.post("/videos/7/decide", data=dict(body, csrf="forged"), follow_redirects=False).status_code == 403
    assert status(con, 7) == "awaiting_approval"
    assert c2.post("/videos/7/decide", data=dict(body, csrf=tok), follow_redirects=False).status_code == 303
    assert status(con, 7) == "approved"
    who = con.execute("SELECT actor FROM audit_log WHERE action='decision_approved' ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert who == "alice"
    print("10 ok: without a login or the request token nothing can be approved; the audit log names who approved")
    con.close()
print("ALL APPROVAL CHECKS PASSED")
