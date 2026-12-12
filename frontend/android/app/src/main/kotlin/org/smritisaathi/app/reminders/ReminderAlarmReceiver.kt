package org.smritisaathi.app.reminders

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat

/**
 * Fires at the exact alarm time (see ReminderAlarmScheduler). Tries to open
 * ReminderActivity directly — allowed even from the background because the
 * alarm was scheduled with `setAlarmClock()` — and, belt-and-suspenders for
 * OEMs (Xiaomi/Vivo/Oppo/Realme) known to block that anyway, also posts a
 * high-priority notification with its own full-screen intent, which is a
 * separate, system-level exemption.
 */
class ReminderAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Log.i(TAG, "onReceive action=${intent.action}")
        if (intent.action != ReminderAlarmScheduler.ACTION_FIRE) return
        val item = ReminderItem.fromBundle(intent.extras)
        Log.i(TAG, "parsed item=$item")
        if (item == null) return
        ReminderAlarmScheduler.clearSnooze(context, item.notificationId)

        val activityIntent = Intent(context, ReminderActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtras(ReminderItem.toBundle(item))
        }
        try {
            context.startActivity(activityIntent)
            Log.i(TAG, "startActivity succeeded")
        } catch (e: Exception) {
            Log.w(TAG, "startActivity failed", e)
        }
        postFullScreenNotification(context, item, activityIntent)
    }

    private fun postFullScreenNotification(context: Context, item: ReminderItem, activityIntent: Intent) {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID, "Full-screen reminders", NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Opens the reminder screen over the lock screen"
                setSound(null, null) // AlarmAudioPlayer handles the voice; avoid doubling it up.
            }
            manager.createNotificationChannel(channel)
        }
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0)
        val fullScreenPendingIntent = PendingIntent.getActivity(
            context, FULLSCREEN_REQUEST_CODE_OFFSET + item.notificationId, activityIntent, flags
        )
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setContentTitle("Smriti Saathi")
            .setContentText(item.title)
            .setSmallIcon(resolveSmallIcon(context))
            .setColor(androidx.core.content.ContextCompat.getColor(context, org.smritisaathi.app.R.color.reminder_accent))
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setFullScreenIntent(fullScreenPendingIntent, true)
            .setContentIntent(fullScreenPendingIntent)
            .setAutoCancel(true)
            .build()
        manager.notify(FULLSCREEN_REQUEST_CODE_OFFSET + item.notificationId, notification)
    }

    private fun resolveSmallIcon(context: Context): Int {
        val resId = context.resources.getIdentifier("ic_stat_smriti", "drawable", context.packageName)
        return if (resId != 0) resId else context.applicationInfo.icon
    }

    companion object {
        private const val TAG = "SmritiAlarmReceiver"
        private const val CHANNEL_ID = "smriti_alarm_fullscreen"
        // Keeps this notification's id distinct from Capacitor's own (same
        // notificationId) system-tray notification for the same reminder, so
        // both can coexist — the plain one stays as a manual fallback.
        // Internal (not private): ReminderActivity dismisses this same
        // notification id once the reminder is answered.
        const val FULLSCREEN_REQUEST_CODE_OFFSET = 1_000_000
    }
}
