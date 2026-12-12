# Bugs / requests for Mac A (frontend/src, backend)

Mac B owns only `frontend/android/`. These are issues found there that need a
fix in `frontend/src` or `backend/`, which Mac B doesn't touch.

## 1. `serverUrl()` blocks the simplest local-dev loop on native builds

`frontend/src/lib/connection.ts`:
```ts
if(u.protocol!=='https:'&&(native||u.protocol!=='http:'))throw new Error('Use an HTTPS server URL.');
```
On a native build this accepts **only** `https:`, even for `localhost`/
`127.0.0.1`. That's correct for production, but it means the natural dev loop
— run the backend locally, `adb reverse tcp:3000 tcp:3000`, point the app at
`http://localhost:3000` — is impossible on-device even with cleartext and
mixed-content both allowed natively (which Mac B already did, debug-build
only, in `frontend/android/app/src/debug/`). The WebView-level allowances
don't matter because this check runs first, in JS, before any request.

**What Mac B did instead (no `frontend/src` change needed):** run the dev
backend over HTTPS with a throwaway self-signed cert for `localhost`, trusted
only by the debug build via a bundled trust-anchor
(`frontend/android/app/src/debug/res/xml/network_security_config.xml` +
`res/raw/local_dev_cert.pem`). Documented in `README_ANDROID.md`. This fully
unblocks local testing without touching `connection.ts`.

**Optional ask:** if you'd rather support plain `http://localhost` /
`127.0.0.1` directly (one less moving part for contributors), relax the
native check for loopback hosts specifically, e.g.:
```ts
const isLoopback = ['localhost','127.0.0.1'].includes(u.hostname);
if(u.protocol!=='https:'&&!(isLoopback&&u.protocol==='http:'))throw new Error('Use an HTTPS server URL.');
```
Not blocking — Mac B's workaround above covers it either way.

## 2. Console error every cold start: "Error injecting safe area CSS"

Logcat on every launch:
```
E/Capacitor/Console: Error injecting safe area CSS: TypeError: Cannot read properties of null (reading 'style')
```
(repeats 3x). Looks like a safe-area-inset injection script running before
some element it expects exists. Didn't block anything visible, but it's
noisy on every cold start — worth a look in whatever sets this up (likely
`frontend/src/index.html` or an early bootstrap module).

## 3. `discardStaleRecordings()` logs a Filesystem error on first-ever launch

`frontend/src/platform/nativeRecording.ts` (per `native.ts`'s
`void discardStaleRecordings()`) calls `Filesystem.readdir` on the
`capacitor-audio-recorder` cache directory at startup. On a fresh install
that directory doesn't exist yet, so the native `Filesystem` plugin logs:
```
Sending plugin error: ... "'readdir' failed because file at
'/data/user/0/org.smritisaathi.app/cache/capacitor-audio-recorder/' does not
exist." ...
```
Harmless (nothing downstream seems to care), but it's a guaranteed error on
every first launch and after `pm clear`. Wrapping the `readdir` call to treat
"directory does not exist" as "nothing to discard" would quiet it.

## 4. `/api/distress` only documents `source: "voice" | "button"`

Part 3 (fall detection, native-only, see `README_ANDROID.md`) needs a third
value, `source: "fall"`, to distinguish an unattended-fall alert from a
voice/button SOS on the caregiver dashboard. `API_CONTRACT.md` and
`docs/MOBILE_CONTRACT.md` currently only enumerate `voice | button`. The
Android fall-detection service sends `source: "fall"` regardless — please
add it to the backend's accepted enum and to the contract docs, and decide
how the caregiver dashboard should label/style it (e.g. distinct from a
voice SOS, since there's no transcript to show).

## 5. Native fallback only covers the first check-in question

The in-app (JS) check-in conversation asks three questions in sequence
(`checkin_ate` → `checkin_mood` → `checkin_help`, see `Elder.tsx`
`runCheckin`). The native full-screen reminder path Mac B added (for when
the app is backgrounded/killed/locked) only asks the `checkin_ate` question
— a single yes/no, matching the dose flow — and does not ask mood/help
natively. This is a deliberate scope cut (matches the Android prompt's own
framing of check-ins as a single confirm/decline, and keeps the native path
small and reliable) but flagging it in case the full three-question depth
matters for a native check-in: the mood/help questions remain available only
via the in-app conversation.
