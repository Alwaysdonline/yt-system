from ytsys.db import connect, migrate
con = connect(":memory:")
print("applied:", migrate(con))
names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("tables:", names)
