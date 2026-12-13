import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys

N, R, P = 2 ** 14, 8, 1
MAXMEM = 64 * 1024 * 1024
MIN_PASSWORD = 10
SESSION_HOURS = 12
MAX_FAILS = 5
LOCK_MINUTES = 15
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")
_dummy = None


def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=N, r=R, p=P,
                        dklen=32, maxmem=MAXMEM)
    return "scrypt$%d$%d$%d$%s$%s" % (N, R, P, salt.hex(), dk.hex())


def verify_password(password, stored):
    try:
        algo, n, r, p, salt, want = stored.split("$")
        if algo != "scrypt":
            return False
        want_b = bytes.fromhex(want)
        got = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt),
                             n=int(n), r=int(r), p=int(p), dklen=len(want_b),
                             maxmem=MAXMEM)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, want_b)


def _burn_time(password):
    """Spend the same time as a real check, so unknown users are not detectable by speed."""
    global _dummy
    if _dummy is None:
        _dummy = hash_password("dummy-password-for-timing")
    verify_password(password, _dummy)


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def audit(con, actor, action, detail=None):
    con.execute("INSERT INTO audit_log(actor, action, detail_json) VALUES(?,?,?)",
                (actor, action, json.dumps(detail) if detail else None))


def _check_new_password(password):
    if len(password or "") < MIN_PASSWORD:
        raise ValueError("password must be at least %d characters" % MIN_PASSWORD)


def create_user(con, username, password):
    username = (username or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise ValueError("username must be 3-32 characters: letters, digits, dot, dash, underscore")
    _check_new_password(password)
    try:
        con.execute("INSERT INTO users(username, password_hash) VALUES(?,?)",
                    (username, hash_password(password)))
    except sqlite3.IntegrityError:
        raise ValueError("that username already exists")
    audit(con, "system", "user_created", {"username": username})


def set_password(con, username, password):
    username = (username or "").strip().lower()
    _check_new_password(password)
    cur = con.execute("UPDATE users SET password_hash=? WHERE username=?",
                      (hash_password(password), username))
    if cur.rowcount == 0:
        raise ValueError("no such user")
    con.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE username=?)",
                (username,))
    audit(con, "system", "password_changed", {"username": username})


def _recent_fails(con, username):
    return con.execute(
        "SELECT COUNT(*) FROM login_attempts WHERE username=? AND success=0 "
        "AND created_at >= datetime('now', ?)",
        (username, "-%d minutes" % LOCK_MINUTES)).fetchone()[0]


def login(con, username, password):
    """Returns {'ok': True, token, csrf, ...} or {'ok': False, 'reason': 'invalid'|'locked'}."""
    username = (username or "").strip().lower()[:64]
    password = password or ""
    if _recent_fails(con, username) >= MAX_FAILS:
        _burn_time(password)
        audit(con, username or "anonymous", "login_blocked_locked")
        return {"ok": False, "reason": "locked"}
    row = con.execute("SELECT id, password_hash, disabled FROM users WHERE username=?",
                      (username,)).fetchone()
    good = False
    if row is not None and not row["disabled"]:
        good = verify_password(password, row["password_hash"])
    else:
        _burn_time(password)
    if not good:
        con.execute("INSERT INTO login_attempts(username, success) VALUES(?,0)", (username,))
        audit(con, username or "anonymous", "login_failed")
        return {"ok": False, "reason": "invalid"}
    con.execute("DELETE FROM login_attempts WHERE username=? AND success=0", (username,))
    con.execute("INSERT INTO login_attempts(username, success) VALUES(?,1)", (username,))
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    con.execute(
        "INSERT INTO sessions(token_hash, user_id, csrf, expires_at) "
        "VALUES(?,?,?, datetime('now', ?))",
        (_hash_token(token), row["id"], csrf, "+%d hours" % SESSION_HOURS))
    audit(con, username, "login_ok")
    return {"ok": True, "token": token, "csrf": csrf,
            "user_id": row["id"], "username": username}


def validate_session(con, token):
    if not token:
        return None
    row = con.execute(
        "SELECT s.user_id, s.csrf, u.username, u.disabled FROM sessions s "
        "JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash=? AND s.expires_at > datetime('now')",
        (_hash_token(token),)).fetchone()
    if row is None or row["disabled"]:
        return None
    return {"user_id": row["user_id"], "username": row["username"], "csrf": row["csrf"]}


def logout(con, token):
    sess = validate_session(con, token)
    con.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token or ""),))
    if sess:
        audit(con, sess["username"], "logout")


def check_csrf(session, supplied):
    return bool(session) and bool(supplied) and hmac.compare_digest(session["csrf"], supplied)


def cleanup(con):
    con.execute("DELETE FROM sessions WHERE expires_at <= datetime('now')")
    con.execute("DELETE FROM login_attempts WHERE created_at < datetime('now', '-1 day')")


def _cli():
    from .db import connect, migrate
    if len(sys.argv) < 2 or sys.argv[1] not in ("create-user", "set-password"):
        print("usage: python -m ytsys.auth create-user | set-password")
        return
    con = connect()
    migrate(con)
    username = input("Username: ").strip()
    pw = getpass.getpass("Password (min %d characters, typing is hidden): " % MIN_PASSWORD)
    if pw != getpass.getpass("Repeat password: "):
        print("Passwords did not match. Nothing was changed.")
        return
    try:
        (create_user if sys.argv[1] == "create-user" else set_password)(con, username, pw)
        print("Done.")
    except ValueError as err:
        print("Not done:", err)


if __name__ == "__main__":
    _cli()
