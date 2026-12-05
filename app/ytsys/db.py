import pathlib
import sqlite3

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
MIGRATIONS = APP_DIR / "migrations"
DB_PATH = APP_DIR.parent / "data" / "system.db"


def connect(path=DB_PATH):
    """Open the database with safe settings (WAL, foreign keys, busy timeout)."""
    if str(path) != ":memory:":
        pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def migrate(con, migrations_dir=MIGRATIONS):
    """Apply numbered .sql files that have not run yet. Each runs in one transaction."""
    con.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
        "applied_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    done = {r["version"] for r in con.execute("SELECT version FROM schema_migrations")}
    applied = []
    for f in sorted(pathlib.Path(migrations_dir).glob("*.sql")):
        version = int(f.name.split("_", 1)[0])
        if version in done:
            continue
        sql = f.read_text(encoding="utf-8-sig")
        script = (
            "BEGIN;\n" + sql +
            "\nINSERT INTO schema_migrations(version, name) VALUES("
            + str(version) + ", '" + f.stem + "');\nCOMMIT;"
        )
        try:
            con.executescript(script)
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        applied.append(f.name)
    return applied


if __name__ == "__main__":
    c = connect()
    print("applied:", migrate(c))
    print("database:", DB_PATH)
