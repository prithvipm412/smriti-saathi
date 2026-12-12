package org.smritisaathi.app.reminders

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * AlarmManager alarms are cleared on reboot; re-read the stored schedule and
 * re-arm them. Deliberately BOOT_COMPLETED only, not LOCKED_BOOT_COMPLETED:
 * the stored schedule lives in default (credential-encrypted) SharedPreferences,
 * which throws IllegalStateException if touched before the user's first
 * unlock after a reboot — BOOT_COMPLETED only fires after that unlock.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            ReminderAlarmScheduler.rescheduleAll(context)
        }
    }
}
