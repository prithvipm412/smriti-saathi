# Pitch notes

**Legend.** 📱 = verified on a real Android phone (one device, single run unless
stated). Source: `frontend/android/TEST_RESULTS.md`, or where marked *(commit)*, Mac B's
on-device notes in that commit message. `TEST_RESULTS.md` hasn't been updated since
`edc11cc`, so the newer results live only in commits `ca4dd87` and `68b6edf`.
🧪 = automated tests only, **not yet tried on a real phone**. ⚗️ = experimental.
Current suite on `finale`: 158 backend tests, 52 Vitest, 47 Playwright (with axe
accessibility checks), all passing.

## 30-second pitch

> Millions of Indian parents live alone while their children work in another city. The
> phone alarm for Mummy's BP tablet rings, stops, and nobody knows whether she took it.
>
> **Smriti Saathi** is a Hindi-first voice companion on a phone the family already owns.
> At medicine time it speaks to her, ideally in her own son's or daughter's recorded voice:
> *"Mummy, dawai ka time ho gaya."* She just says *"le li"*. If she doesn't answer, it asks
> again. If there's still nothing, the family gets an alert with one-tap actions. It works
> with the app closed, through reboots and with the network down. It never diagnoses; it
> gives the family and the doctor a calm, honest picture of the week.
>
> Since Round 2 it has become a real Android app, tested on a real phone.

## What's new since Round 2

Round 2 was judged on `main` (`b3227b3`, 1 Dec 2026). Everything below landed afterwards
on `finale`, starting at `19ba5c6` ("Android MVP plan", 12 Dec). `main` was later
force-pushed, which changed the hashes of the 29–30 Nov fixes but not their content (see
`docs/MAIN_FORCE_PUSH.md`). Those fixes were already in Round 2, so they are not listed.

### Android app (one APK; elder role or family role)
- 📱 **Fresh install → choose role → pair → permissions** lands on the elder home screen
  with no crash. Pairing uses a 6-digit code (10-minute expiry, single use, rate-limited).
- 📱 **Reminders fire with the app closed.** An exact alarm opens a full-screen reminder
  that speaks and listens. A real spoken "ले ली" was recognised on the phone and recorded
  as `confirmed` by the backend.
- 📱 **Offline-safe answers.** With the server stopped, the answer was queued on the phone
  and sent exactly once when the server came back.
- 📱 **Reboot.** Alarms are re-armed after a full reboot. Testing found a boot crash; it
  was fixed and re-verified on a second reboot.
- 📱 **Doze (partial).** The alarm is classified as Doze-exempt and fired on time, but the
  phone wouldn't enter deep idle over USB, so true deep-idle is unproven.
- 🧪 **"Baad mein" is a real snooze.** It sends a non-escalating `snoozed` state and
  re-reminds after 10 minutes, instead of raising a false "declined" alert. The code path
  is shared with the voice answer that was verified on the phone, but the button tap
  itself wasn't tested on-device.
- 📱 **Locked screen, app killed** *(commit `ca4dd87`)*: the reminder fired on time with
  the screen locked and the app process killed.
- 📱 **Native three-question check-in** *(commit `68b6edf`)*: asks "khana khaya?",
  then mood, then "madad chahiye?", with the screen locked. All three answers were
  recorded. A distress phrase on any question opened an alert, a plain "madad" was
  recorded as "needs help: yes" rather than an emergency, no reply closed it quietly, and
  reopening the app didn't ask again.
- 🧪 **Not yet on a phone:** a second phone running at the same time (only one device was
  available), and manual "Le li"/"Baad mein" taps.

### Family-recorded reminder voices
- Family records up to 15 seconds per reminder: all medicines, one medicine, or morning or
  evening check-in. Mummy hears her child's voice, with the built-in Hindi voice as the
  fallback.
- The server checks the actual audio bytes: format (webm/ogg/m4a/mp3/wav), 1 MiB / 15 s
  limits, no video. A phone can only fetch clips for its own elder.
- The phone caches each clip by version and plays it offline.
- 🧪 37 backend tests plus Playwright end-to-end tests (record, save, replace, delete,
  offline playback), verified against the real backend.
- 📱 **Heard on a real phone** *(commit `ca4dd87`)*: with the app killed and the screen
  locked, the full-screen reminder fired on time and played the family's cached recording.
  If the recording is missing or broken, it falls back to the built-in Hindi clip, then
  text-to-speech. The fallback chain is code-reviewed but not exercised on the phone.
- 🧪 Not yet on a phone: replacing or deleting a recording and seeing the phone pick up
  the change. The phone refreshes its copies every 30 minutes.

### Reliability
- 🧪 **30-simulated-day soak test:** zero duplicate reminder or escalation steps, zero lost
  doses or check-ins, and the database stays consistent.
- 🧪 Database migrations, rotating logs, a daily backup (including recorded voices, 14
  days kept) and a JSON export.
- 🧪 Fixed: family phones were missing most live updates. A polling fallback covers
  networks that block live streams.

