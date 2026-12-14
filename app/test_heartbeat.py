import os
import pathlib
import tempfile
import time

from ytsys import taskqueue as q
from ytsys.dashboard import worker_view
from ytsys.db import connect, migrate
from ytsys.worker import Worker


def hb(db):
    con = connect(db)
    try:
        r = con.execute(
            "SELECT worker, pid, state, current_task, last_seen, "
            "CAST(strftime('%s','now') AS INTEGER) - CAST(strftime('%s', last_seen) AS INTEGER) AS age "
            "FROM worker_heartbeat").fetchone()
        return dict(r) if r else None
    finally:
        con.close()


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    td = pathlib.Path(td)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    P, S = td / "PAUSE", td / "STOP"
    seen = {}

    def slow(task, c):
        time.sleep(0.5)
        seen["first"] = hb(db)
        time.sleep(2.2)
        seen["second"] = hb(db)
        return {}

    w = Worker(con, poll_s=0.05, handlers={"slow": slow}, pause_file=P, stop_file=S,
               db_path=db, beat_s=0.2)
    t1 = q.enqueue(con, "slow", "k")
    w.run(max_idle_s=0.3)
    f, s = seen["first"], seen["second"]
    assert f["state"] == "running" and f["current_task"] == t1 and f["pid"] == os.getpid()
    assert s["last_seen"] != f["last_seen"] and s["age"] <= 2
    end = hb(db)
    assert end["state"] == "stopped" and end["current_task"] is None
    print("1 ok: heartbeat keeps updating during a long task, shows the task, and records a clean stop")

    con.execute("INSERT OR REPLACE INTO worker_heartbeat(worker, pid, started_at, last_seen, state) "
                "VALUES('worker-1', ?, datetime('now'), datetime('now'), 'running')", (os.getpid() + 1,))
    try:
        w.run(max_idle_s=0.1)
        raise AssertionError("second worker was allowed")
    except RuntimeError as err:
        assert "already running" in str(err)
    con.execute("UPDATE worker_heartbeat SET last_seen = datetime('now', '-2 minutes')")
    w.run(max_idle_s=0.1)
    print("2 ok: a second live worker is refused; a stale heartbeat does not block a restart")

    bd = td / "bk"
    bd.mkdir()
    w2 = Worker(con, handlers={}, pause_file=P, stop_file=S, backup_dir=bd, backup_max_age_s=3600)

    def count():
        return con.execute("SELECT COUNT(*) FROM tasks WHERE agent='system' AND kind='backup'").fetchone()[0]

    w2._maybe_schedule_backup()
    assert count() == 1
    w2._maybe_schedule_backup()
    assert count() == 1
    con.execute("UPDATE tasks SET status='done' WHERE agent='system'")
    z = bd / "yt-backup-20260101-000000-000000.zip"
    z.write_bytes(b"x")
    w2._maybe_schedule_backup()
    assert count() == 1
    old = time.time() - 2 * 3600
    os.utime(z, (old, old))
    w2._maybe_schedule_backup()
    assert count() == 2
    Worker(con, handlers={}, pause_file=P, stop_file=S)._maybe_schedule_backup()
    assert count() == 2
    print("3 ok: a backup is queued only when the newest one is too old, never twice, and can be turned off")

    ran = []

    def fake_system(task, c):
        ran.append(task["kind"])
        return {"ok": True}

    bd2 = td / "bk2"
    bd2.mkdir()
    con.execute("DELETE FROM task_events")
    con.execute("DELETE FROM task_dependencies")
    con.execute("DELETE FROM tasks")
    w4 = Worker(con, poll_s=0.05, handlers={"system": fake_system}, pause_file=P, stop_file=S,
                backup_dir=bd2, backup_check_s=1000)
    w4.run(max_idle_s=0.4)
    assert ran == ["backup"]
    print("4 ok: a due backup is queued and run by the worker like any other task")
    con.close()

fresh = {"state": "running", "current_task": None, "age": 3}
assert worker_view(None, False)[0] == "Not running"
assert worker_view(fresh, False) == ("Running", "Idle, waiting for tasks")
assert "#7" in worker_view({"state": "running", "current_task": 7, "age": 3}, False)[1]
assert worker_view({"state": "running", "current_task": None, "age": 90}, False)[0] == "Not responding"
assert worker_view({"state": "stopped", "current_task": None, "age": 5}, False)[0] == "Stopped"
assert worker_view(fresh, True)[0] == "Paused"
assert "Pause is set" in worker_view(None, True)[1]
print("5 ok: the dashboard tile describes every worker state correctly")
print("ALL HEARTBEAT CHECKS PASSED")
