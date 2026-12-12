# Smriti Saathi — Mobile Contract (Android app ↔ backend)

This file extends `API_CONTRACT.md` with everything the Android app needs that the web
app didn't: pairing, caregiver auth, device tokens, a phone-friendly schedule feed, and
notification-action answers. The web app's endpoints are unchanged. If something here
turns out to be wrong once Codex/Mac B build against it, append a note under
"Contract change requests" at the bottom instead of silently changing shape.

All of this only applies when `APP_MODE=home` (see README / Step 2). In `demo` mode
these routes still exist (so Codex/Mac B can build against one server) but there is a
single caregiver account and a single elder, same as the hackathon demo. Demo mode
seeds fixed credentials so you don't have to do a real pairing flow to try the mobile
endpoints:
- Caregiver login: `demo@smritisaathi.app` / `demo12345`
- Elder device token: `dt_demo_elder`
- Family device token: `dt_demo_family`

- All routes are under `/api`. JSON in and out unless stated.
- Timestamps are ISO 8601 strings with a timezone offset, in `HOUSEHOLD_TZ` (default
  `Asia/Kolkata`), e.g. `"2026-12-12T09:00:00+05:30"`. Stored in UTC server-side.

---

## Pairing

A household has one caregiver account and one elder device. The elder phone and any
number of family-member phones pair to that household with a short-lived code.

### `POST /api/pair/start`
Caregiver must be logged in (session cookie or bearer token, see Auth below).

Response:
```json
{ "code": "483920", "expires_at": "2026-12-12T09:10:00+05:30" }
```
- 6 digits, expires 10 minutes after creation.
- Calling it again invalidates the previous unclaimed code.

### `POST /api/pair/claim`
No auth required (this is how a fresh phone bootstraps).

Body:
```json
{ "code": "483920", "role": "elder" | "family", "device_name": "Rohan's Pixel" }
```
Response:
```json
{ "device_token": "dt_...", "role": "elder", "household": { "elder_name": "Shanti Sharma" } }
```
- `role: "elder"`: only one elder device per household; claiming again replaces the
  previous elder device's token (old token stops working).
- `role: "family"`: any number of family devices.
- Code is single-use; a second claim with the same code returns `404`.
- Expired code returns `410 {"detail": "code expired"}`.

## Auth (caregiver)

- `POST /api/auth/register` body `{ "email": string, "password": string, "name": string }`
  → `{ "ok": true }`. Only allowed while no caregiver account exists yet in `home`
  mode (first-run); returns `409` after that — use the setup wizard / ask an existing
  caregiver to add you (P2).
- `POST /api/auth/login` body `{ "email": string, "password": string }` →
  `{ "token": "bt_...", "caregiver": { "id": 1, "email": "...", "name": "..." } }`
  and sets a session cookie. Rate-limited (5 attempts / 15 min per email+IP, then
  `429`). The `token` is a bearer token the Android caregiver app stores and sends as
  `Authorization: Bearer <token>`; the web app uses the cookie instead.
- `POST /api/auth/logout` → `{ "ok": true }`. Revokes the current session/bearer
  token.
- `GET /api/me` → `{ "id": 1, "email": "...", "name": "..." }` (caregiver) using
  either the cookie or the bearer token. `401` if neither is valid.

Passwords are hashed (bcrypt). Tokens are revocable server-side (not stateless JWTs) so
logout and "sign out other devices" work.

### Paired-device header on caregiver requests

A phone that is both logged in as the caregiver *and* holds its own paired device
token (e.g. the family/caregiver app) may additionally send:
```
X-Device-Token: dt_...
```
alongside the usual `Authorization: Bearer <caregiver token>` (or cookie). This does
**not** change auth — the caregiver bearer/cookie is still what's checked — it only
lets server-side audit logs record which physical device made the request. An
absent or unrecognized `X-Device-Token` is never an error. CORS already allows this
header (`Access-Control-Allow-Headers: *`, which — unlike `Allow-Origin` — is valid
together with credentials per the Fetch spec).

## Home setup wizard

