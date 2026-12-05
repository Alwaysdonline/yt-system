import json
from contextlib import contextmanager

NON_RETRYABLE_KINDS = {"publish_upload"}


@contextmanager
def _tx(con):
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def _event(con, task_id, event, detail=None):
    con.execute(
        "INSERT INTO task_events(task_id, event, detail) VALUES(?,?,?)",
        (task_id, event, detail),
    )


def enqueue(con, agent, kind, channel_id=None, video_id=None, payload=None,
            priority=5, delay_s=0, depends_on=(), max_attempts=3):
    """Add a task. Lower priority number runs first. Returns the task id."""
    with _tx(con):
        cur = con.execute(
            "INSERT INTO tasks(channel_id, video_id, agent, kind, priority, "
            "max_attempts, input_json, run_after) VALUES(?,?,?,?,?,?,?, "
            "CASE WHEN ? > 0 THEN datetime('now', ?) END)",
            (channel_id, video_id, agent, kind, priority, max_attempts,
             json.dumps(payload) if payload is not None else None,
             delay_s, "+%d seconds" % delay_s),
        )
        task_id = cur.lastrowid
        for dep in depends_on:
            con.execute(
                "INSERT INTO task_dependencies(task_id, depends_on_task_id) VALUES(?,?)",
                (task_id, dep),
            )
        _event(con, task_id, "enqueued")
    return task_id


def claim_next(con, worker, agent=None):
    """Atomically take the next ready task, or return None."""
    with _tx(con):
        row = con.execute(
            "SELECT t.id FROM tasks t WHERE t.status='pending' "
            "AND (t.run_after IS NULL OR t.run_after <= datetime('now')) "
            "AND (:agent IS NULL OR t.agent = :agent) "
            "AND NOT EXISTS (SELECT 1 FROM task_dependencies d "
            "  JOIN tasks p ON p.id = d.depends_on_task_id "
            "  WHERE d.task_id = t.id AND p.status != 'done') "
            "ORDER BY t.priority, t.id LIMIT 1",
            {"agent": agent},
        ).fetchone()
        if row is None:
            return None
        con.execute(
            "UPDATE tasks SET status='running', attempts=attempts+1, "
            "locked_by=?, locked_at=datetime('now'), updated_at=datetime('now') "
            "WHERE id=?",
            (worker, row["id"]),
        )
        _event(con, row["id"], "claimed", worker)
        return con.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone()


def complete(con, task_id, worker, output=None):
    with _tx(con):
        cur = con.execute(
            "UPDATE tasks SET status='done', output_json=?, error=NULL, "
            "locked_by=NULL, locked_at=NULL, updated_at=datetime('now') "
            "WHERE id=? AND status='running' AND locked_by=?",
            (json.dumps(output) if output is not None else None, task_id, worker),
        )
        if cur.rowcount == 0:
            raise RuntimeError("task %s is not running under worker %s" % (task_id, worker))
        _event(con, task_id, "done")


def fail(con, task_id, worker, error, retry_delay_s=60):
    """Retry later, or give up. Returns 'retrying' or 'failed'."""
    with _tx(con):
        t = con.execute(
            "SELECT * FROM tasks WHERE id=? AND status='running' AND locked_by=?",
            (task_id, worker),
        ).fetchone()
        if t is None:
            raise RuntimeError("task %s is not running under worker %s" % (task_id, worker))
        final = t["kind"] in NON_RETRYABLE_KINDS or t["attempts"] >= t["max_attempts"]
        if final:
            con.execute(
                "UPDATE tasks SET status='failed', error=?, locked_by=NULL, "
                "locked_at=NULL, updated_at=datetime('now') WHERE id=?",
                (error, task_id),
            )
            con.execute(
                "UPDATE tasks SET status='blocked', updated_at=datetime('now') "
                "WHERE status='pending' AND id IN "
                "(SELECT task_id FROM task_dependencies WHERE depends_on_task_id=?)",
                (task_id,),
            )
            _event(con, task_id, "failed", error)
            return "failed"
        con.execute(
            "UPDATE tasks SET status='pending', error=?, "
            "run_after=datetime('now', ?), locked_by=NULL, locked_at=NULL, "
            "updated_at=datetime('now') WHERE id=?",
            (error, "+%d seconds" % (retry_delay_s * t["attempts"]), task_id),
        )
        _event(con, task_id, "retry_scheduled", error)
        return "retrying"


def recover_stale(con, stale_after_s=900):
    """Startup recovery: handle tasks left 'running' by a crash or power loss."""
    recovered = []
    with _tx(con):
        rows = con.execute(
            "SELECT id, kind FROM tasks WHERE status='running' "
            "AND locked_at <= datetime('now', ?)",
            ("-%d seconds" % stale_after_s,),
        ).fetchall()
        for r in rows:
            if r["kind"] in NON_RETRYABLE_KINDS:
                con.execute(
                    "UPDATE tasks SET status='blocked', "
                    "error='interrupted; check manually before retrying', "
                    "locked_by=NULL, locked_at=NULL, updated_at=datetime('now') WHERE id=?",
                    (r["id"],),
                )
                _event(con, r["id"], "blocked_after_interruption")
            else:
                con.execute(
                    "UPDATE tasks SET status='pending', locked_by=NULL, "
                    "locked_at=NULL, updated_at=datetime('now') WHERE id=?",
                    (r["id"],),
                )
                _event(con, r["id"], "recovered")
            recovered.append((r["id"], r["kind"]))
    return recovered
