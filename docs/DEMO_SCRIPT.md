# Finale demo script — 3 minutes, two Android phones

Cast: **Phone E** (elder device, held by the presenter playing "Mummy") and
**Phone F** (family device, held by a second presenter or propped up facing the
judges). Both phones already have the debug APK installed (see
`ANDROID_MVP_PLAN.md` §6 — do this the night before, not on stage).

## Before judges arrive (not part of the 3 minutes)

1. **Network: use the venue Wi-Fi hotspot, not a public tunnel.** Turn on a
   phone hotspot on a third phone (or a laptop's hotspot) and join both Phone E
   and Phone F to it, plus the Mac running the server. Reason: in testing,
   `scripts/tunnel.sh`'s Cloudflare quick tunnel correctly served `GET
   /api/health`, CORS, and `POST /api/auth/login` — but **did not relay the
   `GET /api/stream` SSE connection at all** (zero bytes through `curl`, for
   both the `quic` and `http2` cloudflared protocols, even after 40s). We then
   added `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`, a
   2 KB leading comment-padding chunk, and a 10s heartbeat to the stream
   response and retested — **still zero bytes through the same anonymous
   quick tunnel.** This looks like edge-side buffering on Cloudflare's shared
   `trycloudflare.com` domain that a self-hosted server can't influence with
   response headers alone (a named tunnel on your own domain, where you can
   set cache rules, may behave differently — untested here). Live reminders,
   alert pushes and the daily summary all depend on that stream, so the
   hotspot is the real plan, not a fallback. The app itself also no longer
   depends solely on SSE: once the frontend ships its polling fallback (see
   `docs/CONTRACT_REVIEW.md`), the dashboard keeps updating — just at a
   3-second poll cadence instead of instantly — even if you do end up behind
   a tunnel that swallows the stream.
2. On the Mac: `docker compose up --build`, confirm `curl
   http://localhost:3000/api/health` returns `{"status":"ok",...}`.
3. On the Mac (or a laptop on the same hotspot): note its LAN IP
   (`ipconfig getifaddr en0` on macOS). In each phone's first-run setup, enter
   `https://<that-ip>:3000`... — **note:** the app refuses plain `http://` on
   native builds (cleartext is blocked), so the Mac must be reachable over
   HTTPS even on the LAN. Easiest working setup for the day: run
   `scripts/tunnel.sh` anyway for the *non-streaming* calls it's proven to
   handle (health, login, pairing, schedule, answers, summary) and accept that
   SSE will arrive late/batched, not instantly — or test a *named* Cloudflare
   tunnel (requires a free account) ahead of time, which doesn't share the
   anonymous quick-tunnel's buffering behavior as reliably reproduced here.
4. `POST /api/demo/reseed` once, then set the demo clock to 1× (real time) —
   the finale script below runs in real time, not 60×, so the judges see
   genuine timing for the one escalation step we show.
5. Pair both phones fresh: Phone F registers the caregiver account (or logs
   into the existing one) and pairs itself as `family`; Phone E pairs as
   `elder` with the 6-digit code shown on Phone F. Confirm both show "online."
6. Turn on Do Not Disturb on both phones except for the Smriti Saathi
   notification channel. Chargers plugged in. Screen brightness up.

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
- **Do not demo "Baad mein" (snooze) today.** The backend now defines a
  dedicated non-escalating `snoozed` answer state for it, but the currently
  built APK still sends the old `declined` state for that button — tapping it
  live would incorrectly fire a "declined" alert to Phone F a few seconds
  later (quiet-hours and the 1×/60× speed aside, that alert path is fast).
  Wait for the frontend fix (see `docs/CONTRACT_REVIEW.md` #1) before adding
  it back to the script.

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

- **Phone E's SSE/clock looks frozen:** that's the tunnel-buffering issue
  above if you ended up on a tunnel instead of the hotspot. Fall back to
  polling: tap anything that triggers a `GET` (e.g. reopen the tab on Phone
  F) — ordinary request/response calls were never affected, only the push
  channel.
- **"Le li" on the notification does nothing:** check Phone E has exact-alarm
  and notification permissions granted (first-run setup) and isn't in battery
  saver mode; this is item C/P1 in `ANDROID_MVP_PLAN.md` (Xiaomi/Realme/Vivo/
  Oppo "Autostart"). Recovery: open the app directly and answer there instead
  — same backend call, same idempotency key behavior, just not headless.
- **Pairing code expired:** codes last 10 minutes; `POST /api/pair/start`
  again from Phone F and re-enter on Phone E — takes under 20 seconds.
- **Whole thing is unresponsive:** switch to the pre-recorded backup demo
  video (`ANDROID_MVP_PLAN.md` §4.I) and narrate over it instead of debugging
  live.

## After

`POST /api/demo/reseed` once judging ends if you plan to demo again
immediately after for a different judge, so the escalation/alert state starts
clean.
