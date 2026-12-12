package org.smritisaathi.app.reminders

import android.content.Context
import android.util.Log
import org.json.JSONObject
import org.smritisaathi.app.net.BackendClient

/**
 * Persists `/api/answers` posts that couldn't reach the server (phone
 * offline when a native reminder was answered), keyed by idempotency key so
 * a retry — including one that races the JS app's own answer, since both
 * ultimately hit the same idempotent endpoint — never double-counts a dose.
 * Drained by AnswerWorker once connectivity returns.
 */
object AnswerOutbox {
    private const val PREFS_NAME = "smriti_answer_outbox"
    private const val TAG = "SmritiAnswerOutbox"

    /** Tries to post immediately; queues for retry on any failure (offline or server error). */
    fun submit(context: Context, payload: JSONObject) {
        val idempotencyKey = payload.optString("idempotency_key")
        try {
            BackendClient.post(context, "/answers", payload)
        } catch (e: Exception) {
            Log.i(TAG, "Answer $idempotencyKey couldn't post now, queuing", e)
            enqueue(context, idempotencyKey, payload)
            AnswerWorker.scheduleFlush(context)
        }
    }

    fun enqueue(context: Context, idempotencyKey: String, payload: JSONObject) {
        if (idempotencyKey.isEmpty()) return
        prefs(context).edit().putString(idempotencyKey, payload.toString()).apply()
    }

    fun pending(context: Context): Map<String, JSONObject> =
        prefs(context).all.mapNotNull { (key, value) ->
            val json = (value as? String)?.let { runCatching { JSONObject(it) }.getOrNull() }
            if (json != null) key to json else null
        }.toMap()

    fun remove(context: Context, idempotencyKey: String) {
        prefs(context).edit().remove(idempotencyKey).apply()
    }

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
}
