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

`Baad mein` schedules the same stable notification ID ten minutes later. The published contract only allows a confirmed/declined answer; JS currently sends declined/no for this action. Backend needs a distinct snooze action if postponement must avoid the declined-dose escalation. Do not treat this as a confirmed dose.

Capgo 8.6.0 returns string alternatives without confidence scores. The adapter supplies confidence `0` (unknown), matching the backend's acceptance of clear answers at zero confidence.

Native audio is preloaded from APK assets `public/voice/*.mp3`; keep these files when syncing. Dynamic speech uses Hindi (`hi-IN`), rate 0.9. Confirm that stopping audio and recognition settles before another conversation begins on the target phone.

## Optional features

- Added `@capgo/capacitor-audio-recorder` 8.4.1 and `@capacitor/filesystem` 8.1.6 for short server STT retries. Sync both plugins. Recording uses the existing microphone permission, runs in the foreground only, and does not need storage or background microphone permissions. Temporary `.m4a` files are deleted after reading; stale recorder cache files are removed on the next app start. Verify deletion on cancellation and forced process termination.
- Push stays disabled unless the backend reports `integrations.push.configured: true` **and** the web bundle was built with `VITE_FIREBASE_CONFIGURED=true`. Set that flag only after `google-services.json`, Firebase dependencies and the Gradle Google Services plugin are configured. Use `ic_stat_smriti` for the FCM default icon too. Without both flags, registration is skipped silently and SSE remains active.
- Server STT stays disabled without `integrations.stt.configured: true`. It asks for a fresh seven-second recording after uncertain recognition, never competes with the recognizer for the microphone, and leaves decisive yes/no/distress alternatives intact. A 404 disables further uploads for the session. The backend must discard uploaded audio after transcription.
- Summary card reads `/api/summary/today` and refreshes on `daily_summary` SSE.
