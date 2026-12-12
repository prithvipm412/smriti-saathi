# Frontend integration requests for the backend owner

The published mobile contract was read from `origin/mob-backend`. These notes live under `frontend/` because Codex does not own `docs/` or backend code. Please incorporate agreed changes into `docs/MOBILE_CONTRACT.md`.

1. **Atomic home setup** is not specified. The wizard needs to create the elder (including their name), medicines, contacts, check-in times, quiet hours and consent. Proposed caregiver-authenticated `POST /api/setup` body:
   ```json
   {"elder":{"name":"Shanti Sharma","address_term":"Mummy","language":"hi-IN"},"medicines":[{"name":"BP medicine","times":["09:00","21:00"]}],"contacts":[{"name":"Rohan","phone":"+919000000001","relation":"family","role":"primary"}],"checkin_times":{"morning":"09:30","evening":"19:00"},"quiet_hours":{"start":"22:30","end":"06:30"},"consent":{"given":true,"method":"button"}}
   ```
   Return `{ "ok": true }`; make retries replace the first-run plan atomically (no duplicated medicines). The frontend currently calls this proposed endpoint, preserves its local draft on error, and explicitly reports an unsupported server on 404. This is **pending backend agreement**, not a claim that this endpoint exists.
2. Public `/api/health` needs `app_mode: "home" | "demo"` and preferably `setup_required: boolean`. Until the server explicitly reports demo mode, mobile demo controls stay hidden. `mode` is accepted as a fallback alias by the UI.
3. Caregiver-only routes use the caregiver bearer in `Authorization`. Paired requests also include `X-Device-Token` so the device is identifiable; allow this header in CORS. Ordinary requests and SSE use the device bearer/query token as documented.
4. `Baad mein` currently follows the contract's declined/no payload while scheduling a ten-minute local reminder. Please define a distinct snooze action if postponing must not start the declined-dose escalation.
5. Optional features need discoverability. Proposed `/api/integrations` fields `push.configured` and `stt.configured` (booleans). Absent flags disable optional registration/server recording, and existing SSE remains active. A `/api/stt` 404 disables future uploads for that session.
