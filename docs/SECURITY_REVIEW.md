# Backend security & robustness review

Scope: `backend/app/`. Findings are grouped into **fixed this session** (with
tests in `backend/tests/test_security.py`) and **documented, not fixed** —
the latter are either lower-severity, would need a frontend change to land
safely (out of scope for this agent), or are a structural property of the
current single-household design that a full fix would mean redesigning.

## Fixed

### 1. Pairing codes had no brute-force protection
`POST /api/pair/claim` takes a 6-digit code (1e6 possibilities) over a
10-minute window with no rate limiting — an attacker who can reach the
endpoint (e.g. over an exposed tunnel during setup) could brute force a
code fast enough to hijack a pairing in progress and get their own device
token for the household.
**Fix:** `auth.check_pair_claim_rate_limit`/`record_pair_claim_attempt`, an
in-memory per-IP limiter (10 attempts / 10 min, `429` after), same pattern
as the existing login rate limiter. Also added strict format validation on
`code` (must be exactly 6 digits) and bounded `device_name` length.
Test: `test_pair_claim_is_rate_limited_against_brute_force`,
`test_pair_claim_rejects_malformed_codes`.

### 2. Pure caregiver endpoints had no auth at all in home mode
`POST/PUT/DELETE /api/medicines`, `PUT /api/settings`, `PUT /api/contacts`,
`POST /api/family/{id}/photo`, and `POST /api/messages` had **zero**
authentication, in either demo or home mode — despite home mode's whole
premise being that strangers shouldn't be able to reach this server
unannounced. Once a real household exposes the backend (even via
`scripts/tunnel.sh` for a few minutes), anyone with the URL could rewrite
the elder's medicine schedule, change quiet hours/check-in times, replace
emergency contacts, or push a fake "family" voice message to the elder's
device — all without ever pairing or logging in.
**Fix:** `auth.get_current_caregiver_in_home_mode` — a new mode-aware
dependency (same pattern as `get_current_device_or_caregiver_in_home_mode`,
already used by `/api/summary/today`): no-op in `demo` mode, requires a
valid caregiver bearer/cookie in `home` mode. Applied to all five endpoints
above. Elder-triggered endpoints (`/api/distress`, `/api/consent`,
`/api/elder/pause`, `/api/answers`, `/api/interpret`, `GET`s) were
deliberately **not** gated this way — see "Not fixed" below for why.
Tests: `test_medicines_settings_contacts_mutations_require_caregiver_in_home_mode`,
`test_medicines_mutation_allowed_with_caregiver_auth_in_demo_mode`.

### 3. File uploads: path traversal via filename, and no size limit
`messages.py` and `family.py` both built a server-side path as
`f"{DIR}/{prefix}_{id}.{suffix}"` where `suffix` was taken from the
**client-supplied** filename's last `.`-separated segment with no
validation. A filename like `clip.webm/../../../../etc/cron.d/x` makes
`suffix = "webm/../../../../etc/cron.d/x"`, and `Path / f"...{suffix}"`
does **not** sanitize that — it's a working path-traversal write primitive,
not just an odd extension. Separately, both endpoints (and `/api/stt`) read
the entire upload into memory with an unbounded `await file.read()`, so any
caller could hand the server an arbitrarily large body.
**Fix:** `app/uploads.py` — `safe_extension()` only ever returns a
whitelisted, single-component extension (falls back to a safe default
otherwise), and `read_upload_within_limit()` streams the upload in 1MB
chunks and raises `413` before fully buffering anything past 10MB (5MB for
`/api/stt`). Wired into all three upload endpoints. As a side effect, this
also closes a content-type-confusion risk: `family.py`'s photo `GET` used
to infer the response's media type from whatever extension was stored, so
a crafted `suffix=".html"` could have made the photo endpoint serve
attacker HTML inline; now the stored extension is always one of
`jpg/jpeg/png/svg/webp`.
Tests: `test_message_upload_rejects_oversized_file`,
`test_message_upload_with_path_traversal_filename_cannot_escape_messages_dir`,
`test_family_photo_upload_with_path_traversal_filename_cannot_escape_photos_dir`.