### `POST /api/setup`
Auth: caregiver (bearer or cookie). Only registered when `APP_MODE=home` (it doesn't
exist in `demo` mode, which is already seeded).

Body:
```json
{
  "elder": { "name": "Shanti Sharma", "address_term": "Mummy", "language": "hi-IN" },
  "medicines": [ { "name": "BP medicine", "times": ["09:00", "21:00"] } ],
  "contacts": [ { "name": "Rohan", "phone": "+919000000001", "relation": "family", "role": "primary" } ],
  "checkin_times": { "morning": "09:30", "evening": "19:00" },
  "quiet_hours": { "start": "22:30", "end": "06:30" },
  "consent": { "given": true, "method": "button" }
}
```
→ `{ "ok": true }`.

- **Retry-safe up until pairing.** Calling this again before any device has paired
  *replaces* the elder profile, medicines, contacts, check-in times, quiet hours and
  consent atomically (medicines/contacts are cleared and reinserted in the same
  transaction) — a retried/duplicated submit never produces duplicate medicines.
- **Locked after the first device pairs.** Once `POST /api/pair/claim` has succeeded
  at least once, `POST /api/setup` returns `409 {"detail": "household already has a
  paired device"}` — this prevents an accidental resubmit from wiping a live
  household's data. There is no endpoint yet to edit a live household's medicines
  one at a time beyond the existing `/api/medicines` CRUD (P2: a "re-run setup"
  flow that's safe post-pairing).

## Mode discovery

`GET /api/health` (no auth) now also returns:
```json
{ "app_mode": "home", "mode": "home", "setup_required": true }
```
alongside the existing `status`, `virtual_now`, `speed`, `scheduler` fields (see
`API_CONTRACT.md`). `mode` is an alias of `app_mode` for clients that look for either
name. `setup_required` is `true` only in `home` mode before `POST /api/setup` has
ever succeeded; it's always `false` in `demo` mode. Mobile demo-only UI should stay
hidden unless `app_mode` (or `mode`) is explicitly `"demo"` — don't infer it from
anything else.

## Device requests

Every app request (elder or family phone) sends:
```
Authorization: Bearer <device_token>
```
`GET /api/stream` (SSE) can't set headers from a `<audio>`/`EventSource`-style client,
so it also accepts the token as a query parameter: `GET /api/stream?role=elder&token=dt_...`.

A device token identifies a `role` (`elder` | `family`) and is independent of the
caregiver's own login. Caregiver bearer tokens and device tokens are different token
spaces — a device token cannot call `/api/auth/*` or caregiver-only routes, and a
caregiver token cannot open the elder SSE stream as `role=elder`.

Revoked/unknown device tokens get `401 {"detail": "device not paired"}`; the app should
drop back to the pairing screen.

## Schedule for the phone

### `GET /api/schedule?days=2`
Auth: device token (elder) or caregiver.

```json
{
  "schedule_version": 17,
  "virtual_now": "2026-12-12T08:00:00+05:30",
  "household_tz": "Asia/Kolkata",
  "items": [
    {
      "id": "dose:42",
      "kind": "dose",
      "ref_id": 42,
      "title": "BP ki dawai",
      "scheduled_at": "2026-12-12T09:00:00+05:30",
      "voice_url": "/api/reminder-voices/3/audio?v=9f86d081884c7d65",
      "voice_version": "9f86d081884c7d65"
    },
    {
      "id": "checkin:7",
      "kind": "checkin",
      "ref_id": 7,
      "title": "Subah ka check-in",
      "scheduled_at": "2026-12-12T09:30:00+05:30",
      "voice_url": null,
      "voice_version": null
    }
  ]
}
```
- `items` covers `[virtual_now, virtual_now + days)`, oldest first; `id` is stable
  (`"<kind>:<ref_id>"`) so the phone can key local alarms off it and cancel/reschedule
  individual alarms without wiping all of them.
- `voice_url` / `voice_version`: the family-recorded clip for this reminder (see
  "Family-recorded reminder voices" below), or both `null` when none is recorded.
  Always present on every item.
- `schedule_version` is a monotonically increasing integer that changes whenever a
  medicine, its times, the check-in times, or a reminder voice change (not when a dose/check-in merely
  fires or gets answered — the set of *future scheduled times* changed, not their
  status). The phone persists the last version it synced against.
- SSE event `schedule_changed` `{ "schedule_version": 18 }` tells a connected phone to
  call `GET /api/schedule` again; a phone that was offline just compares the version
  it gets back from its next `GET /api/schedule` call against the one it has stored.

## Notification actions

Answering "Le li" / "Baad mein" directly from the notification (app not opened) posts
the same shape the app itself would use, so the server ladder treats both identically
and idempotently:

### `POST /api/answers`
(Same body as `API_CONTRACT.md`'s `/api/answers` — repeated here because this is the
endpoint the notification action button hits.)
```json
{
  "idempotency_key": "uuid-from-client",
  "prompt": "dose",
  "ref_id": 42,
  "state": "confirmed" | "declined" | "snoozed",
  "value": "yes" | "no" | null,
  "transcript": null,
  "latency_ms": null,
  "answered_at": "2026-12-12T09:01:00+05:30"
}
```
→ `{ "ok": true, "duplicate": false }`.
- `idempotency_key` is generated once per notification action tap and stored by the
  phone until the POST succeeds, so a retried/offline-queued tap never double-counts
  (a repeated key returns `duplicate: true` and changes nothing — same rule as the web
  contract).
- Works with device-token auth, no app foreground needed.
- **"Le li" → `state: "confirmed"`. "Baad mein" → `state: "snoozed"`, not
  `"declined"`.** `snoozed` is a distinct, non-escalating action: the dose's status
  is left exactly as it was (`pending`/`reminded`) and the normal reminder ladder
  keeps ticking — it never creates a `declined_dose` alert the way `declined` does.
  The phone separately schedules its own ~10-minute local reminder for "Baad mein";
  the server doesn't need to know about that local alarm.

## Distress (SOS, button, fall)

### `POST /api/distress`
Auth: none (same as `API_CONTRACT.md`; a distress call must never fail on auth).
```json
{ "transcript": "main gir gayi" | null, "uttered_at": "2026-12-12T09:01:00+05:30", "source": "voice" | "button" | "fall" }
```
→ `{ "alert_id": number, "latency_ms": number }`. Always creates a `critical`
alert of `kind: "distress"` and notifies the primary contact immediately.

`source` decides the alert's wording:

| `source` | `transcript` | `reason` (English) | `reason_hi` |
|---|---|---|---|
| `voice` | given | `Mummy may need help: said "<transcript>".` | `Mummy ko madad ki zarurat ho sakti hai: "<transcript>" kaha.` |
| `voice` | null | `Mummy may need help (asked for help by voice).` | `Mummy ko madad ki zarurat ho sakti hai (awaaz se madad maangi).` |
| `button` | any | `Mummy may need help (distress button pressed).` | `Mummy ko madad ki zarurat ho sakti hai (button dabaya gaya).` |
| `fall` | null | `Mummy may have fallen and did not respond.` | `Mummy shayad gir gaye aur jawab nahi diya.` |
| `fall` | given | `Mummy may have fallen: said "<transcript>".` | `Mummy shayad gir gaye: "<transcript>" kaha.` |
| anything else | given / null | as `voice` / `Mummy may need help.` | as `voice` / `Mummy ko madad ki zarurat ho sakti hai.` |

("Mummy" is the elder's `address_term`.)
- `fall` is sent by the Android fall detector (`FallDetectionService` →
  `ReminderActivity`) when a detected fall gets no answer within 30 s
  (`transcript: null`), or when the elder answers with a distress phrase (the phrase is
  sent as `transcript`).
- Unknown `source` values are **not** rejected: an SOS must never be lost to a
  `422`. They get the generic wording and `distress_source: "other"`.
- Distress detected by `POST /api/interpret` (voice, mid-conversation) uses
  `source: "voice"` wording automatically. Clients must not send a second
  `/api/distress` for it.

### `distress_source` on alerts
Every alert object (`GET /api/alerts`, `GET /api/today`'s `open_alerts`, SSE
`alert` / `alert_update`) now also has:
```json
{ "distress_source": "voice" | "button" | "fall" | "other" | null }
```
It is `null` for non-distress alerts and for distress alerts created before this
field existed. `kind` stays `"distress"` and `severity` `"critical"` for all
sources, so existing dashboard logic is unchanged. **Dashboard suggestion:** label
`fall` as "Possible fall / गिरने की आशंका" with a fall icon, distinct from a voice
SOS. A fall alert usually has no transcript, so show `reason` / `reason_hi`
rather than a quoted phrase.

## Optional STT

### `POST /api/stt`
Auth: device token (elder).
Multipart body: `audio` file, ≤30 s, any common container (m4a/webm/wav).

```json
{ "alternatives": [ { "text": "हाँ ले ली", "confidence": 0.82 } ] }
```
Returns `404 {"detail": "key not set"}` when `SARVAM_API_KEY` is unset — the app
falls back to on-device recognition only. Uses Sarvam **Saaras v4** (code-mixed
Hindi–English) server-side when the key is present.

## Optional push

### `POST /api/push/register`
Auth: device token.
Body: `{ "fcm_token": "..." }` → `{ "ok": true }`.
- Stored per-device. The server sends FCM pushes (new alert, daily summary) only when
  Firebase service-account credentials are configured (see README); otherwise this is
  a no-op store and alerts rely on SSE-while-open (+ SMS fallback, already in the web
  contract).

## Discoverability for optional features

`GET /api/integrations` (from `API_CONTRACT.md`, no auth) also includes mobile-facing
aliases of the same two booleans used above:
```json
{
  "sarvam": { "configured": false, "label": "..." },
  "stt": { "configured": false, "label": "Speech-to-text: key not set" },
  "push": { "configured": false, "label": "Push: not configured — SSE/SMS fallback only" }
}
```
`stt.configured` mirrors `sarvam.configured` (both reflect `SARVAM_API_KEY`).
`push.configured` reflects `FCM_SERVICE_ACCOUNT_PATH`. Use these to decide whether to
show/allow `POST /api/stt` uploads and `POST /api/push/register` in the UI — a `404`
from `/api/stt` (key absent) should also disable further upload attempts for that
session rather than retrying.

## Daily summary

### `GET /api/summary/today`
Auth: caregiver or family device token.
```json
{
  "date": "2026-12-12",
  "generated_at": "2026-12-12T20:00:00+05:30",
  "text_en": "Today: 2 of 2 medicines on time, both check-ins done, mood good. No alerts.",
  "text_hi": "Aaj: 2 mein se 2 dawaiyan time par, dono check-in hue, mood achha. Koi alert nahi.",
  "doses_on_time": 2,
  "doses_total": 2,
  "checkins_done": 2,
  "checkins_total": 2,
  "open_alerts": 0
}
```
Generated deterministically (no LLM) at 20:00 household time by the scheduler; this
endpoint returns the most recently generated one (or a zeroed-out placeholder before
the first run of the day). SSE event `daily_summary` `{}` tells connected
family/caregiver clients to refetch it.


## Family-recorded reminder voices

A family member records one short clip per reminder type for the elder, played
instead of (or before) the built-in Sarvam line. One recording per elder per
**slot**:

| `kind` | `medicine_id` | used for |
|---|---|---|
| `medicine` | omitted | every dose that has no per-medicine recording (generic) |
| `medicine` | `42` | doses of medicine 42 only (overrides the generic one) |
| `checkin_morning` | not allowed | the morning check-in |
| `checkin_evening` | not allowed | the evening check-in |

`elder_id` is the `id` from `GET /api/elder` (there is one elder per household today).

### Limits (enforced server-side on the real bytes)
- **Formats:** webm, ogg (Opus/Vorbis), m4a (AAC in MP4), mp3, wav. The server
  identifies the format from the file's bytes, not its filename or the part's
  `Content-Type`. The declared type only has to be `audio/*`, `video/webm`,
  `video/mp4`, `video/ogg` or `application/octet-stream` (browsers often label
  audio-only MediaRecorder output `video/webm`). Files with a video track are
  rejected.
- **Size:** ≤ 1 MiB (1,048,576 bytes) → else `413`.
- **Duration:** ≤ 15 s, measured from the container (a 0.5 s grace absorbs
  MediaRecorder stop latency and encoder padding) → else `422`. Cap the recorder
  UI at 15 s. Fragmented MP4 (newer Chrome's `audio/mp4` MediaRecorder output)
  carries no readable duration and is rejected with `422`. On Android WebView,
  record `audio/webm;codecs=opus` (the default); webm without a Duration element
  (normal for MediaRecorder) is fine.
- Errors: `415 {"detail": "not a supported audio file (webm/ogg/m4a/mp3/wav)"}`,
  `415 {"detail": "file contains video; upload audio only"}`,
  `422 {"detail": "recording is 16.0 s; the limit is 15 s"}`,
  `422 {"detail": "could not read the duration of this m4a file"}`,
  `422 {"detail": "recording is empty"}`, `413 {"detail": "file too large"}`.

### `GET /api/elders/{elder_id}/reminder-voices`
Auth: **caregiver** (bearer or cookie), in every `APP_MODE`. Device tokens get
`401`.
```json
{
  "elder_id": 1,
  "limits": { "max_bytes": 1048576, "max_duration_ms": 15000,
              "formats": ["webm", "ogg", "m4a", "mp3", "wav"] },
  "voices": [
    {
      "id": 3,
      "elder_id": 1,
      "kind": "medicine",
      "medicine_id": null,
      "content_type": "audio/webm",
      "size_bytes": 48213,
      "duration_ms": 6020,
      "voice_url": "/api/reminder-voices/3/audio?v=9f86d081884c7d65",
      "voice_version": "9f86d081884c7d65",
      "created_at": "2026-12-12T18:00:00+05:30",
      "updated_at": "2026-12-12T18:05:00+05:30"
    }
  ]
}
```
Slots with no recording are simply absent. `404` for an unknown elder.

### `PUT /api/elders/{elder_id}/reminder-voices/{kind}[?medicine_id=42]`
Auth: caregiver. Upload **or replace** the recording for that slot.
Multipart body: one file field named **`audio`** (same field name as `/api/stt`).

→ `201` with the voice object above when the slot was empty, `200` when it
replaced an existing recording (same `id`, new `voice_version`). The previous file
is deleted.
- `404` unknown `kind`, unknown elder, or unknown `medicine_id`; `422` if
  `medicine_id` is given with a check-in kind; `409` if two first uploads for
  the same slot race (retry).
- Bumps `schedule_version` and emits `schedule_changed` + `voice_updated`.

### `DELETE /api/elders/{elder_id}/reminder-voices/{kind}[?medicine_id=42]`
Auth: caregiver. → `{ "ok": true }`; `404` if that slot has no recording.
Bumps `schedule_version`, emits `schedule_changed` + `voice_updated`
(`action: "deleted"`). Deleting the per-medicine recording makes that medicine's
doses fall back to the generic `medicine` one (if any).

### `GET /api/reminder-voices/{id}/audio`
Auth: device token (elder or family) as `Authorization: Bearer dt_...` **or**
`?token=dt_...` (for `<audio src>` / native players that can't set headers), or a
caregiver. Always use the exact `voice_url` from the schedule/list/event: it
already carries `?v=<voice_version>`; append `&token=...` if needed.
- A device only gets recordings of **its own elder**. Anything else (another
  elder's recording, a deleted one, a bad id) is `404`, never `403`.
- Response: the audio bytes with the stored `Content-Type` (`audio/webm`,
  `audio/ogg`, `audio/mp4`, `audio/mpeg` or `audio/wav`), `ETag:
  "<sha256>"`, `Cache-Control: private, no-cache`. Send `If-None-Match` to get a
  `304`.
- After a replace, an old `voice_url` (stale `?v=`) still returns the *current*
  clip; the `v` parameter only exists to bust caches.

### Offline caching on the phone
`voice_version` is the first 16 hex characters of the clip's SHA-256: identical
bytes give the same version, and any change gives a new one. Cache the file keyed by
`voice_version`. On each `GET /api/schedule`, download any `voice_url` whose
`voice_version` you don't have yet, and drop cached clips no item references
any more. Items with `voice_url: null` use the built-in voice. If the download
fails, play the built-in voice. Never block a reminder on a download.

### Lifecycle
- Deleting a medicine (`DELETE /api/medicines/{id}`) deletes its per-medicine
  recording (with a `voice_updated` `deleted` event). The generic one stays.
- `POST /api/setup` (home mode, before pairing) recreates the medicines, so it
  drops all per-medicine recordings. The generic and check-in ones stay.
- Deleting an elder deletes all of its recordings, both rows and files. The
  demo reseed wipes them all.
- Daily backups (`DATA_DIR/backups/`) now hold `smriti-<date>.db` **and**
  `reminder-voices-<date>.tar.gz` (files under `reminder_voices/elder_<id>/`);
  14 days of each are kept. To restore, copy the `.db` back to
  `DATA_DIR/smriti.db` and untar the archive into `DATA_DIR`.
- `GET /api/export` includes a `reminder_voices` table (metadata only, no
  audio).
- Devices now remember which elder they paired to (`devices.elder_id`, set by
  `POST /api/pair/claim`). Devices paired before this change map to the household's
  elder, so nobody needs to re-pair.

---

## Server-Sent Events (additions to `API_CONTRACT.md`'s table)

| event | sent to | data |
|---|---|---|
| `schedule_changed` | elder, family | `{ "schedule_version": number }` |
| `daily_summary` | caregiver, family | `{}` |
| `voice_updated` | elder, family, caregiver | `{ "elder_id": 1, "kind": "medicine" \| "checkin_morning" \| "checkin_evening", "medicine_id": number \| null, "action": "created" \| "replaced" \| "deleted", "voice_url": string \| null, "voice_version": string \| null }` |

`voice_updated` is always followed by `schedule_changed` (the version is bumped
too), so a phone that only listens to `schedule_changed` and refetches
`/api/schedule` still picks up the new clip. `voice_updated` lets it prefetch the
one clip directly, and lets the family dashboard refresh its recordings list.

`GET /api/stream?role=elder\|caregiver\|family&token=...` — `family` behaves like
`caregiver` for stream purposes (alerts, dose/checkin updates, daily summary) but
cannot call caregiver-only routes.

---

## Contract change requests
(Append notes here if a shape must change.)

- **Resolved (2026-12-12):** `frontend/MOBILE_CONTRACT_REQUESTS.md` on `finale` asked
  for five things from the backend; all five are implemented on `mob-backend` and
  documented above:
  1. `POST /api/setup` now takes the nested `{elder, medicines, contacts,
     checkin_times, quiet_hours, consent}` shape proposed there, returns
     `{"ok": true}`, and is retry-safe (atomic replace, no duplicate medicines)
     until the first device pairs, after which it's locked (`409`).
  2. `GET /api/health` now reports `app_mode`, the `mode` alias, and
     `setup_required`.
  3. `X-Device-Token` is accepted (optional, audit-only) alongside the caregiver
     bearer/cookie on caregiver-authenticated routes; CORS already allows it via
     the wildcard `Access-Control-Allow-Headers`.
  4. "Baad mein" is now `state: "snoozed"` in `POST /api/answers`, distinct from
     `"declined"` — it never starts the declined-dose escalation.
  5. `GET /api/integrations` adds `push.configured` and `stt.configured`.

- **Added (2026-12-12, backend):** family-recorded reminder voices. The new
  endpoints, the `voice_url`/`voice_version` fields on every `/api/schedule`
  item (`null` when none), and the `voice_updated` SSE event are documented
  above. This is additive: existing clients that ignore the new fields are unaffected.
- **Added (2026-12-13, backend):** `POST /api/distress` now uses `source`
  (`voice` | `button` | `fall`). `fall` gets its own English/Hindi alert text
  instead of "(distress button pressed)", and alerts gain `distress_source`.
  Requested in `frontend/android/BUGS_FOR_MAC_A.md` #4. Additive: no existing
  field changed shape.
