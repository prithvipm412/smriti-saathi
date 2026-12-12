# Contract review: `origin/mob-frontend` vs. `docs/MOBILE_CONTRACT.md`

Read-only review (`git show`/`git diff` against `origin/mob-frontend` @ `623b929`,
2026-12-12) from the backend side of `mob-backend`. No frontend files were changed to
produce this. Backend changes requested in `frontend/MOBILE_CONTRACT_REQUESTS.md`
(read from `finale`) were implemented separately and are tracked in
`docs/MOBILE_CONTRACT.md`'s "Contract change requests" section; this review instead
looks for places where the *shipped* frontend code and the *current* backend contract
still disagree.

**2026-12-12, later same day:** item #2 below is now fixed on the backend. Item #1
(the snooze state) and the SSE polling-fallback this review's demo-script section
calls for both need a `frontend/` change — attempted the same evening, but
`../ss-frontend` had uncommitted changes in-progress (new Playwright
`frontend/e2e/` suite, `playwright.config.ts`, and edits to `Elder.tsx` /
`conversation.ts` / `nativeReminders.ts`, consistent with Codex mid-task on
`PROMPT_MAC_A_CODEX.md`), so no frontend edits were made — both remain open per
the items below.

## Priority 1 — will misbehave today

### 1. "Baad mein" still sends `declined`, not the new `snoozed` state
`frontend/src/platform/nativeReminders.ts` posts, for the snooze notification action:
```ts
state: event.actionId==='confirm' ? 'confirmed' : 'declined',
value: event.actionId==='confirm' ? 'yes' : 'no',
```
`frontend/ANDROID_HANDOFF.md` says this out loud: *"The published contract only
allows a confirmed/declined answer; JS currently sends declined/no for this action.
Backend needs a distinct snooze action... Do not treat this as a confirmed dose."*

The backend now defines exactly that distinct action — `POST /api/answers` with
`state: "snoozed"` leaves the dose untouched and never creates a `declined_dose`
alert (see `docs/MOBILE_CONTRACT.md` → Notification actions). **But the frontend
code in this branch has not been updated to send it.** As shipped, tapping "Baad
mein" on a real phone will still fire a `declined_dose` alert to the caregiver 15
minutes after a snoozed reminder goes unconfirmed — the exact bug both sides were
trying to avoid.

**Action needed (frontend, not done here):** change `nativeReminders.ts`'s snooze
branch to `state:'snoozed', value:null`.

### 2. ~~`DailySummary` 401s on the existing (judged) web demo path~~ FIXED (2026-12-12, backend)
`frontend/src/pages/Caregiver.tsx` renders `<DailySummary/>` unconditionally on the
"Today" tab. `DailySummary.tsx` calls `GET /api/summary/today` via `api.get(...)`
(device-or-caregiver auth headers, not forced).

`frontend/src/components/SetupGate.tsx` only forces the `/setup` pairing/login flow
when `platform.native || home-mode`. On the **plain web app in demo mode** — the
flow judges will actually open at `/caregiver` — `SetupGate` lets the route through
with `connection().deviceToken === ''` and `connection().caregiverToken === ''`. No
pairing or login ever happens for that path; it never did, and `docs/MOBILE_CONTRACT.md`
says *"The web app's endpoints are unchanged."*

But `GET /api/summary/today` (`backend/app/routes/summary.py`) requires
`get_current_device_or_caregiver` **unconditionally** — it doesn't check `APP_MODE`
the way `GET /api/stream` does (`stream.py`'s `_authorized()` only enforces auth
when `APP_MODE == "home"`). So on the plain web demo, every `/api/summary/today`
call 401s. `DailySummary.tsx` swallows the error (`.catch(()=>{})`) and renders
`null`, so there's no visible crash — but the "Daily family summary" card, a
P1 feature, silently never appears in the judged demo.

**Root cause, backend side:** `schedule.py`, `summary.py`, `push.py`, and `stt.py`
all enforced device-or-caregiver auth regardless of `APP_MODE`, while `stream.py`
only did so in `home` mode. That was the inconsistency — not a frontend bug.

