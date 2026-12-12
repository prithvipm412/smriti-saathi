# Smriti Saathi

Smriti Saathi is a voice-first companion for elderly people with early memory
decline, paired with an action-oriented dashboard for their family caregiver.
Elderly people living with memory decline often forget tablets, skip meals,
repeat the same questions, get little mental stimulation, and nobody notices
a problem until it becomes a crisis. Smriti Saathi gives the elder one big
button and a calm voice that checks in twice a day, reminds them about
medicines until they confirm, escalates to family when there's no answer,
raises an urgent alert on distress phrases, and plays short adaptive memory
games — while the caregiver gets today's status, alerts with reasons and
next actions, a weekly "change from usual" explanation, voice messages, and
a doctor-ready summary. **It never diagnoses.**

The headline promise: **a missed dose is never silently lost, and a reminder
never fires twice.**

## Quick start

```bash
git clone <this-repo>
cd smriti-saathi
docker compose up --build
```

Open **http://localhost:3000** in **Chrome** (for Web Speech API support)
and allow microphone access when prompted on the elder screen.

No `.env` file or secret keys are required — every optional integration
(SMS via Twilio, Sarvam STT/TTS, FCM push) falls back gracefully and shows
"key not set" in the dashboard's Integrations panel.

## Android build

The web app above also ships as a native Android app (Capacitor-wrapped,
same backend). See `frontend/android/README_ANDROID.md` for building and
installing the APK. The backend-side pieces it depends on — pairing,
device tokens, the phone-friendly schedule feed, notification-action
answers — are documented in `docs/MOBILE_CONTRACT.md`. To let a phone on
the same Wi-Fi/hotspot reach a backend running on your laptop, run
`scripts/tunnel.sh` and use the printed `https://*.trycloudflare.com` URL
as the server address in the app's first-run setup.

## Home mode vs. demo mode

Set with the `APP_MODE` environment variable (`.env.example`):

- **`demo`** (default) — what this README's quick start and walkthrough
  use. A virtual clock (speed 1× or 60×), 14 days of seed history, and the
  `/api/demo/*` endpoints for driving the demo without waiting in real
  time. A fixed demo caregiver login and device tokens are seeded too —
  see `docs/MOBILE_CONTRACT.md`.
- **`home`** — for an actual household. No seed data, no virtual clock
  (real time only, in `HOUSEHOLD_TZ`), no `/api/demo/*` endpoints. On
  first run, a caregiver registers (`POST /api/auth/register`) and then
  calls `POST /api/setup` (elder profile, medicines, check-in times,
  contacts, quiet hours, consent) before anything else works — the elder
  and family phones then pair to that household with a 6-digit code
  (`POST /api/pair/start` / `POST /api/pair/claim`).

## Demo walkthrough

1. Open `/elder` and `/caregiver` side by side (two windows/tabs).
2. On `/demo` (or the floating demo panel), set speed to **60×** (1 virtual
   minute = 1 real second).
3. Click "Trigger medicine reminder now". The elder screen speaks the
   reminder — say **"haan"** (or tap the green button) and watch the
   caregiver dashboard show "confirmed" within a couple of seconds.
4. Trigger another reminder and stay silent. Watch the escalation ladder on
   the caregiver dashboard: a second reminder (~5s), a caregiver alert
   (~15s), an SMS fallback (~25s, simulated in the Outbox), and a backup
   contact alert (~30s) — all without a single duplicated step.
5. Say **"main gir gayi"** or **"madad karo"** on the elder screen to see a
   critical distress alert appear on the dashboard in under 3 seconds.
6. Say **"Smriti band karo"** to pause the elder screen; press the button to
   resume.
7. Open the caregiver dashboard's "This week" tab — the **Change from
   usual** card is visible immediately from the 14-day seed history.

## Architecture

```
┌─────────────┐        SSE (clock, reminder, checkin, alert, ...)
│ Elder screen │◄───────────────────────────────┐
└─────┬───────┘                                 │
      │ POST /api/interpret, /api/answers        │
      ▼                                         │
┌─────────────────────────────────────────┐      │
│              FastAPI app                 │      │
│  routes/*  ──  interpret/ (lexicons)      │      │
│             ──  engine/  (scheduler,      │──────┘
│                 ladder, tick, alerts)     │
│             ──  insights/ (metrics,       │
│                 baseline, change)         │
│             ──  games/   (words, adapt)   │
│                                           │
│  asyncio tick loop (every 5s, virtual     │
│  clock) writes all state to SQLite        │
└──────────────┬────────────────────────────┘
               │ SSE (dose_update, alert, insights_update, ...)
               ▼
      ┌──────────────────┐
      │ Caregiver dashboard│
      └──────────────────┘
```

