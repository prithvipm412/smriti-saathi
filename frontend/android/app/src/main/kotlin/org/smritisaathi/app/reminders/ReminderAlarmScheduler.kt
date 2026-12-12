package org.smritisaathi.app.reminders

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import org.smritisaathi.app.MainActivity

/**
 * A second, native-only exact-alarm pipeline that runs alongside the
 * Capacitor local-notifications plugin's own alarms (unchanged, still
 * JS-owned) rather than instead of them: that plugin keeps showing its
 * normal system notification with "Le li"/"Baad mein" actions as a fallback
 * (reliable, already shipped), and this adds the full-screen voice
 * conversation on top, at the same scheduled times, read from the same
 * stored schedule (see NotificationStoreReader).
 *
 * Uses `setAlarmClock()`, not `setExactAndAllowWhileIdle()`: besides being
 * Doze-exempt, it's one of Android's documented background-activity-start
 * exemptions, which is how ReminderAlarmReceiver is allowed to open
 * ReminderActivity full-screen even with the app not in the foreground.
 */
object ReminderAlarmScheduler {
    private const val PREFS_NAME = "smriti_scheduled_alarms"
    private const val KEY_IDS = "ids"

    fun rescheduleAll(context: Context) {
        val items = NotificationStoreReader.readPendingReminders(context)
        val newIds = items.map { it.notificationId }.toSet()
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val oldIds = prefs.getStringSet(KEY_IDS, emptySet())?.mapNotNull { it.toIntOrNull() }?.toSet() ?: emptySet()
        for (staleId in oldIds - newIds) cancel(context, staleId)
        for (item in items) scheduleOne(context, item)
        prefs.edit().putStringSet(KEY_IDS, newIds.map { it.toString() }.toSet()).apply()
    }

    fun scheduleOne(context: Context, item: ReminderItem) {
        val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val operationIntent = Intent(context, ReminderAlarmReceiver::class.java).apply {
            action = ACTION_FIRE
            putExtras(ReminderItem.toBundle(item))
        }
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0)
        val operationPendingIntent = PendingIntent.getBroadcast(context, item.notificationId, operationIntent, flags)
        val showIntent = Intent(context, MainActivity::class.java)
        val showPendingIntent = PendingIntent.getActivity(
            context, item.notificationId, showIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_IMMUTABLE else 0)
        )
        alarmManager.setAlarmClock(AlarmManager.AlarmClockInfo(item.atMillis, showPendingIntent), operationPendingIntent)
    }

    /** Re-schedules the same notification id ~10 minutes later ("Baad mein"), matching nativeReminders.ts's own snooze. */
    fun scheduleSnooze(context: Context, item: ReminderItem, atMillis: Long) {
        scheduleOne(context, item.copy(atMillis = atMillis))
    }

    fun cancel(context: Context, notificationId: Int) {
        val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val intent = Intent(context, ReminderAlarmReceiver::class.java).apply { action = ACTION_FIRE }
        val flags = PendingIntent.FLAG_NO_CREATE or
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0)
        val pendingIntent = PendingIntent.getBroadcast(context, notificationId, intent, flags)
        if (pendingIntent != null) {
            alarmManager.cancel(pendingIntent)
            pendingIntent.cancel()
        }
    }

    const val ACTION_FIRE = "org.smritisaathi.app.action.REMINDER_ALARM_FIRE"
}
