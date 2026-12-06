import pathlib
import sqlite3
import tempfile

from ytsys import backup

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    data = td / "data"
    (data / "brand").mkdir(parents=True)
    (data / "videos").mkdir()
    db = data / "system.db"
    con = sqlite3.connect(str(db))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE t(x)")
    con.executemany("INSERT INTO t VALUES(?)", [(i,) for i in range(100)])
    con.commit()
    (data / "brand" / "note.txt").write_text("keep me")
    (data / "videos" / "big.mp4").write_text("skip me")
    bdir = td / "backups"

    for i in range(9):
        z, skipped = backup.create_backup(data, db, bdir, keep=7)
    left = sorted(bdir.glob("yt-backup-*.zip"))
    assert len(left) == 7, "pruning failed: %d" % len(left)
    assert not list(bdir.glob("*.tmp")), "temp file left behind"
    print("1 ok: 9 backups made, 7 kept, no temp files")

    out = backup.restore(left[-1], td / "restored")
    r = sqlite3.connect(str(out / "system.db"))
    n = r.execute("SELECT COUNT(*) FROM t").fetchone()[0]
    r.close()
    assert n == 100
    assert (out / "data" / "brand" / "note.txt").read_text() == "keep me"
    assert not (out / "data" / "videos").exists()
    print("2 ok: restore matches (100 rows, brand file present, videos skipped)")

    try:
        backup.restore(left[-1], td / "restored")
        raise AssertionError("restore into non-empty folder was allowed")
    except RuntimeError:
        pass
    print("3 ok: restore refuses a non-empty folder")
    con.close()
print("ALL BACKUP CHECKS PASSED")
