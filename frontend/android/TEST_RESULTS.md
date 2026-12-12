# Android manual test matrix results

Phone: single real device (`adb devices` → `RZCX11KSP8K`, `device`).
Backend: local (this Mac), demo mode, HTTPS via self-signed cert, reached
from the phone via `adb reverse tcp:3000 tcp:3000` — see `README_ANDROID.md`.

Machine check (`PROMPT_MAC_B_ANDROID.md` step 1):
- `java -version`: Android Studio's bundled JDK reports 25.0.4.1 — too new
  for Gradle 8.14.3 to run itself on (see README). Used `openjdk@21` via
  Homebrew for the Gradle JVM; the app still compiles at Java 21 language
  level either way.
- `$ANDROID_HOME`: `/Users/shriwas/Library/Android/sdk`
- `adb devices`: one device, state `device`
- `node -v` / `npm -v`: v26.15.0 / 11.21.3

## Part 1

| # | Test | Result |
|---|---|---|
| 1 | Fresh install → elder role → pair → allow permissions | **PASS** — lands on elder home screen ("Namaste, Mummy"), "● Connected", no crash, no `FATAL EXCEPTION` in logcat. Mic/Notifications/Exact alarms all show "Allowed" in the app's own permission screen. |

Non-fatal issues found during this pass (not blocking, logged for Mac A in
`BUGS_FOR_MAC_A.md`): a repeated "Error injecting safe area CSS" console
error, and a `Filesystem.readdir` error on first launch for a cache dir that
doesn't exist yet.

## Part 2 — native reminder pipeline

