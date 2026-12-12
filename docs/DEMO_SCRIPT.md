# Finale demo script — 3 minutes, two Android phones

Cast: **Phone E** (elder device, held by the presenter playing "Mummy") and
**Phone F** (family device, held by a second presenter or propped up facing the
judges). Both phones already have the debug APK installed (see
`ANDROID_MVP_PLAN.md` §6 — do this the night before, not on stage).

## Before judges arrive (not part of the 3 minutes)

1. **Network: USB + `adb reverse`, not Wi-Fi and not a public tunnel.** Each
   phone talks to the Mac over its USB cable, so it reaches the server at
   `https://localhost:3000` whatever the venue network does. Avoid
   `scripts/tunnel.sh`: in testing, the anonymous Cloudflare quick tunnel served
   ordinary requests but relayed **zero bytes** of the `GET /api/stream` SSE
   connection. Live reminders, alert pushes and the daily summary all ride on
   that stream.
2. **Debug APK on both phones.** Only the debug build trusts the throwaway
   `localhost` certificate (`frontend/android/app/src/debug/res/raw/local_dev_cert.pem`),
   so a release build cannot connect this way.
3. **Start the server over HTTPS on the Mac** (from `backend/`; one-time cert
   generation is in `frontend/android/README_ANDROID.md`, and `key.pem` never
   goes in the repo):
   ```
   APP_MODE=demo DATA_DIR=./data uvicorn app.main:app --host 0.0.0.0 --port 3000 \
     --ssl-certfile /path/to/cert.pem --ssl-keyfile /path/to/key.pem
   curl -sk https://localhost:3000/api/health     # {"status":"ok",...}
   ```
   (`docker compose up --build` serves plain HTTP only, so it is not the setup
   for the phones.)
4. **Reseed now, before any phone is paired:** `curl -sk -X POST
   https://localhost:3000/api/demo/reseed`, then set the demo clock to 1× (real
   time). The script below runs in real time, not 60×, so the judges see genuine
   timing for the one escalation step we show.
5. **Connect both phones by USB and reverse the port on each:**
   ```
   adb devices                                   # note both serials
   adb -s <phone-E-serial> reverse tcp:3000 tcp:3000
   adb -s <phone-F-serial> reverse tcp:3000 tcp:3000
   adb -s <serial> reverse --list                # confirm; re-run after any reconnect or reboot
   ```
   In each phone's first-run setup, enter **`https://localhost:3000`** as the
   server URL.
6. **Pair both phones fresh:** Phone F logs in as the caregiver (demo account
   `demo@smritisaathi.app` / `demo12345`) and pairs itself as `family`. Phone E
   pairs as `elder` with the 6-digit code shown on Phone F. Confirm both show
   "online."
7. **⚠ Never reseed after pairing.** `POST /api/demo/reseed` wipes *every*
   table: paired devices, caregiver logins and recorded reminder voices
   included. Both phones would drop back to the pairing screen mid-demo. That
   also means **don't tap "Reseed demo"** (Settings → Demo mode) **or "Reset and
   reseed demo data"** (`/demo`) once the phones are paired. Speed changes and
   the demo trigger buttons are safe.
8. Turn on Do Not Disturb on both phones except for the Smriti Saathi
   notification channel. Chargers plugged in (USB stays connected, which keeps
   `adb reverse` alive). Screen brightness up.

## The 3 minutes

**0:00–0:30 — Set the scene (presenter talks over Phone E's home screen)**
"Smriti Saathi is a Hindi-first voice companion for an elder living with memory
decline, paired with this family dashboard. The promise: a missed dose is
never silently lost, and a reminder never fires twice — and now it's on
Android, no desk required."

**0:30–1:15 — A normal reminder, confirmed on the phone (app open)**
- On Phone F (caregiver dashboard), tap the floating "Demo" button → "Medicine
  reminder". (Or, if demo controls are hidden because the server reports
  `app_mode: "home"`, skip this and wait for the next scheduled dose — set one
  for a minute from "now" during setup instead.)
- Phone E speaks the reminder in Hindi and shows the big button. Say **"haan"**
  (or tap the button).
- Point at Phone F: the dose flips to "Confirmed" within ~1–2 seconds over the
  live connection — no refresh.

**1:15–2:00 — Reminder answered from the notification, app closed**
- Lock Phone E's screen (or press home to background the app).
- Trigger another reminder from Phone F's demo controls.
- Phone E's lock screen shows the notification with the Hindi voice line
  playing as the sound. Tap **"Le li"** directly on the notification — do not
  open the app.
- Point at Phone F again: still confirmed within a couple of seconds, with no
  app ever in the foreground on Phone E. This is the headless
  notification-action path (`POST /api/answers`, idempotency-keyed).
- Optional: "Baad mein" on the notification is safe to show. It sends the
  non-escalating `snoozed` state (no alert to Phone F), and the phone reminds
  again about 10 minutes later.

**2:00–2:40 — Distress, and the escalation ladder's first step**
- On Phone E, during a check-in or at the big button, say **"madad karo"** (or
  tap the distress/SOS control if the UI has one).
- Phone F should show a **critical** alert within ~3 seconds, with "Call
  Mummy" as a one-tap action (opens the dialer via a `tel:` link — don't
  actually place the call on stage).
- Narrate: "If nobody answers at all, this same ladder escalates automatically
  — a second reminder, an alert to family, an SMS fallback, then a backup
  contact — every step logged exactly once, never duplicated, even if the
  server restarts."

**2:40–3:00 — Close on the family side**
- Switch to Phone F's "This week" tab for one second to show the 14-day
  adherence history and the "change from usual" card (seeded data).
- Line: "It's Hindi-first, it's open source, it runs on a phone you already
  own, and — we checked — it never diagnoses." Stop talking at 3:00.

## If something breaks on stage

- **A phone shows offline / its clock looks frozen:** the USB link or the
  port reverse dropped. Reseat the cable, run `adb -s <serial> reverse tcp:3000
  tcp:3000` again and check `adb -s <serial> reverse --list`. The app reconnects
  by itself. Do **not** reseed to "fix" it (see step 7).
- **"Le li" on the notification does nothing:** check Phone E has exact-alarm
  and notification permissions granted (first-run setup) and isn't in battery
  saver mode; this is item C/P1 in `ANDROID_MVP_PLAN.md` (Xiaomi/Realme/Vivo/
  Oppo "Autostart"). Recovery: open the app directly and answer there instead
  — same backend call, same idempotency key behavior, just not headless.
- **Pairing code expired:** codes last 10 minutes. Run `POST /api/pair/start`
  again from Phone F and re-enter the code on Phone E. Takes under 20 seconds.
- **Whole thing is unresponsive:** switch to the pre-recorded backup demo
  video (`ANDROID_MVP_PLAN.md` §4.I) and narrate over it instead of debugging
  live.

## After

Between judges, **don't reseed**: mark the demo's alerts as handled on Phone F
and carry on, since the paired phones keep working. Reseed only if you have a
spare minute to re-pair both phones afterwards (steps 4–6, in that order:
reseed first, then pair).
