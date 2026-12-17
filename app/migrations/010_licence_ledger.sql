CREATE TABLE licence_ledger (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('voice','font','image','video','music','sound','other')),
  name TEXT NOT NULL,
  source_url TEXT,
  creator TEXT,
  licence TEXT NOT NULL,
  attribution TEXT,
  commercial_use TEXT NOT NULL CHECK (commercial_use IN ('yes','no','unknown')),
  cleared INTEGER NOT NULL DEFAULT 0 CHECK (cleared IN (0,1)),
  notes TEXT,
  settings_json TEXT,
  verified_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (kind, name)
);

CREATE TRIGGER ledger_cleared_needs_commercial_yes_insert
BEFORE INSERT ON licence_ledger
WHEN NEW.cleared = 1 AND NEW.commercial_use != 'yes'
BEGIN
  SELECT RAISE(ABORT, 'an asset can only be cleared when commercial use is confirmed as yes');
END;

CREATE TRIGGER ledger_cleared_needs_commercial_yes_update
BEFORE UPDATE ON licence_ledger
WHEN NEW.cleared = 1 AND NEW.commercial_use != 'yes'
BEGIN
  SELECT RAISE(ABORT, 'an asset can only be cleared when commercial use is confirmed as yes');
END;

CREATE TRIGGER publications_block_uncleared
BEFORE INSERT ON publications
WHEN EXISTS (
  SELECT 1 FROM video_versions v, json_each(v.metadata_json, '$.ledger_ids') j
  JOIN licence_ledger l ON l.id = j.value
  WHERE v.id = NEW.version_id AND l.cleared = 0)
BEGIN
  SELECT RAISE(ABORT, 'a licence in this video is not cleared for publishing');
END;

INSERT INTO licence_ledger(kind, name, source_url, creator, licence, attribution, commercial_use, cleared, notes, settings_json)
VALUES('voice', 'en_US-arctic-medium',
 'https://huggingface.co/rhasspy/piper-voices/tree/f8b247c49cceeeddfad1e3feaa368c17309f09f7/en/en_US/arctic/medium',
 'CMU ARCTIC dataset (festvox.org/cmu_arctic); voice model by the Piper project',
 'Model card says "See LICENSE file" but no LICENSE file is in the folder. Finetuned from en_US-lessac-medium, whose Blizzard 2013 data licence is non-commercial research only.',
 'unknown', 'unknown', 0,
 'NOT CLEARED. Test voice only. Must not be used in published videos unless its licence is verified.',
 '{"model":"en_US-arctic-medium","speaker":0}');
