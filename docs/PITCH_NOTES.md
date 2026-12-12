# Pitch notes: what's new since Round 2

Round 2 was judged on `main` (`b3227b3`, 1 Dec 2026). Everything below landed afterwards
on `finale`, starting at `19ba5c6` ("Android MVP plan", 12 Dec). The 29–30 Nov fixes
(shared conversation controller, confidence-0 answers, Sarvam voice lines, …) were already
in Round 2. `main` was force-pushed, which changed their hashes but not their content (see
`docs/MAIN_FORCE_PUSH.md`), so they are **not** listed as new.

**Rule for this page:** only items with an automated test or a recorded on-device check are
listed, and each one says which. Current suite: **158 backend tests, 52 Vitest, 47
Playwright** (including axe accessibility checks on every route), all passing on `finale`.

## What's new

### 1. A real Android app (one APK, elder role or family role)
- **Capacitor wrap of the existing React app**, with native code where reliability matters
  (`d73fb8f`, `d43dfc1`).
- **Reminders fire with the app closed:** `setAlarmClock()` exact alarms open a full-screen
  reminder that speaks the prompt and listens. The answer goes through the same backend
  interpreter as the web app. *On-device: alarm on time; full voice round trip ("ले ली" →
  `confirmed`); answers idempotent; answers queued while the server was down and sent
  exactly once after it came back (`TEST_RESULTS.md` Part 2, #2–#8).*
- **Survives reboot:** alarms are re-armed after a full reboot. Testing found a boot-time
  crash, which was fixed and then re-verified on a second reboot. *(Part 2, #10.)*
- **Doze:** the alarm is classified as Doze-exempt and fired on time. *Partial pass: the
  phone wouldn't enter deep idle over USB (#9).*
- **"Baad mein" is a real snooze:** it sends a non-escalating `snoozed` state and re-reminds
  10 minutes later. It no longer raises a false "declined" alert. *(Backend tests and native
  code.)*
- **Pairing:** a 6-digit code pairs the phones (10-minute expiry, single use, rate-limited),
  with separate device tokens and caregiver login. *(Backend tests, plus on-device Part 1:
  fresh install → pair → permissions.)*
- *Limits, said honestly:* tested on **one** physical phone. The two-phone matrix and the
  locked-screen variant were not run.

### 2. Family-recorded reminder voices *(new feature)*
- Family records up to 15 s per reminder: all medicines, one specific medicine, morning
  check-in or evening check-in. Mummy hears her son's or daughter's voice instead of a
  synthetic one, and the built-in voice is the fallback.
- **Server-side checks on the real bytes:** the audio format is identified from the file
  itself (webm/ogg/m4a/mp3/wav), max 1 MiB, max 15 s, video rejected. A device can only
  fetch its own elder's clips.
- **Offline:** the phone caches each clip by version and plays it with no network. It
  refreshes when a clip is replaced or deleted.
- *Tests: 37 backend (limits, auth, cross-elder access, schedule fields, live events,
  backups, delete), Playwright e2e (record, save, re-record, delete, offline cached
  playback, replace/delete updates, friendly errors). Verified live against the real
  backend: demo sign-in → upload → clip appears in the elder's schedule.*

### 3. Reliability you can check
- **30-simulated-day soak test:** zero duplicate ladder steps, zero lost doses or check-ins,
  DB stays consistent (`6df7e50`).
- Database migrations (Alembic), rotating logs, a **daily backup that includes the voice
  recordings** (14 days kept), and a JSON export. *(Tests.)*
- **Live-update fix:** family phones were missing most live updates; fixed and
  regression-tested (`1d09527`).
- **Polling fallback** when the live stream is blocked (some tunnels swallow it).
  *(Playwright.)*

### 4. Family dashboard
- **Daily family summary at 8 PM** in English and Hindi, generated deterministically
  (no LLM). *(Tests.)*
- **Fall alerts read correctly:** "Possible fall / गिरने की आशंका", with their own English
  and Hindi text ("Mummy may have fallen and did not respond") instead of "distress button
  pressed". *(8 backend tests, Vitest, Playwright with axe.)*

### 5. Home mode, security and accessibility
- `APP_MODE=home` for a real household: real time only, no seed data, and a first-run setup
  wizard that is safe to retry. *(Tests.)*
- **Security pass:** pairing brute-force limit, caregiver auth on every mutation in home
  mode, path-traversal-proof uploads with size limits, and input validation that can't
  silently stall the reminder engine (`60182d8`; `docs/SECURITY_REVIEW.md`). *(Tests.)*
- **Accessibility:** larger text and touch targets, bilingual error recovery, and axe
  checks (contrast included) on every route. The beige + cherry theme was rechecked
  against WCAG AA. *(Playwright + axe.)*

### 6. Experimental: fall detection (off by default)
- The phone's accelerometer looks for free-fall → impact → 10 s of stillness. It then asks
  "Mummy, aap theek hain?" and alerts family if there's no answer within 30 s.
- **What is verified:** the alert path end to end, using a debug-only test trigger.
  "Main theek hoon" cancels it; no answer creates a critical alert; the setting is off by
  default; the foreground service starts and stops cleanly. *(`TEST_RESULTS.md` Part 3.)*
- **What is not verified:** the sensor thresholds themselves. There's no safe way to fake a
  real fall without root. One repeat run was inconclusive because the phone's owner was
  using it. **Present it as experimental. Never claim it reliably detects falls.**

### Optional, key-gated (only the "no key" path is tested)
- Sarvam **Saaras** server-side speech recognition and **FCM** push. Without keys, both
  switch off cleanly and the app falls back to on-device recognition and live updates.
  The with-key paths have **not** been tested end to end. Don't demo them.

---

## Likely judge questions: short answers

**"Is this a doctor? Does it diagnose dementia?"**
No. It never diagnoses, scores or stages anything. It reminds, checks in, and alerts the
family. The "change from usual" card compares Mummy only to her own baseline and suggests a
conversation with a doctor.

**"What happens if Mummy's phone is offline when a reminder is due?"**
The alarm is local, so it still fires. Her answer is queued on the phone and sent exactly
once when the network returns; we tested this by stopping the server mid-reminder.
Meanwhile the server keeps running the escalation ladder, so the family is still alerted.

**"Couldn't it remind twice, or lose a dose?"**
Every reminder, answer and escalation step has a stable ID or idempotency key. A
30-simulated-day soak test shows zero duplicates and zero lost doses.

**"Why would an elder trust a robot voice?"**
They don't have to: the family can now record the reminders in their own voices. The
built-in Hindi voice is only the fallback.

**"Does it record Mummy?"**
Her speech is turned into text for the yes/no answer. The server never stores her audio,
though answer transcripts (text) are kept for the family and doctor summary. The only
stored audio is what the **family** records: voice messages and reminder voices. Consent is
captured in setup, and the "What your family can see" page shows the rest.

**"How do you detect a fall?"**
Experimental and off by default. The accelerometer looks for free-fall, impact and
stillness, then the phone asks if she's okay, and family is alerted only if she doesn't
answer. We've verified the alert path on a real phone, not the detection thresholds, so we
don't claim reliability yet.

**"Hindi only?"**
Hindi–English code-mixed today, which matches how many families actually talk. Kannada,
Tamil and more language packs are on the roadmap (P2 in `ANDROID_MVP_PLAN.md`).

**"What does it cost to run?"**
It runs with no paid keys at all: on-device speech, local alarms, and a small FastAPI +
SQLite server. Sarvam (better Hindi recognition), Twilio (SMS) and FCM (push) are optional
upgrades.

**"Is it open source?"**
Yes, Apache-2.0, with a README, CONTRIBUTING guide and `.env.example`. No keys are in the
repo.

**"How is this different from Saathi AI / ElliQ / Elsy?"**
None of them combine Hindi-first voice, an escalation ladder that never silently loses a
reminder, and an action-oriented family dashboard, free and on a phone the family already
owns (`ANDROID_MVP_PLAN.md` §1).

**"What isn't done?"**
A two-phone on-device test run, the locked-screen reminder variant, real-sensor fall
validation, and the with-key Sarvam/FCM paths. Multi-household hosting would need a schema
change (today it's one server per family).
