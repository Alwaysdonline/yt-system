import datetime
import hashlib
import json
import pathlib

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent.parent / "data"
MAX_NOTE = 2000
MIN_LEAD_MIN = 10
MAX_LEAD_DAYS = 365


class ApprovalError(Exception):
    """A problem the person can fix; the message is shown on the page."""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_hash(meta, file_hashes):
    body = {k: v for k, v in meta.items() if k != "files"}
    return hashlib.sha256(_canon({"meta": body, "files": file_hashes})).hexdigest()


def resolve_path(rel, data_dir=DATA_DIR):
    base = pathlib.Path(data_dir).resolve()
    p = (base / rel).resolve()
    if not p.is_relative_to(base):
        raise ApprovalError("file path is outside the data folder")
    return p


def _audit(con, actor, action, channel_id, detail):
    con.execute("INSERT INTO audit_log(actor, action, channel_id, detail_json) VALUES(?,?,?,?)",
                (actor, action, channel_id, json.dumps(detail)))


def create_version(con, video_id, meta, files, data_dir=DATA_DIR, actor="system"):
    """Store a new reviewable version. files maps names to paths under data_dir."""
    stored = {k: v for k, v in meta.items() if k != "files"}
    hashes, entries = {}, {}
    for name, rel in files.items():
        p = resolve_path(rel, data_dir)
        if not p.is_file():
            raise ApprovalError("missing file: %s" % rel)
        hashes[name] = sha256_file(p)
        entries[name] = {"path": rel, "sha256": hashes[name]}
    chash = compute_hash(stored, hashes)
    stored["files"] = entries
    con.execute("BEGIN IMMEDIATE")
    try:
        v = con.execute("SELECT channel_id FROM videos WHERE id=?", (video_id,)).fetchone()
        if v is None:
            raise ApprovalError("no such video")
        n = con.execute("SELECT COALESCE(MAX(version),0)+1 FROM video_versions WHERE video_id=?",
                        (video_id,)).fetchone()[0]
        ver_id = con.execute(
            "INSERT INTO video_versions(video_id, channel_id, version, content_hash, metadata_json, file_path) "
            "VALUES(?,?,?,?,?,?)",
            (video_id, v[0], n, chash, json.dumps(stored, ensure_ascii=False), files.get("video"))).lastrowid
        con.execute("UPDATE videos SET status='awaiting_approval', updated_at=datetime('now') WHERE id=?",
                    (video_id,))
        _audit(con, actor, "version_created", v[0], {"video_id": video_id, "version": n, "hash": chash})
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    return ver_id


def verify_version(con, version_id, data_dir=DATA_DIR):
    """Re-read the files and recompute the fingerprint. Returns (ok, reason)."""
    row = con.execute("SELECT content_hash, metadata_json FROM video_versions WHERE id=?",
                      (version_id,)).fetchone()
    if row is None:
        return False, "version not found"
    meta = json.loads(row["metadata_json"] or "{}")
    hashes = {}
    for name, ent in (meta.get("files") or {}).items():
        try:
            p = resolve_path(ent["path"], data_dir)
        except ApprovalError as err:
            return False, str(err)
        if not p.is_file():
            return False, "file missing: %s" % ent["path"]
        hashes[name] = sha256_file(p)
        if hashes[name] != ent["sha256"]:
            return False, "the %s file changed after this version was created" % name
    if compute_hash(meta, hashes) != row["content_hash"]:
        return False, "the content no longer matches its fingerprint"
    return True, "ok"


def parse_publish_at(text, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    try:
        dt = datetime.datetime.fromisoformat((text or "").strip().replace("Z", "+00:00"))
    except ValueError:
        raise ApprovalError("Choose a valid publish date and time.")
    if dt.tzinfo is None:
        raise ApprovalError("The publish time must include a time zone.")
    dt = dt.astimezone(datetime.timezone.utc)
    if dt < now + datetime.timedelta(minutes=MIN_LEAD_MIN):
        raise ApprovalError("The publish time must be at least %d minutes from now." % MIN_LEAD_MIN)
    if dt > now + datetime.timedelta(days=MAX_LEAD_DAYS):
        raise ApprovalError("The publish time must be within a year.")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def uncleared_assets(con, version_id):
    rows = con.execute(
        "SELECT l.kind, l.name FROM video_versions v, json_each(v.metadata_json, '$.ledger_ids') j "
        "JOIN licence_ledger l ON l.id = j.value WHERE v.id=? AND l.cleared=0", (version_id,)).fetchall()
    return ["%s %s" % (r[0], r[1]) for r in rows]


def decide(con, video_id, version_id, decision, note="", confirm="", publish_at="",
           actor="user", data_dir=DATA_DIR, now=None):
    if decision not in ("approved", "rejected", "changes_requested"):
        raise ApprovalError("Unknown decision.")
    note = (note or "").strip()
    if len(note) > MAX_NOTE:
        raise ApprovalError("The note is too long (%d characters at most)." % MAX_NOTE)
    if decision != "approved" and not note:
        raise ApprovalError("Write a note explaining your decision.")
    when = None
    if decision == "approved":
        if confirm != "APPROVE":
            raise ApprovalError("Type the word APPROVE exactly to confirm.")
        when = parse_publish_at(publish_at, now)
    con.execute("BEGIN IMMEDIATE")
    try:
        video = con.execute("SELECT id, channel_id, status FROM videos WHERE id=?", (video_id,)).fetchone()
        if video is None:
            raise ApprovalError("No such video.")
        latest = con.execute("SELECT id, content_hash FROM video_versions WHERE video_id=? "
                             "ORDER BY version DESC LIMIT 1", (video_id,)).fetchone()
        if latest is None:
            raise ApprovalError("This video has no version to review.")
        if latest["id"] != version_id:
            raise ApprovalError("A newer version exists. Reload the page and review that one.")
        if con.execute("SELECT 1 FROM publications WHERE video_id=? AND status != 'failed'",
                       (video_id,)).fetchone():
            raise ApprovalError("This video is already in the publishing queue and can no longer be changed here.")
        allowed = ("awaiting_approval",) if decision == "approved" else ("awaiting_approval", "approved")
        if video["status"] not in allowed:
            raise ApprovalError("This video is not waiting for a decision (stage: %s)." % video["status"])
        if decision == "approved":
            ok, why = verify_version(con, version_id, data_dir)
            if not ok:
                raise ApprovalError("Cannot approve: %s." % why)
            is_demo = con.execute("SELECT json_extract(metadata_json, '$.demo') FROM video_versions WHERE id=?",
                                  (version_id,)).fetchone()[0]
            bad = uncleared_assets(con, version_id)
            if bad and not is_demo:
                raise ApprovalError("Cannot approve: not cleared for publishing: %s. "
                                    "Verify the licence in the ledger first." % ", ".join(bad))
        con.execute(
            "INSERT INTO approvals(channel_id, video_id, version_id, content_hash, decision, note, method, publish_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (video["channel_id"], video_id, version_id, latest["content_hash"], decision, note or None,
             "dashboard:typed_APPROVE" if decision == "approved" else "dashboard", when))
        new_status = {"approved": "approved", "rejected": "rejected", "changes_requested": "scripted"}[decision]
        con.execute("UPDATE videos SET status=?, updated_at=datetime('now') WHERE id=?", (new_status, video_id))
        _audit(con, actor, "decision_" + decision, video["channel_id"],
               {"video_id": video_id, "version_id": version_id, "hash": latest["content_hash"],
                "publish_at": when})
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    return {"decision": decision, "publish_at": when, "hash": latest["content_hash"]}
