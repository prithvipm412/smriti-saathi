# Smriti Saathi — Android MVP Plan

Goal: turn the hackathon web app into an **open-source Android app** that a real household can use every day, with no crashes, no missed or duplicate reminders, and no lag. Keys stay optional; everything runs without them.

---

## 1. What already exists out there (research, Dec 2026)

| Product | What it is | What they do well | Where they fall short for our users |
|---|---|---|---|
| **ElliQ** (Intuition Robotics, US) | Dedicated tabletop device with a screen | Starts conversations itself, medication reminders, games, caregiver alerts on behaviour changes | Expensive hardware, English-first, not sold in India |
| **Elsy** (iOS app) | AI voice companion for ageing parents | Patient with repeated questions, dose log (taken / skipped / missed), daily and weekly family summaries, 10+ languages | iPhone only, subscription, summaries rather than urgent alerts, no Hindi-first design |
| **Joy Calls** (US) | AI phone calls to seniors | Works on any phone or landline, remembers personal details, short family report after each call | Paid ($29.99/month for full use), no Indian languages, no escalation ladder |
| **SeniorCare – AI Voice Reminder** (iOS) | Reminders created from speech | Big buttons, high contrast, simple | No caregiver dashboard, no Indian languages |
| **Saathi AI** (India, launched Apr 2026) | Hindi/English voice companion for elders 60+ | Same audience and languages as us | Companion-chat focus; no public detail on reminders, escalation or caregiver tools |
| **Anvayaa** (India) | Human care managers + SOS wearable + app | Real emergency handling, Indian cities | Service business, costly, not a self-serve app |

**Open source:** there is **no mature open-source voice companion for elders with memory decline**. What exists are hackathon prototypes (CareVoice, ECC, ClaraCare on Devpost) and plain medication reminders (Dose for Android in Kotlin, RxDroid (archived), HealSense in Flutter). None combine Hindi voice, an escalation ladder and a caregiver dashboard.

**Our gap to own:** Hindi–English voice + a reminder that is *never silently lost* + an action-oriented family dashboard + free, open source, runs on a cheap Android phone.

**Ideas worth borrowing (cheap to build):**
- A **daily family summary** (Elsy, Joy Calls): one short note each evening.
- **Remember personal details** (Joy Calls, Elsy): names, festivals, favourite songs, used in greetings.
- **The app speaks first** (ElliQ): already have scheduled check-ins; keep them.

---

## 2. Architecture decision

**Wrap the existing React app with Capacitor, and use native Android plugins for everything that must be reliable.** No rewrite: React Native or Kotlin would cost days we don't have.

| Need | Web version today | Android version |
|---|---|---|
| Listening | Chrome Web Speech API | Native Android speech recogniser via `@capgo/capacitor-speech-recognition` (hi-IN, up to 5 alternatives, optional on-device) |
| Speaking | Sarvam clips + browser voice | Sarvam clips bundled in the APK, played with `@capacitor-community/native-audio`; dynamic lines via `@capacitor-community/text-to-speech` (Google Hindi voice) |
| Reminders when the app is closed | Not possible | `@capacitor/local-notifications` with **exact alarms**, a high-priority channel whose **sound is the Sarvam voice clip**, and action buttons "Le li" / "Baad mein" |
| Screen on during conversations | — | `@capacitor-community/keep-awake` |
| Caregiver alerts when their app is closed | — | Phase P1: Firebase Cloud Messaging (`@capacitor/push-notifications`), key optional. Until then: SSE while open + SMS fallback |
| Server | Docker on the laptop | Same FastAPI backend. Demo: laptop + free HTTPS tunnel (`cloudflared`). Production: any small HTTPS host |
| Better Hindi accuracy (optional) | — | Server endpoint that sends recorded audio to Sarvam **Saaras v4** (code-mixed Hindi–English), only if `SARVAM_API_KEY` is set |

**One APK, two roles:** on first launch, pick **"Elder device"** or **"Family member"**. The two are linked with a 6-digit pairing code.

---

## 3. Who works where

