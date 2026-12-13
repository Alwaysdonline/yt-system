# YouTube AI System - Progress

## Environment
- Project root D:\yt-system (app, data, work, logs, docs, kaggle, .venv). Python 3.12 in .venv.
- FFmpeg 9.1, Ollama (models in D:\ollama-models). Packages: requirements.txt.
- GitHub (private): Alwaysdonline/yt-system. Backups: C:\yt-backups (7 kept, backup script is manual for now).
- package.json / node_modules in the root come from an unrelated `npm install omniroute` experiment. Not used by this system. A security scanner flagged that package; the owner chose to leave it.

## Rules
- Budget strictly 0 INR. Phone = supervision only. Every public publish needs explicit per-video approval of that exact video.
- YouTube API: unverified projects are no longer forced private (since 2026-11-02); always set privacyStatus explicitly. OAuth Testing mode expires tokens in 7 days.
- Approval fingerprint: SHA-256 over video + thumbnail + metadata + schedule. Passwords: scrypt.

## Decisions
- Local models: qwen3:4b-instruct (fast) and qwen3:4b (deep, thinking). Local model only drafts; facts need sources. ~7-12 tokens/s on CPU.
- Kaggle: optional boost only. CPU jobs run fine; GPU batch jobs sat queued 45+ minutes, max 2 GPU sessions at once. Runner needs a timeout, a cap of 2 jobs, and a local fallback before it is wired into the queue.
- Animation plan: cut-out 2D (layered parts animated with code + FFmpeg), swappable module, art style chosen later, must stay consistent. Art generation source still undecided (no GPU).
- Dashboard design: minimal and clean, violet accent, light/dark switch, 4 type styles (undecided), icon strip on PC with 3-line toggle, swipe drawer on phone.

## Built and tested (all test files pass: run each from app\ with ..\.venv\Scripts\python.exe NAME.py)
- db.py + migrations 001-006: core, tasks, approval/publish, services, users, chat. test_schema.py
- taskqueue.py: priority, dependencies, retries, crash recovery; uploads never auto-retried. test_queue.py
- worker.py: loop with PAUSE/STOP files, handlers by agent. test_worker.py. Not yet run as a real service.
- backup.py: verified zip of data + safe DB snapshot. test_backup.py
- llm.py: fast/deep routing, validation fallback, chat stats. aipage.py: AI page (chat + activity + token stats).
- kaggle_runner.py: push, poll, download, usage log. test_kaggle_runner.py. Verified once on a real CPU job.
- auth.py + dashboard.py + ui.py: login, sessions (12 h), lockout (5 fails / 15 min), request tokens, security headers, 8 pages. test_auth.py, test_login.py, test_ui.py, test_dashboard.py, test_ai.py

## Run
- Dashboard (PC only): cd app; ..\.venv\Scripts\python.exe -m uvicorn ytsys.dashboard:create_app --factory --host 127.0.0.1 --port 8000
- Worker: ..\.venv\Scripts\python.exe -m ytsys.worker (Ctrl+C stops; PAUSE/STOP files in data\)
- Backup: ..\.venv\Scripts\python.exe -m ytsys.backup
- Create/reset login: ..\.venv\Scripts\python.exe -m ytsys.auth create-user | set-password

## Not done yet
- HTTPS + safe phone access on home Wi-Fi (plain http sends the password unencrypted)
- Real approval workflow in the dashboard (login now exists), Telegram notifications, worker heartbeat on the dashboard
- Scheduled backups, YouTube publisher (OAuth), first real video (script, Piper narration, FFmpeg render, licensed assets)
- Niche research, brand kit, licence ledger tables, analytics, experiments, weekly report
- Intel Quick Sync encoding test (untested)
