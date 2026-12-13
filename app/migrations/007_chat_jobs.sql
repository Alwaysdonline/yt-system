CREATE TABLE chat_jobs (
  id INTEGER PRIMARY KEY,
  conversation_id INTEGER NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE,
  model_kind TEXT NOT NULL CHECK (model_kind IN ('fast','deep')),
  status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','done','failed','interrupted')),
  error TEXT,
  started_at TEXT NOT NULL DEFAULT (datetime('now')),
  finished_at TEXT
);
CREATE UNIQUE INDEX one_running_chat_job ON chat_jobs(status) WHERE status = 'running';
CREATE INDEX idx_chat_jobs_conv ON chat_jobs(conversation_id, id);
