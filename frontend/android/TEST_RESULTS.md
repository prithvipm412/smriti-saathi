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

Remaining rows of the section 6 matrix (reminder-while-locked, no-answer
escalation, reboot, airplane mode, distress phrase, Doze, 30-minute
profiling, etc.) are recorded below as Part 2/3 land, since most of them
exercise the native reminder pipeline that doesn't exist until then.
