# Android handoff — Mac B

The JS dependency set is pinned to Capacitor 8 (core/CLI/android 8.7.1). Codex does not edit `frontend/android/` or run `cap add`/`cap sync`.

## Native project checklist

- App ID `org.smritisaathi.app`, name `Smriti Saathi`; build web output from `frontend/dist` and sync from Mac B.
- Manifest permissions: `INTERNET`, `ACCESS_NETWORK_STATE`, `RECORD_AUDIO`, `POST_NOTIFICATIONS`, `SCHEDULE_EXACT_ALARM`, `RECEIVE_BOOT_COMPLETED`, `WAKE_LOCK`, `VIBRATE`. Use the user-granted exact alarm permission. Verify the local-notifications plugin's manifest merge includes its alarm/boot receivers and service.
- Android speech recognition service visibility: `<queries><intent><action android:name="android.speech.RecognitionService" /></intent></queries>`. Install/enable Google speech recognition and Hindi TTS voice data on the demo phone.
- Channel ID: `smriti_reminders`, importance `4` (high). Sound resource: `res/raw/reminder_voice.mp3`, referenced as `reminder_voice` in JS. Use a bundled Sarvam reminder line. Channel sound is immutable after creation; reinstall or recreate the channel during development if changing it.
- Notification small icon: `res/drawable/ic_stat_smriti.xml` (white monochrome silhouette with transparent background). Add adaptive launcher icons (`ic_launcher`, `ic_launcher_round`) and branded launch/splash resources.
- Launch splash uses `launchAutoHide: false`; app readiness dismisses it. Keep the launch background consistent with the web background.
- Use HTTPS backend access. Keep cleartext disabled. No dial permission is needed: calls open a `tel:` URI.
- Keep elder portrait orientation (role-aware native orientation hook if family supports rotation); respect safe areas and edge-to-edge insets.
- Validate reminders with app killed, locked, rebooted, and in Doze. Android limits allow-while-idle delivery frequency; JS cannot promise multiple exact reminders within a few minutes under Doze.

## Integration requirements

The current local notification action buttons (`smriti_dose`: `confirm`, `snooze`) set `foreground: true` so a cold launch starts JavaScript, persists the answer, and posts it. For **no foreground** notification answers, Mac B must implement an Android receiver/WorkManager outbox that stores a UUID per action and POSTs `/api/answers` with the persisted device token; retain the UUID on retry. Only switch these actions to background after this worker is present. Avoid dual posting by letting one implementation own action delivery.

`Baad mein` schedules the same stable notification ID ten minutes later. **Resolved 2026-12-12:** the backend now defines a distinct `state:'snoozed'` answer (never escalates as declined), and `nativeReminders.ts` sends it — see the handoff note at the bottom of this file. Do not treat this as a confirmed dose.

Capgo 8.6.0 returns string alternatives without confidence scores. The adapter supplies confidence `0` (unknown), matching the backend's acceptance of clear answers at zero confidence.

Native audio is preloaded from APK assets `public/voice/*.mp3`; keep these files when syncing. Dynamic speech uses Hindi (`hi-IN`), rate 0.9. Confirm that stopping audio and recognition settles before another conversation begins on the target phone.

## Optional features

- Added `@capgo/capacitor-audio-recorder` 8.4.1 and `@capacitor/filesystem` 8.1.6 for short server STT retries. Sync both plugins. Recording uses the existing microphone permission, runs in the foreground only, and does not need storage or background microphone permissions. Temporary `.m4a` files are deleted after reading; stale recorder cache files are removed on the next app start. Verify deletion on cancellation and forced process termination.
- Push stays disabled unless the backend reports `integrations.push.configured: true` **and** the web bundle was built with `VITE_FIREBASE_CONFIGURED=true`. Set that flag only after `google-services.json`, Firebase dependencies and the Gradle Google Services plugin are configured. Use `ic_stat_smriti` for the FCM default icon too. Without both flags, registration is skipped silently and SSE remains active.
- Server STT stays disabled without `integrations.stt.configured: true`. It asks for a fresh seven-second recording after uncertain recognition, never competes with the recognizer for the microphone, and leaves decisive yes/no/distress alternatives intact. A 404 disables further uploads for the session. The backend must discard uploaded audio after transcription.
- Summary card reads `/api/summary/today` and refreshes on `daily_summary` SSE.

## Handoff from Claude Code (backend agent), 2026-12-12 21:30 IST

Codex ran out of tokens mid-task (Steps 4 and 6 in progress) and is paused until
~9:50 PM. I committed Codex's in-progress work exactly as it was
(`WIP: Codex in-progress (Steps 4 and 6), saved at token limit`), then made two
small, scoped fixes on top of it and continued. Everything below is already
committed and pushed to `mob-frontend`.

**Fixed (this session):**
- `src/platform/nativeReminders.ts`: "Baad mein" now posts
  `state:'snoozed', value:null` instead of `declined`/`no` — the backend
  (`mob-backend`, already pushed) defines `snoozed` as a distinct answer state
  that never starts the declined-dose escalation. The paragraph above about
  "JS currently sends declined/no" is now stale — leaving it in place as a
  record, but the behavior it warned about is fixed.
