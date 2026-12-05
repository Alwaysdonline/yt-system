CREATE TABLE channels (
  id INTEGER PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  platform TEXT NOT NULL DEFAULT 'youtube',
  external_id TEXT,
  niche TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','archived')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE channel_settings (
  channel_id INTEGER NOT NULL REFERENCES channels(id),
  key TEXT NOT NULL,
  value_json TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (channel_id, key)
);

CREATE TABLE brand_kits (
  id INTEGER PRIMARY KEY,
  channel_id INTEGER NOT NULL REFERENCES channels(id),
  version INTEGER NOT NULL,
  data_json TEXT NOT NULL,
  is_current INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (channel_id, version)
);

CREATE TABLE videos (
  id INTEGER PRIMARY KEY,
  channel_id INTEGER NOT NULL REFERENCES channels(id),
  title TEXT NOT NULL,
  format TEXT NOT NULL CHECK (format IN ('short','long')),
  status TEXT NOT NULL DEFAULT 'idea' CHECK (status IN
    ('idea','researched','scripted','produced','awaiting_approval',
     'approved','scheduled','published','rejected','failed')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (id, channel_id)
);
CREATE INDEX idx_videos_channel_status ON videos(channel_id, status, created_at);

CREATE TABLE video_versions (
  id INTEGER PRIMARY KEY,
  video_id INTEGER NOT NULL,
  channel_id INTEGER NOT NULL,
  version INTEGER NOT NULL,
  content_hash TEXT NOT NULL,
  metadata_json TEXT,
  file_path TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (video_id, version),
  FOREIGN KEY (video_id, channel_id) REFERENCES videos(id, channel_id)
);

CREATE TRIGGER video_versions_immutable
BEFORE UPDATE OF content_hash ON video_versions
BEGIN
  SELECT RAISE(ABORT, 'content_hash cannot change; create a new version');
END;
