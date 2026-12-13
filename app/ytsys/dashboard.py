import html
import json
import pathlib
import shutil
import urllib.request

import psutil
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from .db import DB_PATH, connect, migrate
from .worker import PAUSE_FILE

BACKUP_DIR = pathlib.Path(r"C:\yt-backups")
NAV = [("/", "Overview"), ("/channels", "Channels"), ("/videos", "Videos"),
       ("/tasks", "Tasks"), ("/publishing", "Publishing"),
       ("/analytics", "Analytics"), ("/system", "System")]
PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
@@REFRESH@@<title>@@TITLE@@ - YT System</title>
<style>
body{font-family:sans-serif;margin:12px;max-width:960px}
nav a{margin-right:12px;text-decoration:none;color:#06c}
nav a.on{font-weight:bold;color:#000}
table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #ccc;padding:4px;text-align:left;font-size:14px}
.box{background:#f3f3f3;padding:8px;border-radius:6px;margin:8px 0}
.scroll{overflow-x:auto}
button{padding:8px 14px}
</style></head><body>
<h2>YT System</h2><nav>@@NAV@@</nav><h3>@@TITLE@@</h3>@@BODY@@</body></html>"""


def e(x):
    return html.escape("" if x is None else str(x))


def box(inner):
    return "<div class='box'>%s</div>" % inner


def table(headers, rows, empty="Nothing here yet."):
    if not rows:
        return box(e(empty))
    out = ["<div class='scroll'><table><tr>"]
    out.append("".join("<th>%s</th>" % e(h) for h in headers))
    out.append("</tr>")
    for r in rows:
        out.append("<tr>" + "".join("<td>%s</td>" % e(c) for c in r) + "</tr>")
    out.append("</table></div>")
    return "".join(out)


def layout(title, body, active, refresh=False):
    links = "".join(
        "<a href='%s'%s>%s</a>" % (u, " class='on'" if u == active else "", n)
        for u, n in NAV)
    page = (PAGE.replace("@@TITLE@@", e(title)).replace("@@NAV@@", links)
            .replace("@@BODY@@", body)
            .replace("@@REFRESH@@", '<meta http-equiv="refresh" content="10">' if refresh else ""))
    return HTMLResponse(page)


def _disk(path):
    try:
        u = shutil.disk_usage(path)
        return "%.0f GB free of %.0f GB" % (u.free / 1e9, u.total / 1e9)
    except OSError:
        return "n/a"


def _resources():
    return ("<b>CPU:</b> %.0f%% &nbsp; <b>RAM:</b> %.0f%% &nbsp; <b>D:</b> %s &nbsp; <b>C:</b> %s"
            % (psutil.cpu_percent(interval=0.2), psutil.virtual_memory().percent,
               e(_disk("D:\\")), e(_disk("C:\\"))))


def _ollama():
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.5).read()
    except Exception:
        return "not reachable"
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=1.5) as r:
            names = [m.get("name", "?") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        return "running; loaded now: " + (", ".join(names) if names else "none")
    except Exception:
        return "running"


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
        vids = {r[0]: r[1] for r in rows("SELECT status, COUNT(*) FROM videos GROUP BY status")}
        nch = rows("SELECT COUNT(*) FROM channels WHERE status='active'")[0][0]
        paused = pause_file.exists()
        body = [
            box("<b>Videos awaiting your approval:</b> %d &nbsp; <a href='/videos'>see videos</a>"
                % vids.get("awaiting_approval", 0)),
            box("<b>Active channels:</b> %d &nbsp; <a href='/channels'>see channels</a>" % nch),
            box("<b>Queue:</b> %s" % (e(", ".join("%s: %d" % (r[0], r[1]) for r in tasks)) or "empty")),
            box("<b>Worker:</b> %s<form method='post' action='/%s'><button>%s</button></form>" % (
                "PAUSED" if paused else "not paused (this page cannot tell if the worker program is running)",
                "resume" if paused else "pause", "Resume" if paused else "Pause")),
            box(_resources()),
        ]
        return layout("Overview", "".join(body), "/", refresh=True)

    @app.get("/channels", response_class=HTMLResponse)
    def channels():
        data = rows(
            "SELECT c.id, c.slug, c.name, c.platform, c.niche, c.status, "
            "(SELECT COUNT(*) FROM videos v WHERE v.channel_id = c.id) "
            "FROM channels c ORDER BY c.id")
        return layout("Channels", table(
            ["id", "slug", "name", "platform", "niche", "status", "videos"],
            [tuple(r) for r in data], "No channels yet."), "/channels")

    @app.get("/videos", response_class=HTMLResponse)
    def videos():
        data = rows(
            "SELECT v.id, c.name, v.title, v.format, v.status, v.updated_at "
            "FROM videos v JOIN channels c ON c.id = v.channel_id "
            "ORDER BY v.id DESC LIMIT 100")
        return layout("Videos", table(
            ["id", "channel", "title", "format", "stage", "updated"],
            [tuple(r) for r in data], "No videos yet."), "/videos")

    @app.get("/tasks", response_class=HTMLResponse)
    def tasks():
        counts = rows("SELECT status, COUNT(*) FROM tasks GROUP BY status")
        data = rows(
            "SELECT id, agent, kind, status, attempts, error, updated_at "
            "FROM tasks ORDER BY id DESC LIMIT 100")
        body = box("<b>Queue:</b> %s" % (
            e(", ".join("%s: %d" % (r[0], r[1]) for r in counts)) or "empty"))
        body += table(
            ["id", "agent", "kind", "status", "tries", "error", "updated"],
            [(r[0], r[1], r[2], r[3], r[4], (r[5] or "")[:150], r[6]) for r in data],
            "No tasks yet.")
        return layout("Tasks", body, "/tasks", refresh=True)

    @app.get("/publishing", response_class=HTMLResponse)
    def publishing():
        data = rows(
            "SELECT p.id, c.name, v.title, p.privacy_status, p.publish_at, p.status, p.error "
            "FROM publications p JOIN videos v ON v.id = p.video_id "
            "JOIN channels c ON c.id = p.channel_id ORDER BY p.id DESC LIMIT 100")
        body = box("Nothing is published without a matching approval for that exact video.")
        body += table(
            ["id", "channel", "title", "privacy", "scheduled for", "status", "error"],
            [tuple(r) for r in data], "No publications yet.")
        return layout("Publishing", body, "/publishing")

    @app.get("/analytics", response_class=HTMLResponse)
    def analytics():
        return layout("Analytics", box(
            "No analytics data yet. This page will show measured results once the "
            "analytics agent exists and channels have published videos."), "/analytics")

    @app.get("/system", response_class=HTMLResponse)
    def system():
        body = [box(_resources()),
                box("<b>Local model server (Ollama):</b> " + e(_ollama()))]
        zips = sorted(backup_dir.glob("yt-backup-*.zip"))[-7:] if backup_dir.exists() else []
        body.append("<h4>Backups (latest 7)</h4>")
        body.append(table(["file", "size (KB)"],
                          [(z.name, round(z.stat().st_size / 1024, 1)) for z in reversed(zips)],
                          "No backups found."))
        body.append(box("<b>Database size:</b> %.0f KB" % (pathlib.Path(db_path).stat().st_size / 1024)))
        body.append("<h4>Database migrations applied</h4>")
        body.append(table(["version", "name", "applied at"], [tuple(r) for r in rows(
            "SELECT version, name, applied_at FROM schema_migrations ORDER BY version")]))
        body.append("<h4>External services</h4>")
        body.append(table(
            ["service", "state", "detail", "weekly limit", "unit", "updated"],
            [tuple(r) for r in rows(
                "SELECT service, state, detail, weekly_limit, limit_unit, updated_at "
                "FROM service_status ORDER BY service")], "No services recorded yet."))
        used = rows("SELECT COALESCE(SUM(amount), 0) FROM service_usage "
                    "WHERE service='kaggle_gpu' AND created_at >= datetime('now', '-7 days')")[0][0] / 3600.0
        body.append(box("<b>Kaggle time recorded in the last 7 days:</b> %.2f hours "
                        "(wall-clock, includes queue time)" % used))
        return layout("System", "".join(body), "/system", refresh=True)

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
