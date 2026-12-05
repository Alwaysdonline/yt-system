import pathlib
import tempfile
import threading

from ytsys.db import connect, migrate
from ytsys import taskqueue as q

con = connect(":memory:")
migrate(con)

# 1. priority and dependencies
a = q.enqueue(con, "script", "write_script")
b = q.enqueue(con, "voice", "make_voice", depends_on=[a])
c = q.enqueue(con, "seo", "make_meta", priority=1)
assert q.claim_next(con, "w1")["id"] == c
assert q.claim_next(con, "w1")["id"] == a
assert q.claim_next(con, "w2") is None
q.complete(con, a, "w1", {"ok": True})
assert q.claim_next(con, "w2")["id"] == b
print("1 ok: priority and dependency order")

# 2. wrong worker cannot finish a task
try:
    q.complete(con, b, "w1")
    raise AssertionError("wrong worker was allowed")
except RuntimeError:
    pass
q.complete(con, b, "w2")
q.complete(con, c, "w1")
print("2 ok: wrong worker refused")

# 3. retry, then final failure blocks dependents
x = q.enqueue(con, "visuals", "fetch_clips", max_attempts=2)
y = q.enqueue(con, "editor", "render", depends_on=[x])
q.claim_next(con, "w1")
assert q.fail(con, x, "w1", "network error") == "retrying"
assert q.claim_next(con, "w1") is None
con.execute("UPDATE tasks SET run_after=NULL WHERE id=?", (x,))
q.claim_next(con, "w1")
assert q.fail(con, x, "w1", "network error again") == "failed"
assert con.execute("SELECT status FROM tasks WHERE id=?", (y,)).fetchone()[0] == "blocked"
print("3 ok: retry then fail, dependent blocked")

# 4. crash recovery, uploads never auto-retried
z = q.enqueue(con, "script", "write_script")
p = q.enqueue(con, "publisher", "publish_upload")
q.claim_next(con, "w9")
q.claim_next(con, "w9")
print("recovered:", q.recover_stale(con, 0))
assert con.execute("SELECT status FROM tasks WHERE id=?", (z,)).fetchone()[0] == "pending"
assert con.execute("SELECT status FROM tasks WHERE id=?", (p,)).fetchone()[0] == "blocked"
print("4 ok: crash recovery; upload blocked for manual check")

# 5. four threads race for 40 tasks on a real file
with tempfile.TemporaryDirectory() as d:
    path = pathlib.Path(d) / "race.db"
    main = connect(path)
    migrate(main)
    for i in range(40):
        q.enqueue(main, "script", "write_script")
    taken = []
    lock = threading.Lock()

    def worker(name):
        c2 = connect(path)
        while True:
            t = q.claim_next(c2, name)
            if t is None:
                break
            with lock:
                taken.append(t["id"])
            q.complete(c2, t["id"], name)
        c2.close()

    threads = [threading.Thread(target=worker, args=("t%d" % n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(taken) == 40 and len(set(taken)) == 40, "duplicate claims"
    main.close()
print("5 ok: 4 threads, 40 tasks, no task taken twice")
print("ALL QUEUE CHECKS PASSED")
