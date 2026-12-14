import sqlite3
from ytsys.db import connect, migrate


def expect_fail(con, sql):
    try:
        con.execute(sql)
    except sqlite3.DatabaseError as e:
        return "blocked: " + str(e)
    raise AssertionError("should have failed: " + sql[:70])


con = connect(":memory:")
print("applied:", migrate(con))
con.execute("INSERT INTO channels(slug,name) VALUES('a','Channel A')")
con.execute("INSERT INTO channels(slug,name) VALUES('b','Channel B')")
con.execute("INSERT INTO videos(channel_id,title,format) VALUES(1,'T','short')")
con.execute("INSERT INTO video_versions(video_id,channel_id,version,content_hash) VALUES(1,1,1,'hash1')")

print(expect_fail(con, "INSERT INTO video_versions(video_id,channel_id,version,content_hash) VALUES(1,2,2,'x')"))
pub = "INSERT INTO publications(channel_id,video_id,version_id,content_hash) VALUES(1,1,1,'hash1')"
print(expect_fail(con, pub))
print(expect_fail(con, "INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision,publish_at) VALUES(1,1,1,'wrong','approved','2030-01-01T00:00:00Z')"))

print(expect_fail(con, "INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision) VALUES(1,1,1,'hash1','approved')"))
con.execute("INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision,publish_at) VALUES(1,1,1,'hash1','approved','2030-01-01T00:00:00Z')")
con.execute(pub)
print("publish with matching approval: ok")
print(expect_fail(con, pub))
print(expect_fail(con, "UPDATE video_versions SET content_hash='z' WHERE id=1"))

con.execute("INSERT INTO video_versions(video_id,channel_id,version,content_hash) VALUES(1,1,2,'hash2')")
con.execute("INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision,publish_at) VALUES(1,1,2,'hash2','approved','2030-01-01T00:00:00Z')")
con.execute("INSERT INTO approvals(channel_id,video_id,version_id,content_hash,decision) VALUES(1,1,2,'hash2','rejected')")
print(expect_fail(con, "INSERT INTO publications(channel_id,video_id,version_id,content_hash) VALUES(1,1,2,'hash2')"))
print("ALL CHECKS PASSED")
