# Mac B · Android Studio + Claude Code — Build and test the Android app

You are the Android agent. Two other agents on another Mac own `backend/` and the rest of `frontend/`. Read `ANDROID_MVP_PLAN.md` fully first.

## Rules
- Work only on branch `mob-android`. Never touch `main`.
- You own ONLY `frontend/android/` (plus `frontend/android/README_ANDROID.md`). Do not edit `frontend/src`, `backend/` or anything else. If you find a bug there, write it in `frontend/android/BUGS_FOR_MAC_A.md` with steps to reproduce, and keep going.
- Never commit the release keystore, `google-services.json` or any key. Add them to `frontend/android/.gitignore`.
- After each step: build, install on the real phone, commit, `git push -u origin mob-android`, and give a 3-line summary.

## Step 1 — Check the machine (the human has done the setup below)
Confirm and report versions: `java -version` (Android Studio's bundled JDK), `echo $ANDROID_HOME`, `adb devices` shows the phone as `device`, `node -v`, `npm -v`.

## Step 2 — Add the Android platform (once)
```
git fetch origin && git merge origin/finale
cd frontend && npm ci && npm run build
npx cap add android
npx cap sync android
```
Commit the generated `frontend/android/` folder.

## Step 3 — Native settings
In `AndroidManifest.xml` and resources:
- Permissions: `RECORD_AUDIO`, `INTERNET`, `POST_NOTIFICATIONS`, `SCHEDULE_EXACT_ALARM`, `RECEIVE_BOOT_COMPLETED`, `WAKE_LOCK`, `VIBRATE`. Add `USE_EXACT_ALARM` only if the plugin docs recommend it for alarm-central apps; explain your choice in the README.
- Speech: add the `<queries>` entry for `android.speech.RecognitionService` (needed on Android 11+ for the recogniser to be visible).
- Notification sound: copy the BP reminder Sarvam clip from `frontend/public/voice/` into `res/raw/reminder_voice.mp3` (lowercase, no dashes).
- Portrait only for the main activity; adaptive app icon and splash from `frontend/resources/` using `@capacitor/assets` if Codex added source images, otherwise a simple navy icon with "स".
- Network: HTTPS only. For local debugging only, a debug-build network security config may allow the Mac's LAN IP; never in release.
- Apply any extra settings listed in Codex's latest summary in `BUGS_FOR_MAC_A.md` or its commits.

## Step 4 — Run on the real phone
`npx cap run android` (or open `frontend/android` in Android Studio and press Run). Watch `adb logcat | grep -iE "capacitor|chromium|smriti|AndroidRuntime"` for errors and fix anything native.

## Step 5 — Test matrix
Run every test in section 6 of `ANDROID_MVP_PLAN.md` on the phone. Record pass/fail in `frontend/android/TEST_RESULTS.md`, with logcat excerpts for failures. Useful commands:
- Doze: `adb shell dumpsys deviceidle force-idle` (undo with `adb shell dumpsys deviceidle unforce`).
- Reboot test: `adb reboot`.
- Offline: toggle airplane mode on the phone.
- Performance: Android Studio Profiler for memory and CPU during 30 minutes of use.

## Step 6 — Builds
- Debug APK: `cd frontend/android && ./gradlew assembleDebug` → copy `app/build/outputs/apk/debug/app-debug.apk` to `~/Desktop/SmritiSaathi-debug.apk`.
- Release: create a keystore outside the repo, add signing config read from `~/.gradle/gradle.properties`, `./gradlew assembleRelease`, and document the steps.
- Write `frontend/android/README_ANDROID.md`: setup, build, install with `adb install -r`, battery-optimisation and Autostart steps for Xiaomi / Realme / Vivo / Oppo / Samsung, screen pinning for a dedicated elder phone.

## Done when
The debug APK installs on both demo phones, the test matrix passes (or each failure is logged with a clear owner), and everything is pushed to `mob-android`.