### Family dashboard
- 🧪 **8 PM daily family summary** in English and Hindi, built from rules (no AI model).
- 🧪 **Fall alerts read correctly:** "Possible fall / गिरने की आशंका" with their own
  wording, instead of "distress button pressed".
- 🧪 **Beige + olive design** with light screens everywhere, a slight italic, and red for
  critical / amber for warning / green ✓ for confirmed. It passes WCAG AA contrast checks.
  Checked in the web build; the native Android reminder screens still use the earlier
  colours.

### Home mode and security
- 🧪 `APP_MODE=home` for a real household (real time, no demo data, a first-run setup
  wizard).
- 🧪 Security pass: pairing brute-force limit, family login required for every change,
  safe uploads, input validation (`docs/SECURITY_REVIEW.md`).

### ⚗️ Fall detection (experimental, off by default)
- The phone's accelerometer looks for free-fall → impact → 10 seconds of stillness. The
  phone then asks *"Mummy, aap theek hain?"* and alerts family after 30 seconds with no
  answer.
- 📱 **Verified on a phone:** the alert path, using a debug-only test button. "Main theek
  hoon" cancels it, no answer creates a critical alert, it is off by default, and the
  background service starts and stops cleanly.
- **Not verified:** the detection itself. There's no safe way to simulate a real fall
  without root, and one repeat run was inconclusive. **Never claim it reliably detects
  falls.**

### Optional, needs keys (only the no-key fallback is tested)
- Sarvam server-side speech recognition, FCM push and Twilio SMS. Without keys, each one
  switches off cleanly. **Don't demo these.**

---

## Judge questions: short, honest answers

**Privacy: "Are you recording Mummy?"**
Her speech is turned into text so the app knows "yes", "no" or "later". The server never
stores her audio. Text answers are kept so the family and doctor summary can show them.
The only audio stored is what the **family** records (messages and reminder voices). Data
lives on the family's own server, not in a shared cloud. Consent is captured at setup, and
a "What your family can see" page explains the rest. Speech recognition runs on the phone
by default; Sarvam is used only if the family adds a key.

**Offline: "What if the internet is down?"**
📱 The reminder alarm lives on her phone, so it still fires and listens. Her answer is
queued and sent once, exactly once, when the network returns; we tested this by stopping
the server mid-reminder. 📱 Family reminder voices are cached on the phone ahead of
time, and the reminder played the cached recording with the app killed *(commit
`ca4dd87`)*. Playback never waits for a download. Escalation runs on the
server, so if her phone is offline the family is still alerted when she doesn't confirm.

**Reliability: "Could it double-remind, or lose a dose?"**
Every reminder, answer and escalation step has a stable ID, so repeats are ignored. The
30-simulated-day soak test shows zero duplicates and zero lost doses. 📱 On the phone,
alarms survive reboots, and a boot crash found in testing was fixed. Honest gaps: deep
Doze was only partly verified, the two-phone run is still to do, and each on-phone check
was a single run on one device.

**Cost: "What does it cost to run?"**
No paid service is required. Speech recognition runs on the phone, alarms are local, and
the server is a small FastAPI + SQLite app that runs on a laptop or a basic always-on
machine. Sarvam (better Hindi recognition), Twilio (SMS) and FCM (push) are optional,
pay-as-you-go upgrades. It's open source (Apache-2.0).

**Scale: "Can this serve thousands of families?"**
Not as-is, and we say so. Today it's **one server per family, one elder per server**: the
backend assumes a single elder. That's deliberate for privacy and simplicity. Hosting many
households would need per-household accounts and data separation, plus Postgres instead
of SQLite. The reminder engine keeps all its state in the database rather than in memory,
which is the right starting point for that.

**"Why not just a normal phone alarm?"**
An alarm rings and stops, and nobody knows whether she took the tablet. Smriti Saathi:
- **asks in Hindi**, ideally in her child's voice, and **understands her answer**;
- **reminds again** at 5 minutes;
- **alerts the family** at 15 minutes with "Call Mummy / Mark seen / Mark handled";
- sends an SMS at 25 minutes (only if Twilio is set up);
- alerts the **backup contact** at 30 minutes;
- records the dose as missed at 60 minutes.

The family can see what actually happened, and the doctor gets a week's summary rather
than guesses.

**"Is this a medical device? Does it diagnose dementia?"**
No. It never diagnoses, scores or stages anything. The "change from usual" card compares
Mummy only with her own recent baseline and suggests a conversation with a doctor.

**"How good is fall detection?"**
⚗️ Experimental and off by default. We've verified the alert path on a real phone, not the
detection itself, so we don't claim it catches falls reliably yet.

**"What isn't done yet?"**
On a real phone: the two-phone run, manual button taps, picking up a replaced or deleted
reminder voice, and the new colours on the native screens. Real fall detection hasn't been validated, the keyed
Sarvam/FCM/SMS paths are untested, and multi-household hosting doesn't exist yet.
