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
      "scheduled_at": "2026-12-12T09:00:00+05:30"
    },
    {
      "id": "checkin:7",
      "kind": "checkin",
      "ref_id": 7,
      "title": "Subah ka check-in",
      "scheduled_at": "2026-12-12T09:30:00+05:30"
    }
  ]
}
```
- `items` covers `[virtual_now, virtual_now + days)`, oldest first; `id` is stable
  (`"<kind>:<ref_id>"`) so the phone can key local alarms off it and cancel/reschedule
  individual alarms without wiping all of them.
- `schedule_version` is a monotonically increasing integer that changes whenever a
  medicine, its times, or the check-in times change (not when a dose/check-in merely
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
  "state": "confirmed" | "declined",
  "value": "yes" | "no",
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

---

## Server-Sent Events (additions to `API_CONTRACT.md`'s table)

| event | sent to | data |
|---|---|---|
| `schedule_changed` | elder, family | `{ "schedule_version": number }` |
| `daily_summary` | caregiver, family | `{}` |

`GET /api/stream?role=elder\|caregiver\|family&token=...` — `family` behaves like
`caregiver` for stream purposes (alerts, dose/checkin updates, daily summary) but
cannot call caregiver-only routes.

---

## Contract change requests
(Append notes here if a shape must change.)
