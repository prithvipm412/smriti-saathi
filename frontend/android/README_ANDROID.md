# Smriti Saathi — Android

This directory (`frontend/android/`) is the native Android project, owned by
the Android agent. It wraps the web app built from `frontend/` (Capacitor)
and adds native pieces the web app can't do on its own: full-screen alarm
reminders that work with the phone locked or the app killed, and (optional)
fall detection.

## Setup

- Android Studio with an SDK at `$ANDROID_HOME` (`adb`, `platform-tools`
  on `PATH`).
- A JDK **17 or 21** to run Gradle itself — not whatever JDK ships with a very
  new Android Studio if that happens to be newer than Gradle supports yet
  (as of this writing, Gradle 8.14.x fails on a JDK 25 JBR with "Unsupported
  class file major version 69"). This repo's Gradle build doesn't pin a
  Gradle-side JDK, so pass one explicitly:
  ```
  brew install openjdk@21
  JAVA_HOME=/opt/homebrew/opt/openjdk@21 ./gradlew assembleDebug
  ```
  (The app itself still compiles against Java 21 language level —
  `compileOptions` / `kotlinOptions.jvmTarget` in `app/build.gradle` — this is
  only about which JDK runs Gradle.)
- A real phone (emulator speech recognition is unreliable) with USB
  debugging on, authorized (`adb devices` shows `device`, not `unauthorized`).
- Google's Speech Services and a Hindi (`hi-IN`) TTS voice installed/enabled
  on the phone (Settings → System → Languages → On-device speech recognition,
  and a Hindi voice under Text-to-speech output).

## Build & install

```
cd frontend && npm ci && npm run build && npx cap sync android
cd android && JAVA_HOME=/opt/homebrew/opt/openjdk@21 ./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```
or `npx cap run android` / open in Android Studio and press Run.

Copy out a build to keep: `cp app/build/outputs/apk/debug/app-debug.apk ~/Desktop/SmritiSaathi-debug.apk`.

### Release build
1. Create a keystore **outside the repo**: `keytool -genkeypair -v -keystore ~/smriti-release.jks -alias smriti -keyalg RSA -keysize 2048 -validity 10000`.
2. Add to `~/.gradle/gradle.properties` (never in this repo):
   ```
   SMRITI_STORE_FILE=/Users/you/smriti-release.jks
   SMRITI_STORE_PASSWORD=...
   SMRITI_KEY_ALIAS=smriti
   SMRITI_KEY_PASSWORD=...
   ```
3. `./gradlew assembleRelease`. Never commit the `.jks` or
   `google-services.json` — both are gitignored in this directory
   (`frontend/android/.gitignore`).

## Running the demo backend locally (same Mac)

The backend runs locally rather than on a second Mac. `backend/` isn't
Mac B's to edit, only to run:
```
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**The app's own `serverUrl()` check refuses a non-`https` server URL on a
native build** (see `BUGS_FOR_MAC_A.md` #1), so plain `http://localhost:3000`
over cleartext won't get past that check even though the debug build's
network config allows it at the OS/WebView level. Instead, serve the dev
backend over HTTPS with a throwaway self-signed certificate for `localhost`,
which the **debug build only** bundles and trusts:

```
# one-time: generate a cert (keep key.pem out of the repo; cert.pem is
# already committed at app/src/debug/res/raw/local_dev_cert.pem)
openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem \
  -days 825 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

cd backend && source .venv/bin/activate
APP_MODE=demo DATA_DIR=./data uvicorn app.main:app --host 0.0.0.0 --port 3000 \
  --ssl-certfile /path/to/cert.pem --ssl-keyfile /path/to/key.pem
```
Then, with the phone connected over USB:
```
adb reverse tcp:3000 tcp:3000     # re-run after every reconnect/reboot
```
and enter `https://localhost:3000` as the server URL in the app.

Demo-mode seeded credentials (see `backend/app/seed.py`):
- Caregiver login: `demo@smritisaathi.app` / `demo12345`
- To get a pairing code for the elder phone without a second physical family
  phone:
  ```
  TOKEN=$(curl -sk -X POST https://localhost:3000/api/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"demo@smritisaathi.app","password":"demo12345"}' \
    | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
  curl -sk -X POST https://localhost:3000/api/pair/start \
    -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{}'
  ```
  Enter the returned 6-digit `code` on the elder phone within 10 minutes.

If the self-signed cert ever needs regenerating (expiry, different CN),
replace `app/src/debug/res/raw/local_dev_cert.pem` with the new `cert.pem`
and rebuild — the key never goes in the repo.

## Native reminder pipeline (Part 2/3)

The JS layer (`frontend/src/platform/nativeReminders.ts`) still schedules the
system notification via `@capacitor/local-notifications` — that part is
unchanged and Mac B doesn't touch it. On top of that, this project adds a
second, independent path, native-only:

- `ReminderAlarmScheduler` reads the same notifications Capacitor's plugin
  already persisted (its `NOTIFICATION_STORE` SharedPreferences — read-only,
  no plugin code modified) and sets its own `AlarmManager.setAlarmClock()`
  alarm for each one. `setAlarmClock()` both survives Doze and is one of the
  documented exemptions letting an app start an `Activity` from the
  background when it fires — which is how `ReminderActivity` can open
  full-screen over the lock screen.
- `ReminderActivity` plays the reminder on the **alarm** audio stream (heard
  even on silent/DND), listens automatically (native `SpeechRecognizer`,
  `hi-IN`), and posts the answer straight to `/api/answers` /
  `/api/interpret` with the stored device token — independent of whether the
  WebView/JS is running. "Le li ✅" / "Baad mein ⏰" buttons are always on
  screen as a manual fallback.
- Answers that fail to POST (offline) are queued (`AnswerOutbox`) and retried
  via WorkManager once connectivity returns, each with a stable idempotency
  key so a retry never double-counts.
- Fall detection (`FallDetectionService`, off by default) is a foreground
  service (type `health`, needs `FOREGROUND_SERVICE_HEALTH` +
  `HIGH_SAMPLING_RATE_SENSORS` on Android 14+) reading the accelerometer for
  free-fall (<0.5g) → impact (>2.5g) within 1s → 10s mostly-still → opens
  `ReminderActivity` in a "Mummy, aap theek hain?" mode on the alarm stream.
  A clear "theek hoon" (or the on-screen button) cancels; no answer in 30s,
  or a distress phrase, POSTs `/api/distress` with `source: "fall"` (see
  `BUGS_FOR_MAC_A.md` #4 — the backend currently ignores that field). Off by
  default; toggled via the in-app shortcut (long-press the launcher icon →
  "Fall detection settings"). A real fall can't safely be tested by dropping
  the phone, so debug builds only (`BuildConfig.DEBUG`) show an extra "Test
  fall alert" button on that same settings screen, which fires the identical
  alert path `FallDetectionService`'s own sensor logic would.

None of this touches `frontend/src`. If the JS schedule or the Capacitor
plugin's storage format ever changes shape, `ReminderItem.fromStoredJson` is
the one place that would need updating.

## Battery optimisation / autostart (Indian OEMs)

Background alarms get killed by aggressive OEM battery managers unless the
app is explicitly exempted. Ask the family to do this once, right after
install, for the **elder's** phone:

- **Xiaomi (MIUI) / Redmi / POCO:** Settings → Apps → Manage apps → Smriti
  Saathi → Autostart → enable. Also Settings → Battery → App battery saver →
  Smriti Saathi → No restrictions. Also Security app → Permissions →
  Autostart → enable Smriti Saathi.
- **Vivo (Funtouch/OriginOS):** Settings → Battery → Background power
  consumption management → Smriti Saathi → Allow. Also i Manager → App
  manager → Autostart management → enable Smriti Saathi.
- **Oppo / Realme (ColorOS/Realme UI):** Settings → Battery → App battery
  management → Smriti Saathi → Allow background activity / "Don't optimize".
  Also Settings → Apps → App management → Smriti Saathi → Allow auto-launch.
- **Samsung (OneUI):** Settings → Apps → Smriti Saathi → Battery → Unrestricted.
  Also Settings → Battery and device care → Background usage limits → make
  sure Smriti Saathi isn't in "Sleeping apps" / "Deep sleeping apps".
- **Stock Android / Pixel:** Settings → Apps → Smriti Saathi → Battery →
  Unrestricted.

All of these also show up as a plain-language walkthrough inside the app's
own setup flow when exact alarms or full-screen notifications aren't
reliably available (Android 14+ full-screen-intent permission, see below).

### Android 14+ full-screen intent permission

Android 14 (API 34) added a separate, revocable permission for showing a
full-screen notification over the lock screen. The app checks
`NotificationManagerCompat.canUseFullScreenIntent()` at startup (elder role
only) and, if it's off, offers a button that opens
`Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT` directly for this app.
Without it, reminders still ring (alarm-stream audio, system notification)
but won't force the full-screen conversation UI over a locked screen —
"Le li"/"Baad mein" are still answerable from the notification itself.

## Screen pinning (dedicated elder phone)

If the phone is used only for Smriti Saathi, pin the app so a stray tap
can't leave it:
1. Settings → Security (or Advanced settings) → "Pin windows" / "Screen
   pinning" → turn on.
2. Open Smriti Saathi, open Recents, tap the app icon at the top of its
   card → "Pin this app".
3. To unpin: hold Back + Recents (or Back + Overview, varies by OEM).

## Test matrix

See `TEST_RESULTS.md` for the section 6 (`ANDROID_MVP_PLAN.md`) manual test
matrix results.
