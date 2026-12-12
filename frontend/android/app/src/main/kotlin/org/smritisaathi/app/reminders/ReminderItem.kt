package org.smritisaathi.app.reminders

import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * One dose or check-in, as synced by the JS layer (`nativeReminders.ts`) via
 * `@capacitor/local-notifications`. Mirrors `ScheduleItem` in
 * `frontend/src/platform/types.ts`, read back out of the same storage that
 * plugin already persists, rather than through a new JS bridge call (Mac B
 * doesn't own `frontend/src`).
 */
data class ReminderItem(
    val notificationId: Int,
    val itemId: String,
    val kind: String, // "dose" | "checkin"
    val refId: Int,
    val title: String,
    val atMillis: Long,
) {
    val isDose get() = kind == "dose"

    companion object {
        private const val AT_FORMAT = "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'"

        /** Parses one stored Capacitor LocalNotification JSON blob, or null if it isn't one of ours. */
        fun fromStoredJson(raw: String): ReminderItem? {
        return try {
            val json = JSONObject(raw)
            if (json.optString("channelId") != "smriti_reminders") return null
            if (json.optBoolean("cancelled", false)) return null
            val extra = json.optJSONObject("extra") ?: return null
            if (!extra.optBoolean("smriti", false)) return null
            val item = extra.optJSONObject("item") ?: return null
            val schedule = json.optJSONObject("schedule") ?: return null
            val at = schedule.optString("at").takeIf { it.isNotEmpty() } ?: return null
            val sdf = SimpleDateFormat(AT_FORMAT, Locale.US)
            sdf.timeZone = TimeZone.getTimeZone("UTC")
            val atMillis = sdf.parse(at)?.time ?: return null
            ReminderItem(
                notificationId = json.optInt("id", -1).takeIf { it != -1 } ?: return null,
                itemId = item.optString("id"),
                kind = item.optString("kind"),
                refId = item.optInt("ref_id", -1).takeIf { it != -1 } ?: return null,
                title = item.optString("title"),
                atMillis = atMillis,
            )
        } catch (e: Exception) {
            null
        }
        }

        /** Builds the extras bundle for the alarm/receiver Intent from an item. */
        fun toBundle(item: ReminderItem) = android.os.Bundle().apply {
            putInt(EXTRA_NOTIFICATION_ID, item.notificationId)
            putString(EXTRA_ITEM_ID, item.itemId)
            putString(EXTRA_KIND, item.kind)
            putInt(EXTRA_REF_ID, item.refId)
            putString(EXTRA_TITLE, item.title)
            putLong(EXTRA_AT_MILLIS, item.atMillis)
        }

        fun fromBundle(extras: android.os.Bundle?): ReminderItem? {
            extras ?: return null
            if (!extras.containsKey(EXTRA_NOTIFICATION_ID)) return null
            return ReminderItem(
                notificationId = extras.getInt(EXTRA_NOTIFICATION_ID),
                itemId = extras.getString(EXTRA_ITEM_ID) ?: return null,
                kind = extras.getString(EXTRA_KIND) ?: return null,
                refId = extras.getInt(EXTRA_REF_ID),
                title = extras.getString(EXTRA_TITLE) ?: "",
                atMillis = extras.getLong(EXTRA_AT_MILLIS),
            )
        }

        const val EXTRA_NOTIFICATION_ID = "smriti.notificationId"
        const val EXTRA_ITEM_ID = "smriti.itemId"
        const val EXTRA_KIND = "smriti.kind"
        const val EXTRA_REF_ID = "smriti.refId"
        const val EXTRA_TITLE = "smriti.title"
        const val EXTRA_AT_MILLIS = "smriti.atMillis"
    }
}

fun nowFormatted(): String {
    val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US)
    sdf.timeZone = TimeZone.getTimeZone("UTC")
    return sdf.format(Date())
}
