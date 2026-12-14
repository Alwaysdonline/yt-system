ALTER TABLE approvals ADD COLUMN publish_at TEXT;
CREATE INDEX idx_approvals_video ON approvals(video_id, id);

CREATE TRIGGER approvals_approved_needs_time
BEFORE INSERT ON approvals
WHEN NEW.decision = 'approved' AND (NEW.publish_at IS NULL OR NEW.publish_at = '')
BEGIN
  SELECT RAISE(ABORT, 'an approval must include a publish time');
END;

CREATE TRIGGER publications_block_demo
BEFORE INSERT ON publications
WHEN EXISTS (SELECT 1 FROM video_versions v WHERE v.id = NEW.version_id
  AND json_extract(v.metadata_json, '$.demo') = 1)
BEGIN
  SELECT RAISE(ABORT, 'demo videos cannot be published');
END;

CREATE TRIGGER publications_latest_version
BEFORE INSERT ON publications
WHEN NEW.version_id != (SELECT id FROM video_versions WHERE video_id = NEW.video_id
  ORDER BY version DESC LIMIT 1)
BEGIN
  SELECT RAISE(ABORT, 'only the latest version can be published');
END;
