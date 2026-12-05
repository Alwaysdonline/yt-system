# YouTube AI System - Progress

- Project root: D:\yt-system (app, data, work, logs, docs, .venv)
- Python 3.12.10 in .venv (system also has 3.13, not used)
- FFmpeg 9.1 (gyan.dev full build) installed and working
- Phone = supervision only. All processing on the Windows PC.
- Budget strictly 0 INR. Every public publish needs explicit per-video approval.
- Backups: working copy D:\yt-system, small-data backup C:\yt-backups, code on private GitHub (Alwaysdonline/yt-system, pushed OK)
- Verified Dec 2026: unverified YouTube API projects are no longer forced private (set privacyStatus explicitly). OAuth Testing mode expires tokens in 7 days, so publish the consent screen.
- Approval fingerprints: SHA-256 over video + thumbnail + metadata + schedule. Dashboard PIN: scrypt or Argon2, never SHA-256.

## Not done yet
- Ollama and a small local model
- Backup script (to C:\yt-backups)
- Phase 1: database + job queue
- Intel Quick Sync encoding test (untested)
