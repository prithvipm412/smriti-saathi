package org.smritisaathi.app

import android.app.Application
import android.util.Log
import org.smritisaathi.app.reminders.FallDetectionService
import org.smritisaathi.app.reminders.FullScreenIntentSetup
import org.smritisaathi.app.reminders.ReminderAlarmScheduler
import org.smritisaathi.app.reminders.ReminderVoiceWorker
import java.util.concurrent.Executors

/**
 * Entry point for the native reminder pipeline (full-screen alarms, offline
 * answer outbox, fall detection) that runs alongside — not instead of — the
 * Capacitor/JS app.
 */
class SmritiApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        // Re-reads the JS-scheduled notifications and re-arms our own alarms for
        // them every process start — cheap, and keeps native alarms in sync even
        // if a boot or doze-exit callback was ever missed on some OEM.
        //
        // Caught, not left to propagate: an uncaught exception on ANY thread,
        // not just main, kills the whole process (this once crashed the app
        // at every cold start after an IllegalStateException here, before the
        // user's first post-reboot unlock made SharedPreferences available —
        // see BootReceiver's BOOT_COMPLETED-only comment for the actual fix;
        // this catch is the backstop so a future edge case can't do the same).
        Executors.newSingleThreadExecutor().execute {
            try {
                ReminderAlarmScheduler.rescheduleAll(this)
                FullScreenIntentSetup.nudgeIfNeeded(this)
                FallDetectionService.startIfEnabled(this)
                // Background only: refreshes cached family reminder recordings.
                ReminderVoiceWorker.schedule(this)
            } catch (e: Exception) {
                Log.w("SmritiApplication", "Startup reminder sync failed, will retry next launch", e)
            }
        }
    }
}
