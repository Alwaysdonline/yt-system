import pathlib
import tempfile

from fastapi.testclient import TestClient

from ytsys import taskqueue as q
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    q.enqueue(con, "script", "<script>alert(1)</script>")
    q.enqueue(con, "voice", "make_voice")
    con.close()
    pause = td / "PAUSE"
    c = TestClient(create_app(db, pause, td / "backups"))

    r = c.get("/")
    assert r.status_code == 200 and "pending: 2" in r.text
    print("1 ok: page loads and shows queue counts")
    assert "<script>alert(1)</script>" not in r.text and "&lt;script&gt;" in r.text
    print("2 ok: task text is escaped, not run as HTML")

    c.post("/pause", follow_redirects=False)
    assert pause.exists() and "PAUSED" in c.get("/").text
    c.post("/resume", follow_redirects=False)
    assert not pause.exists()
    print("3 ok: pause and resume create and remove the PAUSE file")
print("ALL DASHBOARD CHECKS PASSED")
