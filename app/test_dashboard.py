import pathlib
import tempfile

from fastapi.testclient import TestClient

from ytsys import taskqueue as q
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate

PAGES = ["/", "/channels", "/videos", "/tasks", "/publishing", "/analytics", "/system"]

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    q.enqueue(con, "script", "<script>alert(1)</script>")
    q.enqueue(con, "voice", "make_voice")
    con.execute("INSERT INTO channels(slug,name,niche) VALUES('a','Chan A','space')")
    con.execute("INSERT INTO videos(channel_id,title,format) VALUES(1,'<b>x</b>','short')")
    con.close()
    pause = td / "PAUSE"
    c = TestClient(create_app(db, pause, td / "backups", require_login=False))

    for p in PAGES:
        assert c.get(p).status_code == 200, p
    print("1 ok: all 7 pages load")

    assert "pending: 2" in c.get("/tasks").text
    assert "Chan A" in c.get("/channels").text
    print("2 ok: pages show real database content")

    v = c.get("/videos").text
    t = c.get("/tasks").text
    assert "<b>x</b>" not in v and "&lt;b&gt;x&lt;/b&gt;" in v
    assert "<script>alert(1)</script>" not in t
    print("3 ok: text from the database is escaped, not run as HTML")

    assert all(">%s<" % n in c.get("/").text for n in
               ["Overview", "Channels", "Videos", "Tasks", "Publishing", "Analytics", "System"])
    print("4 ok: navigation bar on the overview")

    c.post("/pause", follow_redirects=False)
    assert pause.exists() and "Pause is set" in c.get("/").text
    c.post("/resume", follow_redirects=False)
    assert not pause.exists()
    print("5 ok: pause and resume create and remove the PAUSE file")
print("ALL DASHBOARD CHECKS PASSED")
