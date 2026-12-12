import sys
from ytsys import kaggle_runner as k
from ytsys.db import connect, migrate

job_dir, slug, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
con = connect()
migrate(con)
res = k.run_job(job_dir, slug, out_dir, poll_s=15)
print("result:", res)
k.log_usage(con, res["seconds"], note="test run: " + slug)
print("kaggle time used in the last 7 days (hours, includes queue time):", k.week_used_hours(con))
