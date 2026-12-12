CREATE TABLE service_usage (
  id INTEGER PRIMARY KEY,
  service TEXT NOT NULL,
  channel_id INTEGER REFERENCES channels(id),
  task_id INTEGER REFERENCES tasks(id),
  amount REAL NOT NULL,
  unit TEXT NOT NULL,
  note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_service_usage ON service_usage(service, created_at);

CREATE TABLE service_status (
  service TEXT PRIMARY KEY,
  state TEXT NOT NULL CHECK (state IN ('up','degraded','down','limit_reached')),
  detail TEXT,
  weekly_limit REAL,
  limit_unit TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
