import json
import pathlib
import shutil
import urllib.request

import psutil
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from .db import DB_PATH, connect, migrate
from .ui import chip, grid, layout, panel, section, table, tile
from .worker import PAUSE_FILE

BACKUP_DIR = pathlib.Path(r"C:\yt-backups")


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


def create_app(db_path=DB_PATH, pause_file=PAUSE_FILE, backup_dir=BACKUP_DIR):
    app = FastAPI(title="YT System")
    pause_file = pathlib.Path(pause_file)
    backup_dir = pathlib.Path(backup_dir)
    boot = connect(db_path)
    migrate(boot)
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
        summary = ", ".join("%s: %d" % (r[0], r[1]) for r in tasks) or "empty"
        btn = ("<form method='post' action='/%s'><button class='btn primary'>%s</button></form>"
               % ("resume" if paused else "pause", "Resume" if paused else "Pause"))
        body = grid(
            tile("Awaiting your approval", vids.get("awaiting_approval", 0), "videos"),
            tile("Active channels", nch, "channels"),
            tile("Queue", tmap.get("pending", 0) + tmap.get("running", 0), summary),
            tile("Worker", "PAUSED" if paused else "Active",
                 "No new tasks start until you resume." if paused
                 else "This page cannot tell if the worker program is running.", btn))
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
        out = [(r[0], r[1], r[2], r[3], chip(r[4]), r[5]) for r in data]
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

    @app.post("/pause")
    def pause():
        pause_file.parent.mkdir(parents=True, exist_ok=True)
        pause_file.write_text("")
        return RedirectResponse("/", status_code=303)

    @app.post("/resume")
    def resume():
        if pause_file.exists():
            pause_file.unlink()
        return RedirectResponse("/", status_code=303)

    return app
