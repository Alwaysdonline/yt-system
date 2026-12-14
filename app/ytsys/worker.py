import json
import logging
import os
import pathlib
import threading
import time
import traceback

from . import taskqueue as q
from .db import DB_PATH, connect

PROJECT = pathlib.Path(__file__).resolve().parent.parent.parent
PAUSE_FILE = PROJECT / "data" / "PAUSE"
STOP_FILE = PROJECT / "data" / "STOP"
LOG_FILE = PROJECT / "logs" / "worker.log"
BACKUP_DIR = pathlib.Path(r"C:\yt-backups")

log = logging.getLogger("worker")

HANDLERS = {}


def register(agent):
    """Decorator: register fn(task, con) -> dict as the handler for an agent name."""
    def deco(fn):
        HANDLERS[agent] = fn
        return fn
    return deco


@register("echo")
def _echo(task, con):
    return {"echo": task["input_json"]}


@register("system")
def _system(task, con):
    if task["kind"] == "backup":
        from .backup import create_backup
        path, skipped = create_backup()
        return {"backup": str(path), "skipped_large_files": skipped}
    raise ValueError("unknown system task: %s" % task["kind"])


class Worker:
    def __init__(self, con, name="worker-1", poll_s=2.0, retry_delay_s=60,
                 handlers=None, pause_file=PAUSE_FILE, stop_file=STOP_FILE,
                 db_path=None, backup_dir=None, beat_s=10.0,
                 backup_max_age_s=86400, backup_check_s=600):
        self.con = con
        self.db_path = db_path
        self.backup_dir = backup_dir
        self.beat_s = beat_s
        self.backup_max_age_s = backup_max_age_s
        self.backup_check_s = backup_check_s
        self.current = None
        self.started_at = None
        self.name = name
        self.poll_s = poll_s
        self.retry_delay_s = retry_delay_s
        self.handlers = HANDLERS if handlers is None else handlers
        self.pause_file = pathlib.Path(pause_file)
        self.stop_file = pathlib.Path(stop_file)

    def recover(self):
        """Single-worker startup: anything still 'running' was interrupted."""
        done = q.recover_stale(self.con, 0)
        for task_id, kind in done:
            log.warning("recovered interrupted task %s (%s)", task_id, kind)
        return done

    def handle(self, task):
        handler = self.handlers.get(task["agent"])
        if handler is None:
            q.fail(self.con, task["id"], self.name,
                   "no handler for agent '%s'" % task["agent"], self.retry_delay_s)
            return "failed"
        try:
            out = handler(task, self.con)
            json.dumps(out)
        except Exception:
            err = traceback.format_exc(limit=3)[-1000:]
            result = q.fail(self.con, task["id"], self.name, err, self.retry_delay_s)
            log.error("task %s (%s) failed -> %s", task["id"], task["agent"], result)
            return result
        q.complete(self.con, task["id"], self.name, out)
        log.info("task %s (%s) done", task["id"], task["agent"])
        return "done"

    def _beat(self, state=None):
        """Write one heartbeat row from a private connection (safe to call from a thread)."""
        if self.db_path is None:
            return
        con = connect(self.db_path)
        try:
            if state is None:
                state = "paused" if self.pause_file.exists() else "running"
            con.execute(
                "INSERT INTO worker_heartbeat(worker, pid, started_at, last_seen, state, current_task) "
                "VALUES(?,?,?,datetime('now'),?,?) "
                "ON CONFLICT(worker) DO UPDATE SET pid=excluded.pid, started_at=excluded.started_at, "
                "last_seen=excluded.last_seen, state=excluded.state, current_task=excluded.current_task",
                (self.name, os.getpid(), self.started_at, state, self.current))
        finally:
            con.close()

    def _beat_loop(self, stop):
        while not stop.wait(self.beat_s):
            try:
                self._beat()
            except Exception:
                log.exception("heartbeat failed")

    def _another_alive(self):
        if self.db_path is None:
            return False
        con = connect(self.db_path)
        try:
            row = con.execute(
                "SELECT pid FROM worker_heartbeat WHERE worker=? AND state!='stopped' "
                "AND last_seen > datetime('now', '-30 seconds')", (self.name,)).fetchone()
        finally:
            con.close()
        return row is not None and row[0] != os.getpid()

    def _maybe_schedule_backup(self):
        if self.backup_dir is None:
            return
        d = pathlib.Path(self.backup_dir)
        zips = sorted(d.glob("yt-backup-*.zip")) if d.exists() else []
        if zips and time.time() - zips[-1].stat().st_mtime < self.backup_max_age_s:
            return
        pending = self.con.execute(
            "SELECT 1 FROM tasks WHERE agent='system' AND kind='backup' "
            "AND status IN ('pending','running')").fetchone()
        if pending:
            return
        q.enqueue(self.con, "system", "backup", priority=9)
        log.info("backup is due; queued")

    def run(self, max_idle_s=None):
        """Process tasks until a STOP file appears, Ctrl+C, or idle for max_idle_s."""
        if self._another_alive():
            raise RuntimeError("another worker named %s is already running "
                               "(heartbeat seen in the last 30 seconds)" % self.name)
        self.started_at = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
        self.recover()
        stop_beat = threading.Event()
        beat = None
        if self.db_path is not None:
            self._beat()
            beat = threading.Thread(target=self._beat_loop, args=(stop_beat,), daemon=True)
            beat.start()
        last_work = time.time()
        last_sched = 0.0
        try:
            while True:
                if self.stop_file.exists():
                    log.info("STOP file found; exiting")
                    return
                if time.time() - last_sched >= self.backup_check_s:
                    last_sched = time.time()
                    self._maybe_schedule_backup()
                task = None
                if not self.pause_file.exists():
                    task = q.claim_next(self.con, self.name)
                if task is not None:
                    self.current = task["id"]
                    try:
                        self.handle(task)
                    finally:
                        self.current = None
                    last_work = time.time()
                    continue
                if max_idle_s is not None and time.time() - last_work >= max_idle_s:
                    return
                time.sleep(self.poll_s)
        finally:
            stop_beat.set()
            if beat is not None:
                beat.join(timeout=2)
            try:
                self._beat("stopped")
            except Exception:
                log.exception("could not record stop")

def main():
    from .db import connect, migrate
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler()],
    )
    if STOP_FILE.exists():
        STOP_FILE.unlink()
    con = connect()
    migrate(con)
    log.info("worker started. Pause: create %s. Stop: create %s or press Ctrl+C", PAUSE_FILE, STOP_FILE)
    try:
        Worker(con, db_path=DB_PATH, backup_dir=BACKUP_DIR).run()
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")


if __name__ == "__main__":
    main()