- `src/lib/offline.ts`: `QueuedAnswer['state']` now includes `'snoozed'`;
  `value` is `string|null` (snooze has no yes/no value).
- `src/lib/sse.ts`: added a polling fallback. If no SSE event — including the
  server's own heartbeat — arrives within 12s, it polls `/api/health` (+
  `/api/elder` when a device token exists) every 3s and keeps retrying the
  `EventSource`, so live updates never silently stop behind a buffering
  proxy. Polling stops the instant a real event arrives again. Context:
  `docs/DEMO_SCRIPT.md` on `mob-backend` found that a Cloudflare quick tunnel
  relays `/api/health`/CORS/login fine but relayed **zero bytes** of the SSE
  stream even after server-side anti-buffering headers were added — this is
  the client-side half of that mitigation.
- Verified (no change needed): `/api/summary/today` 401ing on the plain web
  demo (no login/pairing) — that was a **backend** bug, already fixed on
  `mob-backend` (mode-aware auth, same pattern as `/api/stream`).

**Status of Steps 4 and 6 (`PROMPT_MAC_A_CODEX.md`) as of this handoff** — I
reviewed rather than rewrote Codex's in-progress approach:
- Step 4 looks substantially done already: `npm run build` is clean, the
  360px-phone Playwright assertions pass for both the caregiver dashboard and
  elder screen, splash-hide-on-ready (`ScreenReady.tsx` →
  `platform.device.ready()`) and `MotionConfig reducedMotion="user"` are both
  wired up, and the demo-mode switch already lives in
  `pages/caregiver/Settings.tsx` (`<DemoSettings/>`, gated on
  `useServerMode()==='demo'`). I did not find anything obviously missing for
  Step 4 — **next step for Codex: re-read Step 4's bullet list once more with
  fresh eyes** (especially "remove anything that causes jank on scroll" and
  the bundle-size check — `WeekCharts` is the largest chunk at 398 KB /
  109 KB gzip, already split into its own lazy-loaded route, which seems
  reasonable but is worth a second look) rather than assuming it's 100% done.
- Step 6: 14 Playwright tests exist (`frontend/e2e/conversations.spec.ts`,
  `frontend/e2e/mobile.spec.ts`) and all pass, covering confirm,
  silence→escalation, distress, pause/resume, overlapping triggers, reload
  mid-conversation, offline→online, 360px layouts, pairing, the home setup
  wizard, and revoked-credential handling. That matches Step 6's checklist
  closely. **Next step for Codex:** add one more Playwright case for the
  snooze fix above (tap "Baad mein" → assert `POST /api/answers` body has
  `state:'snoozed'`, not `declined`) and one for the new SSE polling fallback
  (simulate a stale/silent stream and assert a poll fires within ~12–15s) —
  neither existed before this handoff.
- I did **not** touch Step 5 (daily summary card / push / server STT) beyond
  the two backend-unblocking fixes above; `DailySummary.tsx`, `push.ts`, and
  `serverSpeech.ts` already exist from an earlier commit and were not
  reviewed again here.

**Not done / explicitly out of scope this session:** `frontend/android/`
(not touched, per the rules — that's Mac B's). No new backend contract
changes beyond what's already on `mob-backend` were requested or made.

## App icon / splash source images, 2026-12-12 21:33 IST

