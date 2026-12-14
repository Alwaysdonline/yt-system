CREATE TABLE worker_heartbeat (
  worker TEXT PRIMARY KEY,
  pid INTEGER NOT NULL,
  started_at TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('running','paused','stopped')),
  current_task INTEGER
);
