# Smriti Saathi

**[Open the live demo](https://smriti-saathi-pxqw.onrender.com/)**

[Elder companion](https://smriti-saathi-pxqw.onrender.com/elder) · [Caregiver dashboard](https://smriti-saathi-pxqw.onrender.com/caregiver) · [Demo controls](https://smriti-saathi-pxqw.onrender.com/demo)

The public demo uses shared sample data and may take a minute to wake up.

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
(SMS via Twilio, Sarvam STT/TTS) falls back gracefully and shows "key not
set" in the dashboard's Integrations panel.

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
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | Real SMS delivery via Twilio. Without these, SMS goes to the `outbox` table, shown as "simulated". |
| `SARVAM_API_KEY` | Reserved for a future server-side STT/TTS adapter (not required; the browser's Web Speech API is used by default). |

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

- `backend/` — FastAPI app, SQLite models, interpreter, escalation engine,
  insights, games, seed data, and tests (owned by this agent).
- `frontend/` — React/Vite/TypeScript dashboard and elder screen (owned by
  the frontend agent, built separately).
- `Dockerfile`, `docker-compose.yml` — single-container multi-stage build
  serving both on port 3000.
