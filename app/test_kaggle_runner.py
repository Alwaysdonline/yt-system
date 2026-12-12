import pathlib
import tempfile
import time

from ytsys import kaggle_runner as k
from ytsys.db import connect, migrate

states = []


def fake(args, timeout=300):
    if args[1] == "status":
        return 'x has status "KernelWorkerStatus.%s"' % (states.pop(0) if len(states) > 1 else states[0])
    if args[1] == "push":
        return "Kernel version 1 successfully pushed."
    if args[1] == "output":
        d = pathlib.Path(args[args.index("-p") + 1])
        d.mkdir(parents=True, exist_ok=True)
        (d / "x.log").write_text("ok")
        return "downloaded"
    raise AssertionError(args)


k._run = fake

states[:] = ["QUEUED", "RUNNING", "COMPLETE"]
s, t = k.wait("x", poll_s=0.01, grace_s=5)
assert s == "COMPLETE"
print("1 ok: queued -> running -> complete")

states[:] = ["COMPLETE"]
start = time.time()
s, t = k.wait("x", poll_s=0.05, grace_s=0.4)
assert time.time() - start >= 0.4
print("2 ok: stale 'complete' not trusted until the grace period passes")

states[:] = ["RUNNING", "ERROR"]
try:
    k.wait("x", poll_s=0.01, grace_s=5)
    raise AssertionError("error state was not raised")
except k.KaggleError:
    pass
print("3 ok: failed job raises an error")

with tempfile.TemporaryDirectory() as td:
    states[:] = ["RUNNING", "COMPLETE"]
    res = k.run_job("job", "x", pathlib.Path(td) / "out", poll_s=0.01, grace_s=5)
    assert (pathlib.Path(td) / "out" / "x.log").exists()
print("4 ok: run_job pushes, waits, downloads")

con = connect(":memory:")
print("applied:", migrate(con))
k.log_usage(con, 1800, note="test")
k.log_usage(con, 900, note="test")
assert k.week_used_hours(con) == 0.75
print("5 ok: usage logged (0.75 h)")
print("ALL KAGGLE RUNNER CHECKS PASSED")