### 4. Missing input validation could silently break the reminder engine
`scheduler.py` parses a medicine's `times` / check-in times / quiet hours
with `int(x) for x in hhmm.split(":")` and no error handling. A malformed
value from `POST/PUT /api/medicines` or `PUT /api/settings` (e.g.
`"times": ["25:99"]`, or a typo like `"9:0"` vs `"09:00"` — actually that
one's fine, but `"abc"` isn't) would raise inside the 5-second background
tick loop. `run_forever()`'s broad `except Exception` catches it so the
*process* survives, but **that medicine's doses silently stop
materializing forever** — the exact "reminder silently lost" failure mode
this whole app exists to prevent, just moved one layer up (bad input
instead of a logic bug).
**Fix:** `app/validation.py`'s `validate_hhmm()`, applied as a Pydantic
field validator on medicine times, check-in times, and quiet hours
(`422` on anything that isn't 24h `HH:MM`). Also added bounds/format
validation that was simply absent before: medicine/contact name length,
`sensitivity`/`language` enum checks, a phone-number shape check, and a
`role` enum check on contacts.
Tests: `test_medicine_rejects_malformed_time`,
`test_settings_rejects_bad_sensitivity_and_time`,
`test_contact_rejects_bad_phone_and_role`.

## Verified safe, no change needed

- **SQL injection:** every query goes through SQLAlchemy's ORM query
  builder with bound parameters; there is no raw SQL (`text()`/f-string
  interpolation into a statement) anywhere in `app/`. Confirmed by grep.
- **Password hashing:** bcrypt (`auth.hash_password`/`verify_password`),
  not reversible, salted per-password by `bcrypt.gensalt()`.
- **Token revocation:** both caregiver and device tokens are rows in
  `caregiver_tokens`/`devices` with a `revoked` flag checked on every
  lookup — logout and re-pairing (claiming a second elder device revokes
  the first) both actually take effect immediately, not just client-side.
- **Login rate limiting:** already present before this review (5 attempts
  / 15 min per email+IP, `429` after) — unaffected by anything here.
- **CORS:** explicit origin allowlist (`https://localhost`,
  `capacitor://localhost`, the Vite dev origin) — not a bare `*`. Credentials
  + a wildcard `Allow-Headers` is valid per the Fetch spec (only
  `Allow-Origin`/`Allow-Methods` disallow `*` with credentials), so the app
  doesn't need an explicit header list for `X-Device-Token`.

## Not fixed (documented, deliberately left open)

### A. Most GET endpoints and some elder-triggered POSTs have no auth, in either mode
`GET /api/today`, `/api/alerts`, `/api/audit`, `/api/report`,
`/api/system-health`, `/api/outbox`, `/api/messages`, `/api/family`,
`/api/week`, `/api/insights/change`, plus `POST /api/distress`,
`/api/consent`, `/api/elder/pause`, `/api/answers`, `/api/interpret` are all
open regardless of `APP_MODE`. In demo mode that's intentional (single
disposable household, the whole web app has always worked this way). In
**home mode**, this means anyone who finds the server's URL can read the
elder's full day — doses, check-ins, alerts, audit log, the doctor-ready
report — without ever pairing. This is the single biggest remaining gap.

**Why not fixed now:** unlike the five endpoints in finding #2, every one of
these is also called by the **elder device itself** during a live
conversation (answers, interpret, distress, consent, pause) or is read by
the family/elder screens without necessarily holding a caregiver login
(today, alerts, week). Frontend edits are out of scope for this session
(explicitly instructed not to touch `frontend/`), and I can't verify from
the backend alone which of these calls from the current frontend code
already attach a device token vs. none at all — gating them here, sight
unseen, risks silently breaking the live elder conversation flow in home
mode, which is strictly worse than the current gap. **Recommended follow-up**
(needs a coordinated frontend change too): gate the read-only household-data
GETs behind `get_current_device_or_caregiver_in_home_mode` (same pattern as
`/api/summary/today`), and gate elder-only POSTs behind a device-only,
home-mode-aware dependency once it's confirmed every current frontend call
site already sends the elder device token in home mode.

### B. No multi-tenancy / household isolation
There is exactly one `Elder` row, one set of `Contact`/`Medicine` rows, etc.
— the schema has no `household_id` anywhere. "Leaking another household's
data" doesn't apply today because there is structurally only ever one
household per running server; `home` mode's isolation model is "one
server per family," not "many households, one server." Worth flagging for
anyone considering a hosted multi-household version later, but fixing it
is a schema-wide redesign, not a security patch.

### C. Caregiver and device bearer tokens never expire
`CaregiverToken`/`Device` rows are valid until explicitly revoked (logout,
or claiming a second elder device) — there's no TTL. A lost/stolen phone's
token stays valid indefinitely unless someone notices and logs out /
re-pairs. Recommend adding a `created_at`-based expiry (e.g. 90 days) with
a silent re-login, but didn't want to add a surprise forced-logout
behavior without confirming the frontend's refresh/retry handling first.

### D. `/api/export` (JSON data export, added earlier this session) has no auth
Same reasoning as finding A — it's a read-only GET, open in both modes
today, same recommended fix (mode-aware device-or-caregiver auth) once the
frontend side is confirmed.

## Added later: family-recorded reminder voices (2026-12-12)

New upload surface (`PUT /api/elders/{id}/reminder-voices/{kind}`), built to
the rules above rather than the older `safe_extension()` approach:
- **Caregiver auth in every mode** (not the demo-open `*_in_home_mode`
  variant): a recorded voice is played to the elder as if it were family, so
  an unauthenticated upload would be a direct impersonation channel.
- **Type from bytes, not the client:** `app/audio_probe.py` sniffs the
  container from magic bytes and derives the stored extension and served
  `Content-Type` from that, never from the filename or part header. Video
  tracks are rejected. Served with `X-Content-Type-Options: nosniff`.
- **Size and duration:** streamed read capped at 1 MiB (`413`). Duration is
  measured from container metadata (`422` over 15 s). A file whose duration
  can't be read is rejected, not waved through.
- **Paths:** `DATA_DIR/reminder_voices/elder_<int>/<slot>-<sha16>.<ext>`,
  where every component comes from validated server-side values. The path is
  re-checked to resolve inside the voices directory on every read and unlink.
  Writes are atomic (temp file + `os.replace`).
- **Cross-elder:** the audio endpoint 404s for a device whose elder isn't the
  recording's elder (`devices.elder_id`, set at pairing).
- Tests: `backend/tests/test_reminder_voices.py`.
