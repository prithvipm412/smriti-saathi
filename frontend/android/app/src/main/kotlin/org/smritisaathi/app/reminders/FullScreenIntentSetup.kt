package org.smritisaathi.app.reminders

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

/**
 * Android 14 (API 34) added a separate, revocable permission for showing a
 * full-screen notification over the lock screen — without it, reminders
 * still ring (alarm-stream audio, system notification) but ReminderActivity
 * won't force itself over a locked screen. Nudges the family to turn it on,
 * once, via a plain notification that deep-links straight to the right
 * settings screen. The same screen is reachable anytime after via the
 * "Full-screen alerts" launcher shortcut (res/xml/shortcuts.xml).
 */
object FullScreenIntentSetup {
    private const val CHANNEL_ID = "smriti_setup"
    private const val NOTIFICATION_ID = 777001
    private const val PREFS_NAME = "smriti_native_cache"
    private const val KEY_NUDGE_SHOWN = "fullscreen_intent_nudge_shown"

    fun nudgeIfNeeded(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.UPSIDE_DOWN_CAKE) return
        if (NotificationManagerCompat.from(context).canUseFullScreenIntent()) return
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (prefs.getBoolean(KEY_NUDGE_SHOWN, false)) return
        prefs.edit().putBoolean(KEY_NUDGE_SHOWN, true).apply()

        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val channel = NotificationChannel(CHANNEL_ID, "Setup", NotificationManager.IMPORTANCE_DEFAULT)
        manager.createNotificationChannel(channel)

        val settingsIntent = Intent("android.settings.MANAGE_APP_USE_FULL_SCREEN_INTENT")
            .setData(Uri.parse("package:${context.packageName}"))
        val pendingIntent = PendingIntent.getActivity(
            context, NOTIFICATION_ID, settingsIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(context.applicationInfo.icon)
            .setColor(androidx.core.content.ContextCompat.getColor(context, org.smritisaathi.app.R.color.reminder_accent))
            .setContentTitle("Reminder screen ke liye ek step baaki")
            .setContentText("Full-screen par dikhne ke liye yahan tap karein / Tap to allow full-screen reminders")
            .setStyle(NotificationCompat.BigTextStyle().bigText(
                "Taaki reminder lock screen ke upar dikh sake, Smriti Saathi ko full-screen alerts ki anumati dein."
            ))
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .build()
        manager.notify(NOTIFICATION_ID, notification)
    }
}
