from ytsys import auth
from ytsys.db import connect, migrate


def fails(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return True
    return False


con = connect(":memory:")
print("applied:", migrate(con))

h1 = auth.hash_password("correct horse battery")
h2 = auth.hash_password("correct horse battery")
assert h1 != h2 and "correct horse" not in h1
assert auth.verify_password("correct horse battery", h1)
assert not auth.verify_password("wrong password!!", h1)
print("1 ok: salted hash, never plain text, verifies only the right password")

auth.create_user(con, "Alice", "correct horse battery")
assert fails(auth.create_user, con, "bob", "short")
assert fails(auth.create_user, con, "a b", "correct horse battery")
assert fails(auth.create_user, con, "alice", "another long password")
print("2 ok: weak password, bad username and duplicate username refused")

r = auth.login(con, "alice", "correct horse battery")
assert r["ok"] and r["username"] == "alice"
assert con.execute("SELECT COUNT(*) FROM sessions WHERE token_hash=?", (r["token"],)).fetchone()[0] == 0
print("3 ok: login works; the raw session token is not stored")

a = auth.login(con, "alice", "wrong password 1")
b = auth.login(con, "nobody", "wrong password 1")
assert a == b == {"ok": False, "reason": "invalid"}
print("4 ok: wrong password and unknown user look identical")

tok = r["token"]
s = auth.validate_session(con, tok)
assert s and s["username"] == "alice"
assert auth.validate_session(con, "garbage") is None
assert auth.check_csrf(s, r["csrf"]) and not auth.check_csrf(s, "forged") and not auth.check_csrf(s, "")
con.execute("UPDATE sessions SET expires_at = datetime('now', '-1 minute')")
assert auth.validate_session(con, tok) is None
r2 = auth.login(con, "alice", "correct horse battery")
auth.logout(con, r2["token"])
assert auth.validate_session(con, r2["token"]) is None
print("5 ok: session check, forged token, expiry and logout, and the forgery token")

for i in range(5):
    auth.login(con, "alice", "bad guess %d" % i)
locked = auth.login(con, "alice", "correct horse battery")
assert locked == {"ok": False, "reason": "locked"}
con.execute("UPDATE login_attempts SET created_at = datetime('now', '-20 minutes')")
assert auth.login(con, "alice", "correct horse battery")["ok"]
print("6 ok: 5 failures lock the account, even the right password is refused, then it unlocks")

actions = {x[0] for x in con.execute("SELECT action FROM audit_log")}
assert {"login_ok", "login_failed", "login_blocked_locked", "logout", "user_created"} <= actions
dump = " ".join(str(x[0]) for x in con.execute("SELECT detail_json FROM audit_log"))
assert "correct horse" not in dump and "bad guess" not in dump
print("7 ok: audit log records events and never passwords")

con.execute("UPDATE users SET disabled=1 WHERE username='alice'")
assert auth.login(con, "alice", "correct horse battery")["ok"] is False
con.execute("UPDATE users SET disabled=0 WHERE username='alice'")
live = auth.login(con, "alice", "correct horse battery")
auth.set_password(con, "alice", "a brand new password")
assert auth.validate_session(con, live["token"]) is None
assert auth.login(con, "alice", "a brand new password")["ok"]
print("8 ok: disabled users cannot log in; changing a password ends old sessions")
print("ALL AUTH CHECKS PASSED")
