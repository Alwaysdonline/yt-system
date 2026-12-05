CREATE TABLE approvals (
  id INTEGER PRIMARY KEY,
  channel_id INTEGER NOT NULL,
  video_id INTEGER NOT NULL,
  version_id INTEGER NOT NULL REFERENCES video_versions(id),
  content_hash TEXT NOT NULL,
  decision TEXT NOT NULL CHECK (decision IN ('approved','rejected','changes_requested')),
  note TEXT,
  method TEXT,
  decided_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (video_id, channel_id) REFERENCES videos(id, channel_id)
);

CREATE TABLE publications (
  id INTEGER PRIMARY KEY,
  channel_id INTEGER NOT NULL,
  video_id INTEGER NOT NULL,
  version_id INTEGER NOT NULL REFERENCES video_versions(id),
  content_hash TEXT NOT NULL UNIQUE,
  platform TEXT NOT NULL DEFAULT 'youtube',
  external_video_id TEXT,
  privacy_status TEXT NOT NULL DEFAULT 'private',
  publish_at TEXT,
  status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN
    ('queued','uploading','scheduled','published','failed')),
  error TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (video_id, channel_id) REFERENCES videos(id, channel_id)
);

CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  channel_id INTEGER,
  detail_json TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TRIGGER approvals_hash_matches
BEFORE INSERT ON approvals
WHEN NOT EXISTS (SELECT 1 FROM video_versions v
  WHERE v.id = NEW.version_id AND v.video_id = NEW.video_id
    AND v.content_hash = NEW.content_hash)
BEGIN
  SELECT RAISE(ABORT, 'approval hash does not match the video version');
END;

CREATE TRIGGER publications_require_approval
BEFORE INSERT ON publications
WHEN NOT EXISTS (SELECT 1 FROM approvals a
  WHERE a.id = (SELECT MAX(id) FROM approvals WHERE version_id = NEW.version_id)
    AND a.decision = 'approved' AND a.content_hash = NEW.content_hash)
BEGIN
  SELECT RAISE(ABORT, 'publication requires a current matching approval');
END;
