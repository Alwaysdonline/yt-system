import datetime
import os
import pathlib
import sqlite3
import tempfile
import zipfile

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
PROJECT = APP_DIR.parent
DATA_DIR = PROJECT / "data"
DB_PATH = DATA_DIR / "system.db"
BACKUP_DIR = pathlib.Path(r"C:\yt-backups")
KEEP = 7
SKIP_DIRS = {"videos", "models", "cache", "tmp"}
SKIP_FILES = {"system.db", "system.db-wal", "system.db-shm"}
MAX_FILE_BYTES = 200 * 1024 * 1024


def snapshot_db(src, dest):
    """Consistent copy of a live SQLite database, integrity-checked."""
    s = sqlite3.connect(str(src))
    d = sqlite3.connect(str(dest))
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()
    chk = sqlite3.connect(str(dest))
    try:
        result = chk.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        chk.close()
    if result != "ok":
        raise RuntimeError("snapshot failed integrity check: " + str(result))


def create_backup(data_dir=DATA_DIR, db_path=DB_PATH, backup_dir=BACKUP_DIR, keep=KEEP):
    """Write a verified dated zip, prune old ones. Returns (zip_path, skipped_files)."""
    data_dir = pathlib.Path(data_dir)
    backup_dir = pathlib.Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    final = backup_dir / ("yt-backup-%s.zip" % stamp)
    tmp = backup_dir / (final.name + ".tmp")
    skipped = []
    try:
        with tempfile.TemporaryDirectory() as td:
            snap = pathlib.Path(td) / "system.db"
            snapshot_db(db_path, snap)
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(snap, "system.db")
                for p in sorted(data_dir.rglob("*")):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(data_dir)
                    if rel.parts[0] in SKIP_DIRS or p.name in SKIP_FILES:
                        continue
                    if p.stat().st_size > MAX_FILE_BYTES:
                        skipped.append(str(rel))
                        continue
                    z.write(p, "data/" + rel.as_posix())
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None or "system.db" not in z.namelist():
                raise RuntimeError("backup zip failed verification")
        os.replace(tmp, final)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    for old in sorted(backup_dir.glob("yt-backup-*.zip"))[:-keep]:
        old.unlink()
    return final, skipped


def restore(zip_path, target_dir):
    """Extract a backup into an EMPTY folder. Never touches live data."""
    target = pathlib.Path(target_dir)
    if target.exists() and any(target.iterdir()):
        raise RuntimeError("restore target must be an empty folder")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(target)
    return target


if __name__ == "__main__":
    path, skipped = create_backup()
    print("backup written:", path)
    if skipped:
        print("skipped (too large):", skipped)
