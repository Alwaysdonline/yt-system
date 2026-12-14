import datetime
import shutil
import subprocess
import sys

from .approval import DATA_DIR, create_version
from .db import connect, migrate


def _ffmpeg(args):
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg was not found on PATH. Open a new PowerShell window and try again.")
    r = subprocess.run([exe, "-y", "-loglevel", "error"] + args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("ffmpeg failed: " + r.stderr.strip()[:400])


def main():
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    rel_dir = "videos/demo/" + stamp
    out = DATA_DIR / "videos" / "demo" / stamp
    out.mkdir(parents=True, exist_ok=True)
    _ffmpeg(["-f", "lavfi", "-i", "testsrc=size=640x360:rate=24", "-f", "lavfi", "-i", "sine=frequency=440",
             "-t", "4", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", "-shortest",
             str(out / "demo.mp4")])
    _ffmpeg(["-i", str(out / "demo.mp4"), "-frames:v", "1", str(out / "demo.png")])
    con = connect()
    migrate(con)
    con.execute("INSERT OR IGNORE INTO channels(slug, name, niche) VALUES('demo', 'Demo channel (test)', 'test')")
    cid = con.execute("SELECT id FROM channels WHERE slug='demo'").fetchone()[0]
    title = "DEMO: test video " + stamp
    vid = con.execute("INSERT INTO videos(channel_id, title, format) VALUES(?,?,'short')", (cid, title)).lastrowid
    meta = {
        "demo": True,
        "title": title,
        "description": "A generated test pattern used to try the approval flow. It makes no claims.",
        "tags": ["demo", "test"],
        "script": "(demo) There is no real script. This video is a colour test pattern with a tone.",
        "sources": [{"title": "No real sources", "url": "",
                     "note": "Generated test pattern; it makes no factual claims."}],
        "licences": [{"asset": "demo.mp4 and demo.png", "source_url": "",
                      "licence": "Generated locally by FFmpeg, no third-party assets",
                      "attribution": "none", "commercial_use": "n/a (demo)"}],
        "claims_flagged": ["(demo) An example of an uncertain claim that would need your review."],
        "ai_disclosure": {"synthetic_media": True, "note": "demo content"},
    }
    create_version(con, vid, meta, {"video": rel_dir + "/demo.mp4", "thumbnail": rel_dir + "/demo.png"})
    print("Demo video %d created. Open http://127.0.0.1:8000/videos/%d" % (vid, vid))


if __name__ == "__main__":
    main()
