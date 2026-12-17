import datetime
import pathlib
import sqlite3
import tempfile

from ytsys import approval as ap
from ytsys import factsheet as fs
from ytsys.db import connect, migrate


def future():
    t = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)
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
    except sqlite3.DatabaseError as e:
        return str(e)
    raise AssertionError("should have been blocked: " + sql[:70])


def perr(text):
    try:
        fs.parse(text)
    except fs.FactSheetError as e:
        return str(e)
    raise AssertionError("expected the fact sheet to be refused")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    td = pathlib.Path(td)
    data = td / "data"
    (data / "videos").mkdir(parents=True)
    (data / "videos" / "v.mp4").write_bytes(b"v" * 100)
    (data / "videos" / "t.png").write_bytes(b"t" * 10)
    con = connect(td / "t.db")
    print("applied:", migrate(con))
    arctic = con.execute("SELECT id, cleared, commercial_use, settings_json FROM licence_ledger "
                         "WHERE kind='voice' AND name='en_US-arctic-medium'").fetchone()
    assert arctic and arctic["cleared"] == 0 and arctic["commercial_use"] == "unknown"
    assert '"speaker":0' in arctic["settings_json"]
    aid = arctic["id"]
    print("1 ok: arctic is in the ledger as NOT cleared, with speaker 0")

    blocked(con, "UPDATE licence_ledger SET cleared=1 WHERE id=%d" % aid)
    blocked(con, "INSERT INTO licence_ledger(kind,name,licence,commercial_use,cleared) "
                 "VALUES('font','x','y','unknown',1)")
    print("2 ok: nothing can be marked cleared unless commercial use is confirmed")

    con.execute("INSERT INTO channels(slug,name) VALUES('a','A')")
    con.execute("INSERT INTO videos(channel_id,title,format) VALUES(1,'Real','short')")
    con.execute("INSERT INTO videos(channel_id,title,format) VALUES(1,'Demo','short')")
    META = {"title": "t", "description": "d", "tags": [], "script": "s", "sources": [], "licences": [],
            "ledger_ids": [aid]}
    FILES = {"video": "videos/v.mp4", "thumbnail": "videos/t.png"}
    v1 = ap.create_version(con, 1, META, FILES, data)
    msg = err(ap.decide, con, 1, v1, "approved", confirm="APPROVE", publish_at=future(), data_dir=data)
    assert "not cleared" in msg and "en_US-arctic-medium" in msg
    assert con.execute("SELECT status FROM videos WHERE id=1").fetchone()[0] == "awaiting_approval"
    v2 = ap.create_version(con, 2, dict(META, demo=True), FILES, data)
    ap.decide(con, 2, v2, "approved", confirm="APPROVE", publish_at=future(), data_dir=data)
    print("3 ok: a real video with an uncleared voice cannot be approved; a demo can")

    h = con.execute("SELECT content_hash FROM video_versions WHERE id=?", (v1,)).fetchone()[0]
    con.execute("INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision,publish_at) "
                "VALUES(1,1,?,?,'approved','2030-01-01T00:00:00Z')", (v1, h))
    pub = "INSERT INTO publications(channel_id,video_id,version_id,content_hash) VALUES(1,1,%d,'%s')" % (v1, h)
    assert "not cleared" in blocked(con, pub)
    print("4 ok: even with an approval forced in, the database refuses to publish an uncleared asset")

    con.execute("UPDATE licence_ledger SET commercial_use='yes', cleared=1 WHERE id=?", (aid,))
    con.execute(pub)
    print("5 ok: once the ledger confirms commercial use, the same video can be queued")
    con.close()

GOOD = """title: Venus: Spinning Slower Than It Orbits
tone: friendly and clear
---
fact: One full rotation of Venus takes about 243 Earth days, which is longer than the 225 Earth days it takes to orbit the Sun.
source: https://science.nasa.gov/venus/venus-facts/
---
fact: Venus has thousands of volcanoes dotting its surface.
source: https://science.nasa.gov/venus/venus-facts/
---
fact: Venus has no natural moons, making it one of only two planets without one.
source: https://science.nasa.gov/venus/venus-facts/
"""
s = fs.parse(GOOD)
assert s["title"] == "Venus: Spinning Slower Than It Orbits" and len(s["facts"]) == 3
assert s["tone"] == "friendly and clear" and s["facts"][2]["source"].startswith("https://")
assert fs.parse("\ufeff" + GOOD)["title"] == s["title"]
assert any("absolute claim" in w for w in s["warnings"])
print("6 ok: a good fact sheet parses, a title with a colon works, and absolute wording is flagged")

assert "placeholder" in perr(GOOD.replace("Venus has thousands", "<write a fact> thousands"))
assert "missing 'source:'" in perr(GOOD.replace("source: https://science.nasa.gov/venus/venus-facts/\n---\nfact: Venus has thousands", "---\nfact: Venus has thousands", 1))
assert "link starting with http" in perr(GOOD.replace("https://science.nasa.gov/venus/venus-facts/", "nasa.gov", 1))
assert "at least 3 facts" in perr(GOOD.split("---\nfact: Venus has no natural")[0])
assert "duplicates" in perr(GOOD + "---\nfact: Venus has thousands of volcanoes dotting its surface.\nsource: https://example.org/x\n")
assert "title is missing" in perr(GOOD.replace("title: Venus: Spinning Slower Than It Orbits", "tone: ok", 1))
print("7 ok: placeholders, missing or non-link sources, too few facts, duplicates and a missing title are refused")

OPINIONATED = GOOD.replace("Venus has thousands of volcanoes dotting its surface.",
                           "Venus has the most amazing volcanoes anywhere.")
assert any("opinion wording" in w for w in fs.parse(OPINIONATED)["warnings"])
print("8 ok: opinion wording is flagged")
print("ALL LEDGER AND FACT SHEET CHECKS PASSED")