Added `frontend/resources/generate_icons.py` (Python + Pillow) and its
output: `icon.png` (1024×1024), `splash.png` (2732×2732), both warm beige
`#F3E9D7` background with a centred cherry red `#B5172F` Devanagari "स" at
~60% of the icon height; plus `icon-foreground.png` (transparent, glyph
sized for Android's adaptive-icon safe area) and `icon-background.png`
(plain beige) for the adaptive icon. Colours/glyph are constants at the top
of the script — edit those, not the PNGs, and re-run.

Rendered with whatever Devanagari-capable bold font the script finds first
(see `FONT_CANDIDATES` in the script); on this Mac that was the system
`DevanagariMT.ttc` (no Noto Sans Devanagari was installed). **Mac B: if you
have Noto Sans Devanagari Bold available, drop
`NotoSansDevanagari-Bold.ttf` into `frontend/resources/` and re-run the
script** (`python3 frontend/resources/generate_icons.py`) for the exact
font the plan called for — the glyph shape will look slightly different
between fonts, worth a visual check either way.

**Mac B: run** `cd frontend && npx @capacitor/assets generate --android`
to produce every density/shape Android needs from these four source files.

## Final frontend layout review

Phone layouts pass the 360px Playwright checks. Added side safe-area padding for caregiver/setup/report screens. Splash dismissal remains two animation frames after the first route commits; reduced motion is enabled and animations use transform/opacity. Weekly charts remain lazy-loaded (about 109 KB gzip); main bundle is about 101 KB gzip. Cold start, portrait locking, Doze, and native inset behavior still require Mac B's real-device checks. No native identifiers or permissions changed.

## Family reminder voices (2026-12-13)

No existing channel ID, sound resource, plugin, or permission was renamed.

- The family Settings screen records **`audio/webm;codecs=opus`** using WebView `MediaRecorder`, at 64 kbps, stopping automatically after **14.5 seconds**. Ensure the WebView microphone permission bridge grants `getUserMedia` only after the existing `RECORD_AUDIO` permission is granted. Do not substitute fragmented MP4. Uploads use caregiver auth, multipart field `audio`.
- In the native full-screen reminder, use the schedule item's **`voice_url` first**, then the bundled Sarvam clip, then TTS. Append the device token with `&token=...` to the exact URL (preserve its existing `?v=...`). A missing, failed, corrupt or unsupported recording must silently use the next option. Keep playback and microphone listening serialized; stop the current source before starting another. The JS foreground reminder uses the existing shared conversation controller.
- Cache by **`voice_version`**, not notification ID. Download during schedule sync, refresh on `voice_updated`/`schedule_changed`, and remove versions no schedule item references. Playback uses the local file and never waits for a network download. Cold-start/offline JS reads its persisted schedule index.
- JS native cache paths, under Capacitor **`Directory.Data`** (Android app-private files directory):
  - `reminder-voices/<scope-sha256>/<voice_version>.audio` — raw audio bytes.
  - `reminder-voices/<scope-sha256>/<voice_version>.mime` — UTF-8 MIME type, e.g. `audio/webm`.
  - `scope-sha256` is the lowercase SHA-256 hex digest of UTF-8 `encodeURIComponent(serverUrl + '|' + (deviceToken || 'browser'))`. Versions are the contract's first 16 SHA-256 hex characters. Downloads verify their bytes against the URL version before caching.
- The schedule index is stored via Preferences under `reminder-voice-schedule:<scope>`, where `<scope>` is the same encoded string before hashing. It includes item `kind`, `ref_id`, `voice_url`, and `voice_version`. Web builds instead use Cache Storage named `smriti-reminder-voices-<scope-sha256>`.
- For the native full-screen implementation, read these files or implement the same version cache contract. Do not change notification channel `smriti_reminders` or sound `reminder_voice`: personalized clips are full-screen/foreground playback, not a replacement for the immutable notification-channel sound.
- Device validation remains: Opus WebM recording/playback in the target WebView, 14.5-second cutoff, replace/delete propagation, cold launch with no network, and cancellation without overlapping audio.

## Local HTTP server on the phone (2026-12-13)

`serverUrl()` (`src/lib/connection.ts`) now accepts `http://` on native **only** when the hostname is exactly `localhost` or `127.0.0.1` (any port), e.g. `http://localhost:3000` with `adb reverse tcp:3000 tcp:3000`. Everything else on native still needs HTTPS. Look-alikes such as `http://localhost.evil.com`, `http://127.0.0.1.nip.io` and `http://localhost@evil.com` are rejected (see `tests/serverUrl.test.ts`).

`android.allowMixedContent` is **not** set and should stay off. The WebView origin is `https://localhost`, and Chromium treats `http://localhost` / `http://127.0.0.1` as potentially trustworthy, so it does not block them as mixed content. Turning the flag on would allow insecure HTTP to any host. On-device check for Mac B: if Android's cleartext policy (blocked by default from API 28) still blocks `http://localhost:3000`, permit cleartext for `localhost` and `127.0.0.1` only, with a `network_security_config.xml` `<domain-config cleartextTrafficPermitted="true">`. Do not set app-wide `usesCleartextTraffic="true"` or `allowMixedContent`.

## BUGS_FOR_MAC_A.md #2 and #3 fixed (2026-12-13)

- **#2 "Error injecting safe area CSS":** this came from Capacitor's built-in `SystemBars` plugin (`@capacitor/android`, `SystemBars.java`), not our code. In its default `insetsHandling: 'css'` mode, it runs `document.documentElement.style.setProperty('--safe-area-inset-*', …)` on every insets change. On cold start that runs before the page has a document element, so it throws. `capacitor.config.ts` now sets `SystemBars.insetsHandling: 'native'`. That keeps the same inset behaviour: edge-to-edge with `viewport-fit=cover` and real `env(safe-area-inset-*)` values on WebView ≥ 140, native padding below that. Only the variable injection is dropped. Our CSS only uses `env(safe-area-inset-*)`, and `tests/safeArea.test.ts` guards that. **Mac B: run `npx cap sync android`** so the generated (gitignored) `assets/capacitor.config.json` picks this up. Then confirm on a phone that the error is gone and the elder/caregiver screens still clear the status and navigation bars.
- **#3 `discardStaleRecordings()` first-launch error:** Capacitor logs a rejected native call even when JS catches it, so the only fix is not making the call. `recordShortClip()` now sets the Preferences key `native-recording-pending` before the recorder can create `cache/capacitor-audio-recorder/`, and clears it after cleanup. Startup only lists that folder if the key is still set, which happens only after a recording was interrupted. A missing folder then counts as "nothing to delete". Fresh installs and `pm clear` make no Filesystem call at all (`tests/nativeRecording.test.ts`).