All tests below fire a real `AlarmManager.setAlarmClock()` alarm a short time
in the future (not a simulated broadcast — `adb shell am broadcast -n` to a
non-exported receiver is silently dropped by this device's broadcast
security policy, confirmed separately; this is a device/OS restriction, not
an app bug, and isn't how reminders actually fire in production). The test
entry is injected directly into Capacitor's own `NOTIFICATION_STORE`
SharedPreferences file (the same store `ReminderAlarmScheduler` reads in
production), then the app process is restarted so it re-reads it — this
exercises the exact same code path a real dose/check-in reminder does.

| # | Test | Result |
|---|---|---|
| 2 | Alarm fires on time → `ReminderActivity` opens full-screen, beige/cherry-red, speaks the prompt, listens automatically | **PASS** — confirmed via screenshot + logcat (`startActivity succeeded`) and `dumpsys window` focus. |
| 3 | Full voice round trip: TTS → on-device speech recognition → `POST /api/interpret` → `POST /api/answers` | **PASS** — real recognized transcript "ले ली" correctly interpreted as `confirmed`/`yes` by the backend; verified in `backend/data/smriti.db`'s `answers` table (`idempotency_key`, `state`, `transcript`, `latency_ms` all populated correctly). |
| 4 | "heard" posted immediately, final state posted once resolved (both idempotent) | **PASS** — two distinct idempotency keys per reminder, both land as separate rows, no duplicates. |
| 5 | No speech heard → repeats prompt once → no speech again → closes quietly (no further POST) | **PASS** — observed `ReminderActivity` closing itself ~13–20s after opening with no manual input, focus returning to whatever was foregrounded before. |
| 6 | "Le li ✅" / "Baad mein ⏰" buttons remain visible and tappable as a fallback the whole time | **PASS** (visual — see screenshot; manual tap path shares the same answer-posting code as voice, not separately exercised live). |
| 7 | Backend unreachable when a reminder fires → answer is queued, not lost | **PASS** — backend process paused (`kill -STOP`) during a test alarm; the "heard" answer appeared in `smriti_answer_outbox` SharedPreferences instead of being posted. |
| 8 | Queued answer is sent automatically once connectivity returns, without duplicating | **PASS** — backend resumed (`kill -CONT`); `AnswerWorker`'s `NetworkType.CONNECTED`-constrained `WorkManager` job drained the outbox (`smriti_answer_outbox` back to empty `<map />`) within its retry window, and the row appeared in `answers` with the exact idempotency key that had been queued. |
| 9 | Doze: alarm still fires while idle | **PARTIAL PASS** — the device would not enter true deep IDLE over USB while charging (a known adb/OEM limitation, not app-specific); however `dumpsys alarm`'s dedicated "Next wake from idle" slot confirmed the alarm is correctly classified as Doze-exempt (consequence of `setAlarmClock()`), and it fired exactly on time regardless. |
| 10 | Reboot: alarms are re-armed afterward | **PASS after a fix** — see bug below. After the fix, all 5 real scheduled reminders were present in `dumpsys alarm` again after a full `adb reboot`, without re-opening the app manually beyond the first post-reboot launch. |

### Bug found and fixed during testing: boot crash

First reboot test **crashed the app on every cold start** with:
```
FATAL EXCEPTION: pool-4-thread-1
java.lang.IllegalStateException: SharedPreferences in credential encrypted
storage are not available until after user (id 0) is unlocked
  at ... NotificationStoreReader.readPendingReminders
  at ... ReminderAlarmScheduler.rescheduleAll
  at ... SmritiApplication.onCreate$lambda$0
```
Root cause: `BootReceiver` listened for both `BOOT_COMPLETED` and
`LOCKED_BOOT_COMPLETED`. The latter fires in Direct Boot mode, before the
user's first unlock after a reboot, when only device-protected storage is
available — but the reminder schedule lives in default (credential-encrypted)
`SharedPreferences`, which throws instead of returning empty at that point.
Because `Application.onCreate()` runs before any receiver's `onReceive()`,
the exception happened during process start itself and took the whole app
down — an uncaught exception kills the process on *any* thread, not just
main.

Fix (both applied, intentionally redundant):
1. `BootReceiver` now only declares `BOOT_COMPLETED` (manifest and code),
   which fires after the user's first unlock — by which point default
   SharedPreferences are available. `LOCKED_BOOT_COMPLETED` was never
   actually usable here anyway, since the schedule itself can't be read
   that early regardless of which broadcast triggers the attempt.
2. The background reschedule work in both `SmritiApplication.onCreate()`
   and `MainActivity.onResume()` is now wrapped in try/catch, logging a
   warning instead of propagating — a backstop against *any* future
   unexpected exception in this path, not just this specific one, since
   this path runs unattended and must never be allowed to crash the app a
   family member depends on.

Re-tested after the fix: a full `adb reboot` no longer crashes the app (even
though some *other* early-boot trigger — almost certainly one of the
`androidx.work` library's own declared boot receivers, which starts our
process regardless of what our own manifest declares — still invokes
`SmritiApplication.onCreate()` before unlock; this is now caught and logged,
confirmed via `adb logcat` showing the caught warning instead of a crash),
and alarms are correctly re-armed once the app is opened (or `BOOT_COMPLETED`
fires) after unlock.

**Second, independent reboot test (after Part 3 landed):** rebooted again to
confirm the fix still holds with the fall-detection code added. `adb shell
getprop sys.boot_completed` → `1`, device uptime ~18 min post-boot. No
`FATAL EXCEPTION` anywhere in logcat for this boot. `adb shell dumpsys alarm`
shows 16 `REMINDER_ALARM_FIRE` entries (8 scheduled alarms × 2 lines each in
this dump's format), with `rtc=` set-times at `2026-12-12 23:59:11` and
`2026-12-13 00:01:07` — both after this boot, confirming the alarms were
freshly re-armed on this cold start rather than being stale leftovers.

### Not yet tested
- A second physical phone (the handoff doc's two-device matrix) — only one
  device was available this session.
- Manual "Le li"/"Baad mein" button taps specifically (the voice path was
  exercised live instead; both call the same `AnswerOutbox.submit`, so this
  is lower-risk, but not independently verified on-device).
- Full screen-off + locked-screen variant specifically (tests above ran
  with the screen on/unlocked for observability); the `showWhenLocked` /
  `turnScreenOn` flags are standard, documented API and were not altered
  from their usual behavior.

## Part 3 — fall detection

**Methodology note:** a real fall (free-fall → impact → 10s stillness) can't
safely be tested by actually dropping the phone, and Android has no public
way to inject synthetic accelerometer samples into a real sensor without
root. So `FallDetectionService` got a debug-only manual trigger
(`EXTRA_TEST_TRIGGER`, gated by `BuildConfig.DEBUG`, exposed as a "Test fall
alert" button on the fall-detection settings screen only in debug builds)
that calls the exact same `triggerFallAlert()` the real sensor state machine
would call — every test below exercises the real alert → `ReminderActivity`
→ backend path, just with a manually-triggered entry point instead of a
physical drop. The sensor state machine itself (free-fall/impact/stillness
thresholds) is implemented per spec but **could not be exercised live this
session** — flagged as a real limitation, not silently skipped.

| # | Test | Result |
|---|---|---|
| 1 | Toggle fall detection on (settings screen reached via the "Fall detection" launcher shortcut) | **FAIL → FIXED.** First attempt crashed: `SecurityException: Starting FGS with type health ... requires permissions: all of [FOREGROUND_SERVICE_HEALTH] any of [ACTIVITY_RECOGNITION, HIGH_SAMPLING_RATE_SENSORS, health.READ_*]`. Android 14+ requires FOREGROUND_SERVICE_HEALTH **plus** one of a short allow-list for a "health"-type foreground service; only the first had been declared. Fixed by adding `HIGH_SAMPLING_RATE_SENSORS` (a normal, no-runtime-prompt permission, and an accurate description of what the service does — reads the accelerometer at `SENSOR_DELAY_GAME`). Re-tested: confirmed via `dumpsys activity services` (`isForeground=true foregroundId=777003`) and no `FATAL EXCEPTION` in logcat. |
| 2 | Persistent notification while on | **PASS** — confirmed via `dumpsys notification` (`id=777003 ... flags=ONGOING_EVENT|NO_CLEAR|FOREGROUND_SERVICE`), channel `smriti_fall_service`, Hindi/English text "Gir jaane ka pata lagaya ja raha hai". |
| 3 | Toggle off | **PASS** — service stops cleanly (`dumpsys activity services` shows 0 instances), switch persists its state across the app process (SharedPreferences-backed). |
| 4 | Manual trigger → "Mummy, aap theek hain?" → "Main theek hoon" button | **PASS** — full-screen beige/cherry-red screen opens, TTS speaks the prompt (confirmed via the device's own live-caption overlay showing the spoken text), tapping the button shows "Theek hai! 😊" and closes after 2s. No backend call made (correct — nothing to report when the elder confirms they're fine). No crash. |
| 5 | Manual trigger → no response within 30s → `/api/distress` | **PASS (first run)** — confirmed via direct SQLite read of `backend/data/smriti.db`: a new `alerts` row (`kind=distress, severity=critical`) was created at the exact second the 30s window elapsed. |
| 6 | Same test, repeated | **Inconclusive, not a resolved bug** — no new alert row appeared on a second run. While investigating, `adb shell dumpsys window` showed focus had moved to Gmail/the notification shade — the phone's own owner was concurrently, genuinely using the phone during this test. Per this project's device-safety protocol (see `README_ANDROID.md`), all input automation stopped immediately once that was detected, rather than digging further or retrying. While diagnosing row #6 (before the owner's activity was confirmed) a real, separate bug was found and fixed: `listenForFallResponse`'s "heard nothing, and the 30s window has already elapsed" branch was a silent no-op instead of calling `finishFallTimeout()` — the outer `postDelayed` safety-net timer should still have caught it independently, but this inner-loop path is now fixed regardless so the timeout doesn't depend on only one of the two timers. Logging (`Log.i`/`Log.w`) was also added around the distress POST and recognized speech, since the original code swallowed the POST's exception silently with no trace. Worth a clean re-run next session when the phone is free. |
| 7 | Default-off | **PASS** — fresh install, `FallDetectionService.isEnabled()` reads `false` (key absent from `smriti_native_cache` SharedPreferences) until the switch is used. |

Not tested this session (needs a free device + more time): the real sensor
free-fall/impact/stillness thresholds (no safe way to test on this hardware),
distress-keyword-while-down path (needs a spoken Hindi distress phrase at
the right moment in the 30s window), reboot survival of the fall-detection
setting itself (`FallDetectionService.startIfEnabled()` is wired into the
same try/caught `SmritiApplication.onCreate()` path already verified crash-
safe in Part 2, but not independently re-tested after a fresh reboot for
Part 3 specifically).

## 12 s listening window, voice "Le li" / "Baad mein" (2026-12-13, 02:26–03:23)

Build: mob-android + origin/finale `7523fd5`, debug APK, phone paired (not
reseeded, app not force-stopped). Backend demo mode, clock 1x, settings
restored after every test (evening 19:00, quiet hours 22:30–06:30).

Change: `NativeSpeech.listen()` now holds a ~12 s window. Google's recognizer
ends a session after ~3–5 s of silence (`NO_SPEECH_DETECTED`), so a session
that hears nothing is restarted while the window lasts; the question is
repeated only once the whole window has passed. `cancel()` also cancels a
pending restart, so buttons end listening immediately and speech and
listening never overlap. Applies to every question (dose, check-in, fall).

| # | Test | Result |
|---|---|---|
| 1 | Merge origin/finale `7523fd5`, npm ci, build, cap sync, install | **PASS** |
| 2 | Recognizer restart inside the window (locked, dose:56 03:01) | **PASS** — `NO_SPEECH_DETECTED` at +2.9 s, new session started 170 ms later, still listening (logcat `RecognitionService#onStartListening` twice). |
| 3 | Three-question check-in by voice, locked, answering after ~6 s | **PARTIAL** — 03:05 check-in:38: "हां" heard by voice and recorded (ate=yes), but the reply came at ~3 s, not 6 s; mood and help were answered by button taps. Runs at 02:30, 02:39, 02:48, 03:17 were also finished by taps within 3–5 s. **A voice reply after 6–12 s has not been observed on the phone yet.** |
| 4 | Buttons still usable while listening | **PASS** — every tap above ended listening at once and recorded the answer (outbox empty, check-ins completed). |
| 5 | "Le li" button (dose:48 02:33, dose:58 03:08) | **PASS** — confirmed/yes. |
| 6 | "Le li" by voice | **PASS (earlier, 02:00 dose:46)** — "ले ली" confirmed. Not repeated in this build: dose:58 was tapped. |
| 7 | "Baad mein" button (dose:49 02:35) | **PASS** — answer snoozed/no, re-alarm armed for +10 min. |
| 8 | Snooze alarm survives the app re-syncing | **FAIL → FIXED, not re-verified on phone.** The 02:45 snooze alarm was cancelled when the app reopened: `rescheduleAll()` treated it as stale because Capacitor's store only had the (past) original time. Snoozes are now kept in their own prefs and re-armed by `rescheduleAll()` until they fire. |
| 9 | "बाद में" by voice | **FAIL → FIXED, not re-verified on phone.** `/interpret` reads "baad mein" as "no", which would record a refused dose. A dose now treats "बाद में / baad mein / थोड़ी देर" as a snooze (distress still wins). Unit test `HindiKeywordsSnoozeTest` passes (7/7 tests). |
| 10 | Reminder while the phone is unlocked and in use (03:10, 03:20) | **Expected Android behaviour** — the full-screen intent shows as a heads-up notification (`Abort background activity starts`) instead of taking over the screen; tapping it opens the reminder. |

Observed: at 02:52 (dose:52) the phone picked up real nearby speech,
"नहीं नहीं चल रहा है", and recorded the dose as declined. The microphone
hears the room, so a nearby conversation can answer a reminder.

Test data left in the DB (no reseed allowed): check-ins 35–39, medicines
3 and 4 ("Test dawai", "Test dawai do") with their doses.
