package org.smritisaathi.app.reminders

import android.content.Context

/**
 * Reads (never writes) the SharedPreferences file `@capacitor/local-notifications`
 * already persists every scheduled notification to
 * (`node_modules/@capacitor/local-notifications/android/.../NotificationStorage.kt`,
 * store id `NOTIFICATION_STORE`). This is how the native alarm pipeline learns
 * "the schedule the JS layer syncs" without a new JS bridge call — Mac B
 * doesn't own frontend/src, so nativeReminders.ts can't be changed to push
 * this data anywhere else.
 */
object NotificationStoreReader {
    private const val STORE_NAME = "NOTIFICATION_STORE"

    fun readPendingReminders(context: Context): List<ReminderItem> {
        val prefs = context.getSharedPreferences(STORE_NAME, Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        return prefs.all.values
            .mapNotNull { it as? String }
            .mapNotNull { ReminderItem.fromStoredJson(it) }
            .filter { it.atMillis > now }
    }
}
