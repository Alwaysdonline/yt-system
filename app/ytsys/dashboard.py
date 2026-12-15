import json
import os
import pathlib
import shutil
import sqlite3
import threading
import urllib.request

import psutil
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from . import aipage, approval, auth, llm, reviewpage
from .db import DB_PATH, connect, migrate
from .llm import LLMUnavailable
from .ui import Raw, chip, e, grid, layout, login_form, panel, section, table, tile
from .worker import PAUSE_FILE

BACKUP_DIR = pathlib.Path(r"C:\yt-backups")
SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; "
        "form-action 'self'; base-uri 'none'"),
}


def _disk_tile(label, path):
    try:
        u = shutil.disk_usage(path)
        return tile(label, "%.0f GB" % (u.free / 1e9), "free of %.0f GB" % (u.total / 1e9))
    except OSError:
        return tile(label, "n/a", "")


def _resources():
    return grid(
        tile("Processor", "%.0f%%" % psutil.cpu_percent(interval=0.2), "in use"),
        tile("Memory", "%.0f%%" % psutil.virtual_memory().percent, "in use"),
        _disk_tile("Drive D", "D:\\"), _disk_tile("Drive C", "C:\\"))


def _ollama():
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.5).read()
    except Exception:
        return "Not reachable", "Start the Ollama app to use local models."
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=1.5) as r:
            names = [m.get("name", "?") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        return "Running", ("Loaded now: " + ", ".join(names)) if names else "No model loaded right now"
    except Exception:
        return "Running", ""


def worker_view(hb, paused):
    """(value, detail) for the Worker tile, from the newest heartbeat row (or None)."""
    if hb is None:
        value, sub = "Not running", "No worker has started yet. Start it with: python -m ytsys.worker"
    elif hb["state"] == "stopped":
        value, sub = "Stopped", "The worker shut down cleanly."
    elif hb["age"] > 30:
        value, sub = "Not responding", "No heartbeat for %d s. It may have crashed or the PC slept." % hb["age"]
    elif paused or hb["state"] == "paused":
        value, sub = "Paused", "No new tasks start until you resume."
    elif hb["current_task"]:
        value, sub = "Running", "Working on task #%s" % hb["current_task"]
    else:
        value, sub = "Running", "Idle, waiting for tasks"
    if paused and value in ("Not running", "Stopped", "Not responding"):
        sub += " Pause is set."
    return value, sub


class ChatIn(BaseModel):
    conversation_id: int | None = None
    message: str
    model: str = "fast"


def _chat_rows(con, cid):
    return [dict(r) for r in con.execute(
        "SELECT role, content, model, prompt_tokens, gen_tokens, tokens_per_s, "
        "load_s, total_s, num_ctx, created_at FROM chat_messages "
        "WHERE conversation_id=? ORDER BY id", (cid,))]


def create_app(db_path=DB_PATH, pause_file=PAUSE_FILE, backup_dir=BACKUP_DIR,
               allowed_hosts=("127.0.0.1", "localhost"), llm_chat=None,
               require_login=True, cookie_secure=False, data_dir=None):
    app = FastAPI(title="YT System")
    ddir = pathlib.Path(data_dir) if data_dir else approval.DATA_DIR
    extra_hosts = [h.strip() for h in os.environ.get("YT_ALLOWED_HOSTS", "").split(",") if h.strip()]
    allowed_hosts = tuple(allowed_hosts) + tuple(extra_hosts)
    pause_file = pathlib.Path(pause_file)
    backup_dir = pathlib.Path(backup_dir)
    boot = connect(db_path)
    migrate(boot)
    boot.execute(
        "UPDATE chat_jobs SET status='interrupted', finished_at=datetime('now'), "
        "error='The server restarted before the reply finished.' WHERE status='running'")
    boot.close()

    def rows(sql, params=()):
        con = connect(db_path)
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    @app.get("/", response_class=HTMLResponse)
    def overview():
        tasks = rows("SELECT status, COUNT(*) FROM tasks GROUP BY status")
        tmap = {r[0]: r[1] for r in tasks}
        vids = {r[0]: r[1] for r in rows("SELECT status, COUNT(*) FROM videos GROUP BY status")}
        nch = rows("SELECT COUNT(*) FROM channels WHERE status='active'")[0][0]
        paused = pause_file.exists()
        hbrows = rows(
            "SELECT worker, state, current_task, "
            "CAST(strftime('%s','now') AS INTEGER) - CAST(strftime('%s', last_seen) AS INTEGER) AS age "
            "FROM worker_heartbeat ORDER BY last_seen DESC LIMIT 1")
        wv, ws = worker_view(dict(hbrows[0]) if hbrows else None, paused)
        summary = ", ".join("%s: %d" % (r[0], r[1]) for r in tasks) or "empty"
        btn = ("<form method='post' action='/%s'><input type='hidden' name='csrf' value='__CSRF__'><button class='btn primary'>%s</button></form>"
               % ("resume" if paused else "pause", "Resume" if paused else "Pause"))
        body = grid(
            tile("Awaiting your approval", vids.get("awaiting_approval", 0), "videos",
                 "<a href='/videos'>Review videos</a>"),
            tile("Active channels", nch, "channels"),
            tile("Queue", tmap.get("pending", 0) + tmap.get("running", 0), summary),
            tile("Worker", wv, ws, btn))
        body += section("This computer") + _resources()
        return layout("Overview", body, "/", refresh=True)

    @app.get("/channels", response_class=HTMLResponse)
    def channels():
        data = rows(
            "SELECT c.id, c.slug, c.name, c.platform, c.niche, c.status, "
            "(SELECT COUNT(*) FROM videos v WHERE v.channel_id = c.id) "
            "FROM channels c ORDER BY c.id")
        out = [(r[0], r[1], r[2], r[3], r[4], chip(r[5]), r[6]) for r in data]
        return layout("Channels", table(
            ["id", "slug", "name", "platform", "niche", "status", "videos"],
            out, "No channels yet."), "/channels")

    @app.get("/videos", response_class=HTMLResponse)
    def videos():
        data = rows(
            "SELECT v.id, c.name, v.title, v.format, v.status, v.updated_at "
            "FROM videos v JOIN channels c ON c.id = v.channel_id "
            "ORDER BY v.id DESC LIMIT 100")
        out = [(r[0], r[1], Raw('<a href="/videos/%d">%s</a>' % (r[0], e(r[2]))), r[3], chip(r[4]), r[5])
               for r in data]
        return layout("Videos", table(
            ["id", "channel", "title", "format", "stage", "updated"],
            out, "No videos yet."), "/videos")

    @app.get("/tasks", response_class=HTMLResponse)
    def tasks():
        counts = rows("SELECT status, COUNT(*) FROM tasks GROUP BY status")
        data = rows(
            "SELECT id, agent, kind, status, attempts, error, updated_at "
            "FROM tasks ORDER BY id DESC LIMIT 100")
        from .ui import e
        body = panel("<b>Queue summary:</b> %s" % (
            e(", ".join("%s: %d" % (r[0], r[1]) for r in counts)) or "empty"))
        body += table(
            ["id", "agent", "kind", "status", "tries", "error", "updated"],
            [(r[0], r[1], r[2], chip(r[3]), r[4], (r[5] or "")[:150], r[6]) for r in data],
            "No tasks yet.")
        return layout("Tasks", body, "/tasks", refresh=True)

    @app.get("/publishing", response_class=HTMLResponse)
    def publishing():
        data = rows(
            "SELECT p.id, c.name, v.title, p.privacy_status, p.publish_at, p.status, p.error "
            "FROM publications p JOIN videos v ON v.id = p.video_id "
            "JOIN channels c ON c.id = p.channel_id ORDER BY p.id DESC LIMIT 100")
        body = panel("Nothing is published without a matching approval for that exact video.")
        body += table(
            ["id", "channel", "title", "privacy", "scheduled for", "status", "error"],
            [(r[0], r[1], r[2], r[3], r[4], chip(r[5]), r[6]) for r in data],
            "No publications yet.")
        return layout("Publishing", body, "/publishing")

    @app.get("/analytics", response_class=HTMLResponse)
    def analytics():
        return layout("Analytics", panel(
            "No analytics data yet. This page will show measured results once the "
            "analytics agent exists and channels have published videos."), "/analytics")

    @app.get("/system", response_class=HTMLResponse)
    def system():
        state, detail = _ollama()
        used = rows("SELECT COALESCE(SUM(amount), 0) FROM service_usage "
                    "WHERE service='kaggle_gpu' AND created_at >= datetime('now', '-7 days')")[0][0] / 3600.0
        db_kb = pathlib.Path(db_path).stat().st_size / 1024
        body = _resources()
        body += section("Services") + grid(
            tile("Local models (Ollama)", state, detail),
            tile("Database", "%.0f KB" % db_kb, "system.db"),
            tile("Kaggle, last 7 days", "%.2f h" % used, "wall-clock, includes queue time"))
        zips = sorted(backup_dir.glob("yt-backup-*.zip"))[-7:] if backup_dir.exists() else []
        body += section("Backups, latest 7") + table(
            ["file", "size (KB)"],
            [(z.name, round(z.stat().st_size / 1024, 1)) for z in reversed(zips)],
            "No backups found.")
        body += section("External services") + table(
            ["service", "state", "detail", "weekly limit", "unit", "updated"],
            [(r[0], chip(r[1]), r[2], r[3], r[4], r[5]) for r in rows(
                "SELECT service, state, detail, weekly_limit, limit_unit, updated_at "
                "FROM service_status ORDER BY service")], "No services recorded yet.")
        body += section("Database migrations applied") + table(
            ["version", "name", "applied at"],
            [tuple(r) for r in rows(
                "SELECT version, name, applied_at FROM schema_migrations ORDER BY version")])
        return layout("System", body, "/system", refresh=True)

    PUBLIC = {"/login"}

    @app.middleware("http")
    async def gate(request: Request, call_next):
        request.state.session = None
        if require_login:
            con = connect(db_path)
            try:
                request.state.session = auth.validate_session(con, request.cookies.get("yt_session"))
            finally:
                con.close()
            path = request.url.path
            if request.state.session is None and path not in PUBLIC:
                if path.startswith("/api/"):
                    return JSONResponse(status_code=401, content={"detail": "Please log in again."},
                                        headers={"Cache-Control": "no-store"})
                return RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        final = response
        if response.headers.get("content-type", "").startswith("text/html"):
            raw = b"".join([chunk async for chunk in response.body_iterator])
            sess = request.state.session
            raw = raw.replace(b"__CSRF__", (sess["csrf"] if sess else "").encode("ascii"))
            final = Response(content=raw, status_code=response.status_code, media_type="text/html")
            for k, v in response.raw_headers:
                if k.lower() not in (b"content-length", b"content-type"):
                    final.raw_headers.append((k, v))
        for k, v in SECURITY_HEADERS.items():
            final.headers[k] = v
        return final

    def need_csrf(request, supplied):
        if require_login and not auth.check_csrf(request.state.session, supplied):
            raise HTTPException(status_code=403, detail="Invalid request token.")

    @app.get("/login", response_class=HTMLResponse)
    def login_get(request: Request):
        if request.state.session:
            return RedirectResponse("/", status_code=303)
        return login_form()

    @app.post("/login")
    def login_post(request: Request, username: str = Form(""), password: str = Form("")):
        con = connect(db_path)
        try:
            auth.cleanup(con)
            res = auth.login(con, username, password)
        finally:
            con.close()
        if not res["ok"]:
            if res["reason"] == "locked":
                return login_form("Too many failed attempts. Try again in %d minutes." % auth.LOCK_MINUTES, 429)
            return login_form("Wrong username or password.", 401)
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie("yt_session", res["token"], max_age=auth.SESSION_HOURS * 3600,
                        httponly=True, samesite="strict", secure=cookie_secure, path="/")
        return resp

    @app.post("/logout")
    def logout_post(request: Request, csrf: str = Form("")):
        need_csrf(request, csrf)
        con = connect(db_path)
        try:
            auth.logout(con, request.cookies.get("yt_session"))
        finally:
            con.close()
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie("yt_session", path="/")
        return resp

    chat_fn = llm_chat or llm.chat_stats

    def guard(request: Request):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        if host not in allowed_hosts:
            raise HTTPException(status_code=403, detail="This address is not allowed.")
        if request.method != "GET" and request.headers.get("x-yt") != "1":
            raise HTTPException(status_code=403, detail="Missing request header.")
        if request.method != "GET":
            need_csrf(request, request.headers.get("x-csrf"))

    @app.get("/ai", response_class=HTMLResponse, dependencies=[Depends(guard)])
    def ai_page():
        con = connect(db_path)
        try:
            recent = con.execute(
                "SELECT model, tokens_per_s FROM chat_messages WHERE role='assistant' "
                "AND tokens_per_s IS NOT NULL ORDER BY id DESC LIMIT 20").fetchall()
            last = con.execute(
                "SELECT tokens_per_s, prompt_tokens, gen_tokens, num_ctx FROM chat_messages "
                "WHERE role='assistant' AND model IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
            events = [tuple(r) for r in con.execute(aipage.EVENTS_SQL)]
        finally:
            con.close()
        page = aipage.body(aipage.ollama_status(),
                           aipage.speed_summary([(r[0], r[1]) for r in recent]),
                           dict(last) if last else None, events)
        return layout("AI", page, "/ai")

    @app.get("/api/activity", dependencies=[Depends(guard)])
    def api_activity():
        con = connect(db_path)
        try:
            keys = ("created_at", "task_id", "agent", "kind", "event", "detail")
            return {"events": [dict(zip(keys, tuple(r))) for r in con.execute(aipage.EVENTS_SQL)]}
        finally:
            con.close()

    @app.get("/api/chat/conversations", dependencies=[Depends(guard)])
    def api_conversations():
        con = connect(db_path)
        try:
            return {"conversations": [dict(r) for r in con.execute(
                "SELECT id, title, updated_at FROM chat_conversations "
                "ORDER BY updated_at DESC, id DESC LIMIT 100")]}
        finally:
            con.close()

    @app.get("/api/chat/{cid}", dependencies=[Depends(guard)])
    def api_chat_get(cid: int):
        con = connect(db_path)
        try:
            if not con.execute("SELECT 1 FROM chat_conversations WHERE id=?", (cid,)).fetchone():
                raise HTTPException(status_code=404, detail="Conversation not found.")
            return {"messages": _chat_rows(con, cid)}
        finally:
            con.close()

    @app.delete("/api/chat/{cid}", dependencies=[Depends(guard)])
    def api_chat_delete(cid: int):
        con = connect(db_path)
        try:
            if con.execute("SELECT 1 FROM chat_jobs WHERE conversation_id=? AND status='running'",
                           (cid,)).fetchone():
                raise HTTPException(status_code=409, detail="Wait for the reply to finish before deleting.")
            if con.execute("DELETE FROM chat_conversations WHERE id=?", (cid,)).rowcount == 0:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            return {"deleted": cid}
        finally:
            con.close()

    @app.get("/api/chat/{cid}/status", dependencies=[Depends(guard)])
    def api_chat_status(cid: int):
        con = connect(db_path)
        try:
            row = con.execute(
                "SELECT id, status, error, model_kind, "
                "CAST(strftime('%s','now') AS INTEGER) - CAST(strftime('%s', started_at) AS INTEGER) AS elapsed "
                "FROM chat_jobs WHERE conversation_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
            busy = con.execute("SELECT conversation_id FROM chat_jobs WHERE status='running' LIMIT 1").fetchone()
            return {"job": dict(row) if row else None,
                    "busy_conversation": busy[0] if busy else None}
        finally:
            con.close()

    def run_chat_job(job_id, cid, messages, kind):
        status, err = "done", None
        try:
            res = chat_fn(messages, kind=kind)
            con = connect(db_path)
            try:
                con.execute(
                    "INSERT INTO chat_messages(conversation_id, role, content, model, prompt_tokens, "
                    "gen_tokens, tokens_per_s, load_s, total_s, num_ctx) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (cid, "assistant", res["text"], res["model"], res["prompt_tokens"],
                     res["gen_tokens"], res["tokens_per_s"], res["load_s"], res["total_s"],
                     res["num_ctx"]))
                con.execute("UPDATE chat_conversations SET updated_at=datetime('now') WHERE id=?", (cid,))
            finally:
                con.close()
        except LLMUnavailable as e:
            status, err = "failed", str(e)
        except Exception as e:
            status, err = "failed", "The model returned an error: %s" % str(e)[:200]
        con = connect(db_path)
        try:
            con.execute("UPDATE chat_jobs SET status=?, error=?, finished_at=datetime('now') WHERE id=?",
                        (status, err, job_id))
        finally:
            con.close()

    @app.post("/api/chat", dependencies=[Depends(guard)])
    def api_chat(body: ChatIn):
        text = body.message.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Write a message first.")
        if len(text) > 4000:
            raise HTTPException(status_code=400, detail="Message is too long (4000 characters at most).")
        if body.model not in ("fast", "deep"):
            raise HTTPException(status_code=400, detail="Unknown model choice.")
        con = connect(db_path)
        try:
            con.execute("BEGIN IMMEDIATE")
            try:
                con.execute(
                    "UPDATE chat_jobs SET status='failed', error='Timed out.', finished_at=datetime('now') "
                    "WHERE status='running' AND started_at < datetime('now', '-30 minutes')")
                cid = body.conversation_id
                if cid is None:
                    cid = con.execute("INSERT INTO chat_conversations(title) VALUES(?)",
                                      (text[:40],)).lastrowid
                elif not con.execute("SELECT 1 FROM chat_conversations WHERE id=?", (cid,)).fetchone():
                    raise HTTPException(status_code=404, detail="Conversation not found.")
                job_id = con.execute("INSERT INTO chat_jobs(conversation_id, model_kind) VALUES(?,?)",
                                     (cid, body.model)).lastrowid
                con.execute("INSERT INTO chat_messages(conversation_id, role, content) VALUES(?,?,?)",
                            (cid, "user", text))
                hist = con.execute(
                    "SELECT role, content FROM chat_messages WHERE conversation_id=? "
                    "ORDER BY id DESC LIMIT 20", (cid,)).fetchall()
                con.execute("COMMIT")
            except sqlite3.IntegrityError:
                con.execute("ROLLBACK")
                raise HTTPException(status_code=409,
                                    detail="The model is busy with another reply. Wait for it to finish.")
            except Exception:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
        finally:
            con.close()
        messages = [{"role": r[0], "content": r[1]} for r in reversed(hist)]
        threading.Thread(target=run_chat_job, args=(job_id, cid, messages, body.model),
                         daemon=True).start()
        return {"conversation_id": cid, "job_id": job_id}

    def _review(vid, error=None, status=200):
        con = connect(db_path)
        try:
            video = con.execute(
                "SELECT v.id, v.title, v.status, v.format, c.name AS channel FROM videos v "
                "JOIN channels c ON c.id = v.channel_id WHERE v.id=?", (vid,)).fetchone()
            if video is None:
                raise HTTPException(status_code=404, detail="Video not found.")
            ver = con.execute(
                "SELECT id, version, content_hash, metadata_json, created_at FROM video_versions "
                "WHERE video_id=? ORDER BY version DESC LIMIT 1", (vid,)).fetchone()
            hist = con.execute(
                "SELECT a.decided_at, a.decision, v.version, a.note, a.publish_at, a.method FROM approvals a "
                "JOIN video_versions v ON v.id = a.version_id WHERE a.video_id=? ORDER BY a.id DESC",
                (vid,)).fetchall()
            verified = approval.verify_version(con, ver["id"], ddir) if ver is not None else (False, "")
            queued = con.execute("SELECT 1 FROM publications WHERE video_id=? AND status != 'failed'",
                                 (vid,)).fetchone() is not None
        finally:
            con.close()
        body = reviewpage.render(dict(video), dict(ver) if ver else None, [tuple(h) for h in hist],
                                 verified, queued, error)
        resp = layout("Review: " + video["title"][:60], body, "/videos",
                      sub="Check each tab, then decide in the Decision tab.")
        resp.status_code = status
        return resp

    @app.get("/videos/{vid}", response_class=HTMLResponse)
    def review_get(vid: int):
        return _review(vid)

    @app.post("/videos/{vid}/decide")
    def videos_decide(request: Request, vid: int, csrf: str = Form(""), version_id: int = Form(0),
                      decision: str = Form(""), confirm: str = Form(""), publish_at: str = Form(""),
                      note: str = Form("")):
        need_csrf(request, csrf)
        actor = (request.state.session or {}).get("username", "local")
        error = None
        con = connect(db_path)
        try:
            approval.decide(con, vid, version_id, decision, note, confirm, publish_at, actor, ddir)
        except approval.ApprovalError as err:
            error = str(err)
        finally:
            con.close()
        if error:
            return _review(vid, error, 400)
        return RedirectResponse("/videos/%d#decision" % vid, status_code=303)

    @app.get("/media/{version_id}/{kind}")
    def media_get(version_id: int, kind: str):
        if kind not in ("video", "thumbnail"):
            raise HTTPException(status_code=404, detail="Not found.")
        con = connect(db_path)
        try:
            row = con.execute("SELECT metadata_json FROM video_versions WHERE id=?", (version_id,)).fetchone()
        finally:
            con.close()
        ent = ((json.loads(row[0] or "{}").get("files") or {}).get(kind)) if row else None
        if not ent:
            raise HTTPException(status_code=404, detail="Not found.")
        try:
            path = approval.resolve_path(ent["path"], ddir)
        except approval.ApprovalError:
            raise HTTPException(status_code=404, detail="Not found.")
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Not found.")
        return FileResponse(path)

    @app.post("/pause")
    def pause(request: Request, csrf: str = Form("")):
        need_csrf(request, csrf)
        pause_file.parent.mkdir(parents=True, exist_ok=True)
        pause_file.write_text("")
        return RedirectResponse("/", status_code=303)

    @app.post("/resume")
    def resume(request: Request, csrf: str = Form("")):
        need_csrf(request, csrf)
        if pause_file.exists():
            pause_file.unlink()
        return RedirectResponse("/", status_code=303)

    return app
