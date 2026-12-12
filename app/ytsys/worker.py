import json
import logging
import pathlib
import time
import traceback

from . import taskqueue as q

PROJECT = pathlib.Path(__file__).resolve().parent.parent.parent
PAUSE_FILE = PROJECT / "data" / "PAUSE"
STOP_FILE = PROJECT / "data" / "STOP"
LOG_FILE = PROJECT / "logs" / "worker.log"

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


class Worker:
    def __init__(self, con, name="worker-1", poll_s=2.0, retry_delay_s=60,
                 handlers=None, pause_file=PAUSE_FILE, stop_file=STOP_FILE):
        self.con = con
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

    def run(self, max_idle_s=None):
        """Process tasks until a STOP file appears, Ctrl+C, or idle for max_idle_s."""
        self.recover()
        last_work = time.time()
        while True:
            if self.stop_file.exists():
                log.info("STOP file found; exiting")
                return
            task = None
            if not self.pause_file.exists():
                task = q.claim_next(self.con, self.name)
            if task is not None:
                self.handle(task)
                last_work = time.time()
                continue
            if max_idle_s is not None and time.time() - last_work >= max_idle_s:
                return
            time.sleep(self.poll_s)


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
        Worker(con).run()
    except KeyboardInterrupt:
        log.info("stopped by Ctrl+C")


if __name__ == "__main__":
    main()
