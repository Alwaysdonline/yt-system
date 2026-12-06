# YouTube AI System - Progress

## Environment (done)
- Project root D:\yt-system (app, data, work, logs, docs, .venv). Python 3.12.10 in .venv.
- FFmpeg 9.1, Ollama 0.40.21 (models stored in D:\ollama-models). Packages in requirements.txt.
- GitHub (private): Alwaysdonline/yt-system. Backups: C:\yt-backups (7 kept).

## Rules
- Budget strictly 0 INR. Phone = supervision only. Every public publish needs explicit per-video approval.
- Verified Dec 2026: unverified YouTube API projects no longer forced private; always set privacyStatus explicitly. OAuth Testing mode expires tokens in 7 days.
- Approval fingerprint: SHA-256 over video + thumbnail + metadata + schedule. Dashboard PIN: scrypt or Argon2.

## Plan decisions
- Heavy work (bigger models, image generation) goes to Kaggle free GPU in batches (verified account, about 30 GPU-hours/week, quota unconfirmed). Quick tasks run on the local model.
- Animation: cut-out 2D (layered parts animated by code and FFmpeg), swappable module, style chosen later, must stay consistent.
- Local model only drafts; facts must be checked against sources (a 4B model claimed we never saw a black hole).

## Built and tested
- app/ytsys/db.py + migrations 001-003 (core, tasks, approval/publish); test_schema.py passes.
- app/ytsys/taskqueue.py (priority, dependencies, retries, crash recovery, uploads never auto-retried); test_queue.py passes.
- app/ytsys/backup.py (SQLite-safe snapshot, verified zip, restore into empty folder); test_backup.py passes.
- app/ytsys/llm.py local model connector with reasoning cleanup. qwen3:4b thinks about 600 hidden tokens per reply (about 7.5 tok/s, 36-107 s for short replies).

## In progress
- Pulling qwen3:4b-instruct (non-thinking). Then run app/diag2.py and app/compare.py on it and decide the default model.

## Not done yet
- Kaggle connection (CLI, API token in Credential Manager, GPU test notebook, queue job type)
- Worker loop, dashboard, Telegram bot (token must stay secret), publisher, scheduled backups
- Intel Quick Sync encoding test (untested)
