import pathlib
import re
import tempfile

from fastapi.testclient import TestClient

from ytsys import auth
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate

BASE = "http://127.0.0.1"
PW = "correct horse battery"


def fake(messages, kind="fast"):
    return {"text": "ok", "model": "fake", "prompt_tokens": 1, "gen_tokens": 1,
            "tokens_per_s": 1.0, "load_s": 0.0, "total_s": 0.1, "num_ctx": 4096}


def token_of(html):
    m = re.search(r'<meta name="csrf" content="([^"]+)">', html)
    assert m, "no csrf meta tag"
    return m.group(1)


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    auth.create_user(con, "alice", PW)
    auth.create_user(con, "bob", PW)
    con.close()
    pause = td / "PAUSE"
    app = create_app(db, pause, td / "b", llm_chat=fake)
    c = TestClient(app, base_url=BASE)

    for p in ["/", "/channels", "/videos", "/tasks", "/publishing", "/analytics", "/ai", "/system"]:
        r = c.get(p, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login", p
    assert c.get("/api/chat/conversations", follow_redirects=False).status_code == 401
    assert c.get("/api/activity", follow_redirects=False).status_code == 401
    r = c.post("/pause", follow_redirects=False)
    assert r.status_code == 303 and not pause.exists()
    r = c.get("/login")
    assert r.status_code == 200 and "Sign in" in r.text
    print("1 ok: without a login every page redirects, data requests get 401, login page is open")

    a = c.post("/login", data={"username": "alice", "password": "nope nope nope"})
    b = c.post("/login", data={"username": "nobody", "password": "nope nope nope"})
    assert a.status_code == b.status_code == 401
    assert "Wrong username or password." in a.text and "Wrong username or password." in b.text
    print("2 ok: wrong password and unknown user get the same answer")

    r = c.post("/login", data={"username": "Alice", "password": PW}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    sc = r.headers["set-cookie"].lower()
    assert "yt_session=" in sc and "httponly" in sc and "samesite=strict" in sc
    old_cookie = c.cookies.get("yt_session")
    home = c.get("/")
    assert home.status_code == 200 and "__CSRF__" not in home.text
    tok = token_of(home.text)
    assert len(tok) > 20
    print("3 ok: login sets a protected cookie; pages load; the request token is filled in")

    assert c.post("/pause", follow_redirects=False).status_code == 403
    assert c.post("/pause", data={"csrf": "forged"}, follow_redirects=False).status_code == 403
    assert not pause.exists()
    assert c.post("/pause", data={"csrf": tok}, follow_redirects=False).status_code == 303
    assert pause.exists()
    assert c.post("/resume", data={"csrf": tok}, follow_redirects=False).status_code == 303
    assert not pause.exists()
    print("4 ok: Pause and Resume need the right token")

    H = {"X-YT": "1"}
    body = {"message": "hi", "model": "fast"}
    assert c.post("/api/chat", json=body, headers=H).status_code == 403
    assert c.post("/api/chat", json=body, headers={**H, "X-CSRF": "forged"}).status_code == 403
    r = c.post("/api/chat", json=body, headers={**H, "X-CSRF": tok})
    assert r.status_code == 200 and "job_id" in r.json()
    import time
    for _ in range(100):
        job = c.get("/api/chat/%d/status" % r.json()["conversation_id"], headers=H).json()["job"]
        if job and job["status"] != "running":
            break
        time.sleep(0.05)
    assert c.get("/ai").status_code == 200
    print("5 ok: chat needs the login and the token")

    h = home.headers
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and h["cache-control"] == "no-store"
    print("6 ok: security headers are on the pages")

    assert c.post("/logout", follow_redirects=False).status_code == 403
    r = c.post("/logout", data={"csrf": tok}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.get("/", follow_redirects=False).status_code == 303
    stolen = TestClient(app, base_url=BASE)
    stolen.cookies.set("yt_session", old_cookie)
    assert stolen.get("/", follow_redirects=False).status_code == 303
    print("7 ok: logout needs the token and ends the session on the server too")

    for i in range(5):
        c.post("/login", data={"username": "bob", "password": "bad guess %d" % i})
    r = c.post("/login", data={"username": "bob", "password": PW})
    assert r.status_code == 429 and "Too many" in r.text
    print("8 ok: 5 failures lock the account, even the right password is refused")

    con = connect(db)
    acts = {x[0] for x in con.execute("SELECT action FROM audit_log")}
    dump = " ".join(str(x[0]) for x in con.execute("SELECT detail_json FROM audit_log"))
    con.close()
    assert {"login_ok", "login_failed", "logout", "login_blocked_locked"} <= acts
    assert PW not in dump and "bad guess" not in dump
    print("9 ok: logins, failures and logouts are in the audit log, never passwords")
print("ALL LOGIN CHECKS PASSED")
