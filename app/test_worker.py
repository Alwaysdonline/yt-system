import json
import pathlib
import tempfile

from ytsys import taskqueue as q
from ytsys.db import connect, migrate
from ytsys.worker import Worker

ran = []


def ok(task, con):
    ran.append(task["id"])
    return {"seen": json.loads(task["input_json"] or "null")}


def flaky(task, con):
    if task["attempts"] < 2:
        raise ValueError("first try fails")
    return {"attempts": task["attempts"]}


def boom(task, con):
    raise RuntimeError("always fails")


H = {"ok": ok, "flaky": flaky, "boom": boom, "publisher": ok}


def status(con, tid):
    return con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0]


with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    con = connect(":memory:")
    migrate(con)
    w = Worker(con, poll_s=0.02, retry_delay_s=0, handlers=H,
               pause_file=td / "PAUSE", stop_file=td / "STOP")

    t1 = q.enqueue(con, "ok", "k", payload={"a": 1})
    w.run(max_idle_s=0.2)
    row = con.execute("SELECT status, output_json FROM tasks WHERE id=?", (t1,)).fetchone()
    assert row[0] == "done" and json.loads(row[1]) == {"seen": {"a": 1}}
    print("1 ok: task ran and its output was saved")

    t2 = q.enqueue(con, "flaky", "k")
    w.run(max_idle_s=0.3)
    assert status(con, t2) == "done"
    assert con.execute("SELECT attempts FROM tasks WHERE id=?", (t2,)).fetchone()[0] == 2
    print("2 ok: failed once, retried, then succeeded")

    t3 = q.enqueue(con, "boom", "k", max_attempts=2)
    t4 = q.enqueue(con, "ok", "k", depends_on=[t3])
    w.run(max_idle_s=0.3)
    assert status(con, t3) == "failed" and status(con, t4) == "blocked"
    assert t4 not in ran
    print("3 ok: repeated failure ends as failed; dependent task blocked, never ran")

    t5 = q.enqueue(con, "nobody", "k", max_attempts=1)
    w.run(max_idle_s=0.2)
    assert status(con, t5) == "failed"
    print("4 ok: unknown agent fails cleanly")

    ta = q.enqueue(con, "ok", "k")
    tb = q.enqueue(con, "publisher", "publish_upload")
    q.claim_next(con, "dead-worker")
    q.claim_next(con, "dead-worker")
    assert status(con, ta) == "running" and status(con, tb) == "running"
    w.run(max_idle_s=0.2)
    assert status(con, ta) == "done"
    assert status(con, tb) == "blocked" and tb not in ran
    print("5 ok: after a crash, normal task re-ran; upload task blocked, not repeated")

    (td / "PAUSE").write_text("")
    tp = q.enqueue(con, "ok", "k")
    w.run(max_idle_s=0.2)
    assert status(con, tp) == "pending"
    (td / "PAUSE").unlink()
    w.run(max_idle_s=0.2)
    assert status(con, tp) == "done"
    print("6 ok: pause holds tasks, resume releases them")

    (td / "STOP").write_text("")
    ts = q.enqueue(con, "ok", "k")
    w.run()
    assert status(con, ts) == "pending"
    print("7 ok: STOP file ends the loop immediately")
print("ALL WORKER CHECKS PASSED")
