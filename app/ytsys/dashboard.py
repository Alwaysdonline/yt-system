import html
import pathlib
import shutil

import psutil
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from .db import DB_PATH, connect, migrate
from .worker import PAUSE_FILE

BACKUP_DIR = pathlib.Path(r"C:\yt-backups")
PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="10"><title>YT System</title>
<style>body{font-family:sans-serif;margin:12px;max-width:900px}
table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #ccc;padding:4px;text-align:left;font-size:14px}
.box{background:#f3f3f3;padding:8px;border-radius:6px;margin:8px 0}
button{padding:8px 14px}</style></head><body>@@BODY@@</body></html>"""


def _disk(path):
    try:
        u = shutil.disk_usage(path)
        return "%.0f GB free of %.0f GB" % (u.free / 1e9, u.total / 1e9)
    except OSError:
        return "n/a"


def create_app(db_path=DB_PATH, pause_file=PAUSE_FILE, backup_dir=BACKUP_DIR):
    app = FastAPI(title="YT System")
    pause_file = pathlib.Path(pause_file)
    backup_dir = pathlib.Path(backup_dir)
    boot = connect(db_path)
    migrate(boot)
    boot.close()

    @app.get("/", response_class=HTMLResponse)
    def home():
        con = connect(db_path)
        try:
            counts = con.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status").fetchall()
            recent = con.execute(
                "SELECT id, agent, kind, status, attempts, error FROM tasks "
                "ORDER BY id DESC LIMIT 20").fetchall()
        finally:
            con.close()
        paused = pause_file.exists()
        latest = sorted(backup_dir.glob("yt-backup-*.zip"))[-1:] if backup_dir.exists() else []
        e = html.escape
        body = ["<h2>YT System</h2>"]
        body.append("<div class='box'><b>Queue:</b> %s</div>" % (
            e(", ".join("%s: %d" % (s, n) for s, n in counts)) or "empty"))
        body.append("<div class='box'><b>Worker:</b> %s" % (
            "PAUSED" if paused else "not paused (this page cannot tell if the worker program is running)"))
        body.append("<form method='post' action='/%s'><button>%s</button></form></div>" % (
            "resume" if paused else "pause", "Resume" if paused else "Pause"))
        body.append("<div class='box'><b>CPU:</b> %.0f%% &nbsp; <b>RAM:</b> %.0f%% &nbsp; "
                    "<b>D:</b> %s &nbsp; <b>C:</b> %s</div>" % (
            psutil.cpu_percent(interval=0.2), psutil.virtual_memory().percent,
            e(_disk("D:\\")), e(_disk("C:\\"))))
        body.append("<div class='box'><b>Latest backup:</b> %s</div>" % (
            e(latest[0].name) if latest else "none found"))
        body.append("<h3>Recent tasks</h3><table><tr><th>id</th><th>agent</th><th>kind</th>"
                    "<th>status</th><th>tries</th><th>error</th></tr>")
        for r in recent:
            body.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>" % (
                r[0], e(r[1]), e(r[2]), e(r[3]), r[4], e((r[5] or "")[:120])))
        body.append("</table>")
        return PAGE.replace("@@BODY@@", "".join(body))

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
