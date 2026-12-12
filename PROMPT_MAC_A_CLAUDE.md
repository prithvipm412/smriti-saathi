# Mac A · Claude Code — Backend for the Android app

You are one of three agents. Codex (same Mac) owns `frontend/` except `frontend/android/`. Another Claude Code on a second Mac owns `frontend/android/`. Read `ANDROID_MVP_PLAN.md` fully first.

## Rules
- Work only on branch `mob-backend` (created from `finale`). Never touch `main`.
- You own ONLY: `backend/`, `Dockerfile`, `docker-compose.yml`, `docs/`, `README.md`, `scripts/`, `LICENSE`, `CONTRIBUTING.md`, `.env.example`, `.gitignore`.
- Never read or print `.env`. Never commit keys. Keep `docker compose up --build` working with no `.env`.
- After each step: run `pytest` (inside Docker is fine), commit, `git push -u origin mob-backend`, and give a 3-line summary.
- Ask before creating any account or spending money.

## Step 1 — Contract first (do this within 20 minutes, then push)
Write `docs/MOBILE_CONTRACT.md` describing every endpoint and event the Android app needs, building on `API_CONTRACT.md`:
- Pairing: `POST /api/pair/start` (caregiver, logged in) → 6-digit code, expires in 10 min; `POST /api/pair/claim` {code, role, device_name} → device token.
- Auth: caregiver register/login/logout (session cookie + bearer token for the app), `GET /api/me`.
- Device: every app request sends `Authorization: Bearer <device token>`; SSE accepts the token as a query parameter.
- Schedule for the phone: `GET /api/schedule?days=2` → upcoming doses and check-ins with stable IDs, so the phone can schedule local alarms; `schedule_version` changes whenever medicines or times change, and the SSE event `schedule_changed` tells the phone to refetch.
- Notification actions: answering "Le li" from a notification posts to `/api/answers` with the dose ID and an idempotency key.
- Optional STT: `POST /api/stt` (audio upload, ≤30 s) → transcript alternatives; returns 404 `{"detail":"key not set"}` without `SARVAM_API_KEY`.
- Optional push: `POST /api/push/register` {fcm_token}; server sends FCM only if Firebase credentials are configured.
- Daily summary: `GET /api/summary/today` and SSE `daily_summary`.
Push this file immediately so Codex can build against it.

## Step 2 — Home mode
- `APP_MODE=home|demo` (default `demo` for the hackathon compose file, `home` documented for households). Home: no demo endpoints, no virtual clock, no seed; a setup endpoint the first-run wizard calls (elder profile, medicines, check-in times, contacts, quiet hours, consent).
- All times stored in UTC, scheduled in `HOUSEHOLD_TZ` (default `Asia/Kolkata`); tests for midnight rollover.

## Step 3 — Pairing, auth, CORS
- Implement Step 1's auth and pairing. Passwords hashed (bcrypt/argon2), login rate-limited, tokens revocable.
- CORS: allow `https://localhost`, `capacitor://localhost`, `http://localhost:5173` and the web origin.

## Step 4 — Schedule API and sync
- `/api/schedule`, `schedule_version`, `schedule_changed` SSE. The ladder must treat a confirmation arriving from a notification action exactly like one from the app (idempotent).

## Step 5 — Data safety and health
- Alembic migrations, daily SQLite backup to `DATA_DIR/backups/` (keep 14), JSON export endpoint, rotating log file, `/api/health` includes the scheduler's last tick.

## Step 6 — P1 extras (only after Steps 1–5 pass)
- Daily family summary generated at 20:00 household time (deterministic text, no LLM needed).
- Optional Sarvam Saaras v4 STT endpoint (check https://docs.sarvam.ai/llms.txt for the exact request; code-mixed Hindi–English). Never print the key.
- Optional FCM sending (service account JSON path from env; disabled cleanly when unset).

## Step 7 — Open source and docs
- `LICENSE` (Apache-2.0), `CONTRIBUTING.md`, README sections: what it is, web quick start, Android build (point to `frontend/android/README_ANDROID.md`, which Mac B writes), home vs demo mode, keys and what each enables, privacy, "not a medical device".
- Script `scripts/tunnel.sh` that runs `cloudflared tunnel --url http://localhost:3000` and prints the HTTPS URL for the phones.

## Done when
All tests pass (add tests for pairing, auth, schedule versioning, notification-action idempotency, home mode, midnight), Docker works with no `.env`, and everything is pushed to `mob-backend`. Then tell me it is ready to merge into `finale`.
