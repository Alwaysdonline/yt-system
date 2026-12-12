import pathlib
import re
import subprocess
import time

PROJECT = pathlib.Path(__file__).resolve().parent.parent.parent
KAGGLE = PROJECT / ".venv" / "Scripts" / "kaggle.exe"
ACTIVE = {"NEW", "QUEUED", "RUNNING"}
FAILED = {"ERROR", "CANCEL_REQUESTED", "CANCEL_ACKNOWLEDGED"}


class KaggleError(Exception):
    """Raised when a Kaggle command or job fails."""


def _run(args, timeout=300):
    r = subprocess.run([str(KAGGLE)] + args, capture_output=True, text=True, timeout=timeout)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0:
        raise KaggleError("kaggle %s failed: %s" % (" ".join(args[:2]), out.strip()[:500]))
    return out


def push(job_dir):
    out = _run(["kernels", "push", "-p", str(job_dir)])
    if "successfully pushed" not in out:
        raise KaggleError("push not confirmed: " + out.strip()[:300])


def status(slug):
    out = _run(["kernels", "status", slug])
    m = re.search(r'status "([^"]+)"', out)
    if not m:
        raise KaggleError("could not read status: " + out.strip()[:300])
    return m.group(1).split(".")[-1].upper()


def wait(slug, poll_s=30, timeout_s=3 * 3600, grace_s=120):
    """Poll until the job finishes. Returns (state, seconds waited)."""
    start = time.time()
    seen_active = False
    while True:
        s = status(slug)
        elapsed = time.time() - start
        print("kaggle status:", s, "after", int(elapsed), "s", flush=True)
        if s in ACTIVE:
            seen_active = True
        elif seen_active or elapsed >= grace_s:
            if s == "COMPLETE":
                return s, round(elapsed, 1)
            if s in FAILED:
                raise KaggleError("kaggle job ended with status " + s)
        if elapsed > timeout_s:
            raise KaggleError("timed out waiting for kaggle job")
        time.sleep(poll_s)


def download(slug, out_dir):
    pathlib.Path(out_dir).mkdir(parents=True, exist_ok=True)
    _run(["kernels", "output", slug, "-p", str(out_dir)], timeout=900)
    return pathlib.Path(out_dir)


def run_job(job_dir, slug, out_dir, poll_s=30, timeout_s=3 * 3600, grace_s=120):
    push(job_dir)
    state, waited = wait(slug, poll_s, timeout_s, grace_s)
    download(slug, out_dir)
    return {"state": state, "seconds": waited, "out_dir": str(out_dir)}


def log_usage(con, seconds, task_id=None, channel_id=None, note=None):
    """Record wall-clock time. This includes queue time, so it overestimates real GPU use."""
    con.execute(
        "INSERT INTO service_usage(service, channel_id, task_id, amount, unit, note) "
        "VALUES('kaggle_gpu', ?, ?, ?, 'wall_seconds', ?)",
        (channel_id, task_id, seconds, note),
    )


def week_used_hours(con):
    row = con.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM service_usage "
        "WHERE service='kaggle_gpu' AND created_at >= datetime('now', '-7 days')"
    ).fetchone()
    return round(row[0] / 3600.0, 2)