| Machine | Tool | Owns (only touches these) | Branch |
|---|---|---|---|
| **Mac A** (current Mac) | Claude Code | `backend/`, `Dockerfile`, `docker-compose.yml`, `docs/`, `README.md`, `scripts/`, `LICENSE` | `mob-backend` |
| **Mac A** | Codex | `frontend/` **except** `frontend/android/` | `mob-frontend` |
| **Mac B** (Android Mac) | Android Studio + Claude Code | `frontend/android/` only | `mob-android` |

- All three merge into **`finale`**. Mac A merges `mob-backend` and `mob-frontend` into `finale` every ~90 minutes; Mac B then pulls `finale` and merges it into `mob-android`.
- `main` stays as the judged Round 2 submission until the organisers say otherwise.
- The shared contract is `docs/MOBILE_CONTRACT.md` (written first by Claude Code on Mac A, see its prompt).

---

## 4. The full checklist

**P0** = must work before the finale. **P1** = do at the finale (5-hour build). **P2** = after the hackathon, for real households.

### A. Reliability (the headline promise)
- [ ] P0 Reminders fire at the exact time with the app **closed**, the phone **locked**, and after a **reboot** (exact alarms + rescheduling on boot).
- [ ] P0 No duplicate reminders, alerts or SMS: server ladder stays exactly-once; the phone and server agree on each dose by its ID.
- [ ] P0 Answer on the phone while offline → saved locally → synced later, with no double counting (idempotency keys).
- [ ] P0 Server keeps escalating to family if the elder's phone is offline.
- [ ] P0 Real time only in home mode (no demo clock), all times in Asia/Kolkata, correct across midnight.
- [ ] P1 Phone and server re-sync the schedule whenever medicines or times change.
- [ ] P2 30-day soak test: zero lost or duplicate doses.

### B. Voice
- [ ] P0 Native recogniser in hi-IN; check all alternatives; accept clear yes/no even with confidence 0 (already fixed on the server).
- [ ] P0 One conversation at a time on the phone (shared controller); mic never listens while the app speaks.
- [ ] P0 Sarvam clips bundled and preloaded; no gap between lines.
- [ ] P0 Fallback Haan / Nahi buttons always appear after one reprompt.
- [ ] P0 Distress phrases always win, even mid-conversation.
- [ ] P1 Optional Saaras v4 server-side recognition for better Hindi (key optional).
- [ ] P1 Mute the recogniser's start beep where the device allows.
- [ ] P2 Kannada, Tamil and more language packs.

### C. Android app
- [ ] P0 First-run flow: role choice → pairing code → permissions (microphone, notifications, exact alarms) with simple Hindi explanations.
- [ ] P0 App icon, splash screen, app name "Smriti Saathi", package `org.smritisaathi.app`.
- [ ] P0 Elder screen: big button, large text, works one-handed, portrait only.
- [ ] P0 Notification tap opens straight into that reminder's conversation.
- [ ] P0 "Call Rohan" opens the phone dialer.
- [ ] P0 Cleartext HTTP blocked → backend reached over HTTPS (tunnel or host).
- [ ] P1 Battery-optimisation guide screen, including Xiaomi / Realme / Vivo / Oppo "Autostart" steps (common in India; they kill background alarms).
- [ ] P1 Screen pinning instructions for a dedicated elder phone.
- [ ] P1 Release build signed with a keystore (keystore never committed).
- [ ] P2 Play Store / F-Droid listing.

### D. Caregiver side
- [ ] P0 Dashboard works inside the app on a phone screen.
- [ ] P0 Alerts show reason, timeline and next action; "Mark handled" works.
- [ ] P1 Daily family summary at 8 PM: doses, meals, mood, anything unusual.
- [ ] P1 Push notifications via FCM when `google-services.json` is present; otherwise SMS fallback (Twilio, optional).
- [ ] P1 Personal details the elder enjoys (names, songs, festivals) used in greetings.
- [ ] P2 Multiple family members per elder.

### E. Backend and hosting
- [ ] P0 `APP_MODE=home|demo`; home has no demo panel, no fake clock, no seed data.
- [ ] P0 Pairing API (6-digit code, expires in 10 minutes) and device tokens.
- [ ] P0 Caregiver login (hashed password, session, rate limit).
- [ ] P0 CORS allows the app's origin (`https://localhost` and `capacitor://localhost`).
- [ ] P0 Daily SQLite backup, 14 days kept; JSON export.
- [ ] P1 Structured logs; `/api/health` also reports the scheduler's last tick.
- [ ] P2 Postgres option; deploy guide for one low-cost HTTPS host.