**Fixed:** `GET /api/summary/today` now uses
`auth.get_current_device_or_caregiver_in_home_mode`, which is a no-op pass-through
in `demo` mode (same pattern as `stream.py`'s `_authorized()`) and still enforces
auth in `home` mode. No frontend change was needed for this one — the frontend's
own request code was already correct, it just needed the backend to stop
unconditionally requiring auth here. `/api/schedule`, `/api/push/register`, and
`/api/stt` were deliberately left enforcing auth unconditionally, since all three
are only ever called by a device that has already paired (see #5 below) — making
them mode-aware too isn't needed and would be a wider change than this fix called
for.

## Priority 2 — consistent, worth double-checking before finale

### 3. Home setup (`POST /api/setup`) body and `/api/health` fields match exactly
`HomeSetup.tsx` posts `{elder:{name,address_term,language}, medicines, contacts,
checkin_times, quiet_hours, consent:{given,method}}` and `Setup.tsx`/`SetupGate.tsx`
read `app_mode`/`mode`/`setup_required` from `/api/health` — this lines up field-for-
field with the implementation now on `mob-backend`. No action needed. One thing to
confirm once devices are available: the frontend has no retry-after-pairing path if
`/api/setup` ever needs to be re-run (it now hard-`409`s once any device has
paired, by backend design — see the contract) — the UI doesn't appear to handle a
`409` from `/setup` specially, it just shows the raw error text via `ApiError`.
Acceptable for finale, but worth a friendlier message for P2.

### 4. `X-Device-Token`, `/api/integrations` `stt`/`push`, `/api/stt`, `/api/push/register` all line up
- `connection.ts`'s `authHeaders()` sends `X-Device-Token` alongside the caregiver
  bearer exactly as documented.
- `serverSpeech.ts` checks `integrations.stt.configured` before ever calling
  `POST /api/stt`, and treats a `404` as "disable for this session" — matches.
- `push.ts` checks `integrations.push.configured` (and a `VITE_FIREBASE_CONFIGURED`
  build flag) before registering, and posts `{fcm_token}` to `/api/push/register`
  with the device bearer — matches `push.py`.
- `/api/stt`'s multipart field name (`audio`) matches what `serverSpeech.ts` sends.

### 5. `/api/schedule` is only ever called when it's safe to
`platform/runtime.ts` only fetches `/schedule?days=2` when
`platform.native && role === 'elder'` — i.e. only after the elder device has
paired and holds a device token. `/api/schedule`'s unconditional auth requirement
is therefore not a practical problem the way `/api/summary/today`'s is (see #2).

## Minor / cosmetic

### 6. `mocks`/mock-mode `api.ts` fixtures don't include the new `integrations` fields
`frontend/src/lib/api.ts`'s `mockIntegrations` (used only under
`VITE_USE_MOCK=true`) still has just `sms`/`sarvam`, not the new `stt`/`push` keys.
Harmless for the real backend; `serverSpeech.ts`/`push.ts` reading
`integrations.stt?.configured` / `integrations.push?.configured` in mock mode will
just get `undefined` → falsy → features silently stay off in mock mode. Not worth a
backend change; flagging in case Codex wants to update the fixture for mock-mode
parity.

### 7. `/api/health`'s mock fixture omits the new fields too
Same file, same caveat: `route==='/health'` mock response has no `app_mode`/
`setup_required`. `useServerMode()` / `SetupGate` would read `undefined` and treat
it as `'unknown'`/not-home — fine for `VITE_USE_MOCK` since that mode never runs
`SetupGate`'s home-mode gate anyway in practice, but noting for completeness.

## What was *not* reviewed

This review covers the mobile-contract surface (pairing, auth, schedule, answers,
STT, push, summary, health/mode). It does not re-review `API_CONTRACT.md`'s
original web-only endpoints, which `origin/mob-frontend` doesn't appear to change.
