# Contributing to Smriti Saathi

Thanks for considering a contribution. Smriti Saathi is a hobby/hackathon
project turned into an open-source Android + web app for households caring
for an elder with memory decline — contributions that make it more
reliable, more accessible, or usable in more languages are especially
welcome.

## Ground rules

- **Reliability over features.** A missed dose must never be silently
  lost and a reminder must never fire twice. Any change touching the
  escalation ladder (`backend/app/engine/`) needs a test proving both
  properties still hold.
- **Keys stay optional.** Nothing in this app may require a paid API key
  to run. If you add an integration (SMS, STT, push), it must fail
  gracefully — shown as "key not set" / disabled — when its credentials
  are absent, exactly like Twilio, Sarvam and FCM do today.
- **No raw audio leaves the device without consent.** The elder's speech
  is transcribed client-side by default; the optional server-side STT
  endpoint (`POST /api/stt`) is opt-in via `SARVAM_API_KEY` and the audio
  is forwarded, never stored, by the backend.
- **This is not a medical device.** Don't add anything that diagnoses,
  scores, or stages a medical condition. Pattern/anomaly language only
  ("missed 2 check-ins, usually 0"), always paired with the existing
  disclaimer.

## Project layout and ownership

- `backend/` — FastAPI app: models, routes, the escalation engine,
  interpreter, insights, games, migrations (Alembic), tests.
- `frontend/` — React/Vite/TypeScript web dashboard and elder screen.
- `frontend/android/` — Capacitor-wrapped Android app and native plugins.
- `docs/API_CONTRACT.md` / `docs/MOBILE_CONTRACT.md` — the shared
  interface between backend and frontend/Android. If your change alters a
  request/response shape, update the relevant contract file in the same
  PR — don't let frontend and backend silently diverge.

## Local setup

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

Or run everything (web UI + backend) the same way the Docker image does:

```bash
docker compose up --build
```

See the README for `APP_MODE`, `HOUSEHOLD_TZ` and the other environment
variables.

## Making a change

1. Open an issue first for anything beyond a small fix — especially UI/UX
   changes, since this app is designed for low-vision, low-tech-literacy
   users and some constraints (large text, one button, Hindi-first) are
   deliberate.
2. Add or update tests. `backend/tests/` is the bar: every escalation path,
   every idempotency guarantee, every mode (`demo`/`home`) switch should
   have a test that would fail if the behavior regressed.
3. Run `pytest` inside `backend/` (or `docker compose run --rm app pytest`)
   before opening a PR.
4. Keep PRs scoped to one concern. A reminder-ladder fix and a dashboard
   restyle should be two PRs.
5. Describe *why* in the PR description, not just what changed — especially
   for anything touching timing (quiet hours, escalation minutes, the
   virtual clock).

## Reporting bugs / security issues

Open a GitHub issue for ordinary bugs. For anything involving exposed
credentials or a way to bypass the escalation ladder undetected, please
open a private security advisory instead of a public issue.