A single background asyncio task ticks every 5 real seconds. All scheduling
state (doses, check-ins, alert steps) lives in SQLite — never only in memory
— so the engine is restart-safe. The frontend's build output is served by
the same FastAPI process from `/`, with API routes under `/api`.

## Reliability guarantees

- **Exactly once.** Every ladder step (`remind_1`, `remind_2`,
  `alert_caregiver`, `sms_fallback`, `alert_backup`) is written with an
  INSERT guarded by a `UNIQUE(dose_id, step)` (or `alert_id, step`)
  constraint. A duplicate insert raises `IntegrityError`, which is caught
  and skipped. Running the tick function twice at the same virtual time, or
  restarting the whole process, never duplicates a reminder, an alert, or an
  SMS.
- **Distress bypasses everything.** Distress phrases are checked first, on
  every utterance, in every conversation state, and immediately create a
  critical alert — even inside noisy/unclear speech, and even during quiet
  hours.
- **Quiet hours queue, they don't drop.** Non-critical alert delivery
  (`alert_caregiver`, `sms_fallback`, `alert_backup`) is deferred while
  quiet hours are active; because the underlying step hasn't been recorded
  yet, the very next tick after quiet hours end delivers it — nothing is
  lost.
- **Idempotent answers.** `/api/answers` takes a client-generated
  idempotency key; a repeated key is a no-op (`duplicate: true`) so a flaky
  network retry can never double-record an answer.
- **Offline-safe reminders.** If no elder-screen SSE client is connected
  when a reminder is due, the ladder still runs (the caregiver is still
  alerted at T+15) and the dashboard shows the device as offline.

## Privacy

- The microphone is only active during an active conversation turn on the
  elder screen — never always-on.
- The server never receives or stores the elder's raw audio. The browser's
  Web Speech API does speech-to-text locally in the browser (which may be
  processed by the browser vendor's speech service); only the resulting
  text and a confidence score are sent to the backend.
- Caregiver voice messages (recorded on the dashboard, played back to the
  elder) are audio files stored only in the Docker volume (`DATA_DIR`) —
  never uploaded anywhere else.

## Optional integrations

All optional. The app runs fully without any of them — missing keys just
show as "key not set" in `/api/integrations` and the dashboard, and every
feature falls back gracefully (SMS → an in-app simulated Outbox).

| Variable | Enables |
|---|---|
| `APP_MODE` | `demo` (default, hackathon virtual clock + seed) or `home` (real households). See "Home mode vs. demo mode" above. |
| `HOUSEHOLD_TZ` | IANA timezone (default `Asia/Kolkata`) all scheduling and the daily summary use. |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | Real SMS delivery via Twilio. Without these, SMS goes to the `outbox` table, shown as "simulated". |
| `SARVAM_API_KEY` | Server-side Hindi–English speech recognition (`POST /api/stt`, Sarvam Saaras v4) for the Android app. Without it, `/api/stt` returns 404 and the app relies on on-device recognition only; the web app always uses the browser's Web Speech API regardless. |
| `FCM_SERVICE_ACCOUNT_PATH` | Path to a Firebase service-account JSON file. Enables push notifications (new alert, daily summary) to family phones. Without it, the app relies on SSE-while-open plus the SMS fallback above. |

Copy `.env.example` to `.env` and fill in any of these if you have them —
`docker-compose.yml` reads them with `${VAR:-}` defaults, so a missing
`.env` file is never an error.

## Not a medical device

Smriti Saathi does not diagnose, score, or stage any medical condition. The
"Change from usual" card and doctor summary describe observed patterns only
(missed check-ins, repeated questions, slower responses) and explicitly
note simple, non-clinical explanations may apply. Every summary ends with:
*"This summary supports a conversation with a doctor. It is not a
diagnosis."*

## Running tests

```bash
docker compose run --rm app pytest
```

Or locally, from `backend/`:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

## Repository layout

- `backend/` — FastAPI app, SQLite models + Alembic migrations, interpreter,
  escalation engine, insights, games, seed data, and tests.
- `frontend/` — React/Vite/TypeScript dashboard and elder screen, built
  separately.
- `frontend/android/` — Capacitor-wrapped Android app and native plugins.
- `docs/API_CONTRACT.md`, `docs/MOBILE_CONTRACT.md` — the shared interface
  between backend and frontend/Android.
- `Dockerfile`, `docker-compose.yml` — single-container multi-stage build
  serving both on port 3000.
- `scripts/tunnel.sh` — HTTPS tunnel for reaching a laptop-hosted backend
  from a phone on demo day.

## Contributing

See `CONTRIBUTING.md`. Licensed under [Apache-2.0](LICENSE).