### F. Performance (no lag)
- [ ] P0 Release build of the web bundle (minified), routes lazy-loaded.
- [ ] P0 Cold start under 2.5 s on a mid-range phone; first screen never blank (splash until ready).
- [ ] P0 Animations only on `transform`/`opacity`; reduced motion respected; 60 fps on the elder screen.
- [ ] P1 Test on a low-end phone (2–3 GB RAM) if available.

### G. Privacy, safety and open source
- [ ] P0 `LICENSE` (Apache-2.0 or MIT), `README` with setup for both web and Android, `.env.example`, no keys anywhere in git history from now on.
- [ ] P0 Raw audio never stored; consent screen; "What your family can see" page.
- [ ] P0 Never diagnoses; disclaimer in app and README.
- [ ] P1 `CONTRIBUTING.md`, issue templates, architecture diagram.
- [ ] P1 Privacy policy page (needed for any store listing).

### H. Testing
- [ ] P0 Backend: all pytest pass. Frontend: build has zero errors.
- [ ] P0 Playwright end-to-end on the web build with fake speech: confirm, escalation, distress, pause, overlap, reload.
- [ ] P0 Android manual test matrix (section 6) passes on a real phone.
- [ ] P1 Doze test: `adb shell dumpsys deviceidle force-idle`, then the reminder still fires.
- [ ] P2 Automated Android instrumented tests.

### I. Demo day
- [ ] P0 Two Android phones (elder + family) and the Mac running the server; phone hotspot as the network (venue Wi-Fi often blocks devices from seeing each other).
- [ ] P0 Debug APK installed on both phones the night before; also keep the APK file on Mac B.
- [ ] P0 Backup demo video of the Android app, recorded tonight.
- [ ] P0 Demo mode toggle in settings (60× clock + reseed) for the live demo only.
- [ ] P0 Chargers, USB cables, phones on Do Not Disturb except the app.

---

## 5. Timeline

| When | Mac A (Claude Code + Codex) | Mac B (Android) |
|---|---|---|
| **Tonight, first hour** | Claude Code writes `docs/MOBILE_CONTRACT.md`, then backend P0. Codex adds Capacitor + platform layer. | Install Android Studio, SDK, a real phone with USB debugging (setup in its prompt). |
| **Tonight, hours 2–4** | Backend: home mode, pairing, auth, CORS, backups. Codex: native voice, notifications, first-run flow. | `npx cap add android`, permissions, icons, notification channel with voice sound, first build on the phone. |
| **Tonight, last hour** | Merge to `finale`, run all tests. | Pull `finale`, build, run the test matrix, record the backup video, install APK on both phones. |
| **Finale, 5 hours** | P1 items: daily summary, FCM, Saaras STT, personal details. | Release build, battery-optimisation guide, Doze test, final APK. |

Before relying on tonight's work at the finale, **check the finale rules** on whether code written before the 5-hour build is allowed. If only work done during those hours counts, treat tonight as a prototype and the plan for the day.

---

## 6. Android manual test matrix (run on a real phone)

| # | Test | Pass when |
|---|---|---|
| 1 | Fresh install → elder role → pair → allow permissions | Lands on the elder home screen, no errors |
| 2 | Reminder with app open | Voice plays, "haan" confirms, family dashboard updates within 3 s |
| 3 | Reminder with app closed and phone locked | Notification with the voice clip at the exact minute |
| 4 | Tap "Le li" on the notification | Dose confirmed without opening the app |
| 5 | No answer | Family gets alert at +15 min (60× in demo mode) |
| 6 | Reboot phone before a reminder | Reminder still fires |
| 7 | Airplane mode, answer, back online | Answer syncs once, no duplicate |
| 8 | Say "main gir gayi" mid-check-in | Critical alert on the family phone within 3 s |
| 9 | Tap several buttons quickly | Only one voice at a time |
| 10 | Rotate, background, return | Conversation state intact, no crash |
| 11 | Doze (`adb shell dumpsys deviceidle force-idle`) | Reminder still fires |
| 12 | 30 minutes of use | No memory growth or lag in the profiler |
