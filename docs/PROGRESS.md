# YouTube AI System - Progress

## Environment (done)
- Project root D:\yt-system (app, data, work, logs, docs, .venv). Python 3.12.10 in .venv.
- FFmpeg 9.1 installed. Ollama 0.40.21 installed, OLLAMA_MODELS=D:\ollama-models.
- Packages in requirements.txt: fastapi, uvicorn, jinja2, python-multipart, psutil.
- Git repo pushed to private GitHub: Alwaysdonline/yt-system. Small-data backup folder: C:\yt-backups (script not written yet).

## Rules
- Budget strictly 0 INR. Phone = supervision only. Every public publish needs explicit per-video approval.
- Verified Dec 2026: unverified YouTube API projects no longer forced private; always set privacyStatus explicitly. OAuth Testing mode expires tokens in 7 days.
- Approval fingerprint: SHA-256 over video + thumbnail + metadata + schedule. Dashboard PIN: scrypt or Argon2.

## Phase 1 status
- DONE and tested: app/ytsys/db.py (connect + migrate), migrations 001_core, 002_tasks, 003_approval_publish.
- Safety test app/test_schema.py passes (wrong-channel, no-approval, wrong-hash, duplicate publish, hash edit, rejection after approval all blocked).
- Run tests: cd app; ..\.venv\Scripts\python.exe test_schema.py
- Later migrations to add per agent: niches/research, scripts/thumbnails/captions, fact checks, calendar, monetization, agents/models, notifications.

## Not done yet
- qwen3:4b model download/speed test (unconfirmed)
- Job queue module (claim/complete/retry tasks), backup script, dashboard, Telegram, publisher
- Intel Quick Sync encoding test (untested)
