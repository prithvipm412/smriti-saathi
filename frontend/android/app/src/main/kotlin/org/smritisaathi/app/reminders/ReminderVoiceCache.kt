package org.smritisaathi.app.reminders

import android.content.Context
import android.util.Log
import org.json.JSONArray
import org.smritisaathi.app.net.BackendClient
import java.io.File
import java.security.MessageDigest

/**
 * Family-recorded reminder voices, cached on the phone by `voice_version`
 * (see frontend/ANDROID_HANDOFF.md, "Family reminder voices"). This is the
 * native half of the same cache contract the JS app implements in
 * frontend/src/platform/reminderVoices.ts, sharing its files and index:
 *
 * - `files/reminder-voices/<sha256(scope)>/<version>.audio` (raw bytes) and
 *   `.mime` (UTF-8 MIME type), i.e. Capacitor's `Directory.Data`.
 * - Index: Capacitor Preferences (SharedPreferences "CapacitorStorage") key
 *   `reminder-voice-schedule:<scope>`, the JSON of `/api/schedule`'s `items`.
 * - `scope` = JS `encodeURIComponent(serverUrl + '|' + deviceToken)`.
 * - Marker: Preferences `reminder-voices-dir:reminder-voices/<sha256(scope)>`
 *   = "1" once the folder holds a clip (nativeVoiceStore.ts lists it only then).
 *
 * [cachedRecording] only ever reads local files, so a reminder is never held
 * up by the network. [prefetch] runs from [ReminderVoiceWorker] in the
 * background, so the cache keeps up with new, replaced and deleted
 * recordings even while the app's JS isn't running.
 */
object ReminderVoiceCache {
    private const val TAG = "SmritiVoiceCache"
    private const val PREFS_NAME = "CapacitorStorage"
    private const val ROOT = "reminder-voices"
    private const val MAX_BYTES = 4 * 1024 * 1024
    /** A file a concurrent JS sync just wrote may not be in our (older) index yet; leave it alone. */
    private const val CLEANUP_GRACE_MILLIS = 10 * 60 * 1000L
    private val VERSION = Regex("^[a-f0-9]{16}$")
    private val lock = Any()

    private data class Scope(val serverUrl: String, val deviceToken: String) {
        /** Exactly the string JS's `queueScope()` produces (before hashing). */
        val encoded = encodeURIComponent("$serverUrl|$deviceToken")
        val dirName = sha256Hex(encoded.toByteArray(Charsets.UTF_8))
        val indexKey = "reminder-voice-schedule:$encoded"
        val markerKey = "reminder-voices-dir:$ROOT/$dirName"
    }

    private fun scope(context: Context): Scope? {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        // Raw stored values, untrimmed: they must hash exactly as JS hashes them.
        val serverUrl = prefs.getString("server-url", null).orEmpty()
        val deviceToken = prefs.getString("device-token", null).orEmpty()
        if (serverUrl.isEmpty() || deviceToken.isEmpty()) return null
        return Scope(serverUrl, deviceToken)
    }

    /** JS `queueScope()` for the paired account, or null when not paired. */
    fun encodedScope(context: Context): String? = scope(context)?.encoded

    private fun dir(context: Context, scope: Scope) = File(File(context.filesDir, ROOT), scope.dirName)

    /**
     * The verified local recording for this reminder, or null (no recording,
     * not downloaded yet, or corrupt), in which case the caller uses the
     * next option. Never touches the network.
     */
    fun cachedRecording(context: Context, kind: String, refId: Int): File? {
        return try {
            val scope = scope(context) ?: return null
            val raw = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).getString(scope.indexKey, null)
                ?: return null
            val items = JSONArray(raw)
            var version: String? = null
            for (i in 0 until items.length()) {
                val item = items.optJSONObject(i) ?: continue
                if (item.optString("kind") == kind && item.optInt("ref_id", -1) == refId) {
                    version = item.optString("voice_version").takeIf { !item.isNull("voice_version") }
                    break
                }
            }
            if (version == null || !VERSION.matches(version)) return null
            val file = File(dir(context, scope), "$version.audio")
            if (!file.isFile || file.length() == 0L || file.length() > MAX_BYTES) return null
            if (sha256Hex(file.readBytes()).take(16) != version) {
                Log.w(TAG, "Cached recording $version is corrupt; using built-in voice")
                return null
            }
            file
        } catch (e: Exception) {
            Log.w(TAG, "No usable family recording", e)
            null
        }
    }

    /**
     * Fetches `/api/schedule`, downloads any recording it references that
     * isn't cached yet, then updates the shared index and drops versions no
     * item references any more. Returns false if it should be retried.
     */
    fun prefetch(context: Context): Boolean = synchronized(lock) {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (prefs.getString("role", null) != "elder") return true
        val scope = scope(context) ?: return true
        val items = try {
            BackendClient.get(context, "/schedule").optJSONArray("items") ?: return false
        } catch (e: Exception) {
            Log.w(TAG, "Schedule fetch failed", e)
            return false
        }
        val dir = dir(context, scope)
        val wanted = mutableSetOf<String>()
        var ok = true
        for (i in 0 until items.length()) {
            val item = items.optJSONObject(i) ?: continue
            if (item.isNull("voice_url") || item.isNull("voice_version")) continue
            val url = item.optString("voice_url")
            val version = item.optString("voice_version")
            if (!VERSION.matches(version)) continue
            wanted += version
            if (File(dir, "$version.audio").isFile && File(dir, "$version.mime").isFile) continue
            try {
                download(context, dir, url, version)
                Log.i(TAG, "Cached family recording $version")
            } catch (e: Exception) {
                ok = false
                Log.w(TAG, "Recording $version download failed; built-in voice stays available", e)
            }
        }
        // Account changed or unpaired meanwhile: don't write anything under the old scope.
        if (scope(context) != scope) return true
        val editor = prefs.edit().putString(scope.indexKey, items.toString())
        // nativeVoiceStore.ts only lists the folder once this marker is "1" (it
        // avoids logged readdir errors); set it whenever the folder has clips,
        // so the JS app sees clips cached here instead of downloading them again.
        if (dir.listFiles().orEmpty().any { it.name.endsWith(".audio") }) editor.putString(scope.markerKey, "1")
        editor.apply()
        cleanup(dir, wanted)
        ok
    }

    private fun download(context: Context, dir: File, url: String, version: String) {
        val (bytes, mime) = BackendClient.getVoiceRecording(context, url, MAX_BYTES)
        val digest = sha256Hex(bytes).take(16)
        if (digest != version) throw IllegalStateException("Recording changed during download ($digest != $version)")
        dir.mkdirs()
        // .mime first, then .audio by atomic rename: readers never see a partial file.
        File(dir, "$version.mime").writeText(mime, Charsets.UTF_8)
        val tmp = File(dir, "$version.audio.tmp")
        tmp.writeBytes(bytes)
        if (!tmp.renameTo(File(dir, "$version.audio"))) {
            tmp.delete()
            throw IllegalStateException("Could not store recording $version")
        }
    }

    private fun cleanup(dir: File, wanted: Set<String>) {
        val cutoff = System.currentTimeMillis() - CLEANUP_GRACE_MILLIS
        for (file in dir.listFiles().orEmpty()) {
            val version = file.name.substringBefore('.')
            if (version in wanted || file.lastModified() > cutoff) continue
            if (file.delete()) Log.i(TAG, "Removed unreferenced ${file.name}")
        }
    }

    private fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    private const val UNRESERVED =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.!~*'()"

    /** JavaScript's `encodeURIComponent`, byte for byte (UTF-8, uppercase hex). */
    internal fun encodeURIComponent(value: String): String {
        val out = StringBuilder()
        for (b in value.toByteArray(Charsets.UTF_8)) {
            val c = b.toInt() and 0xff
            if (c < 0x80 && UNRESERVED.indexOf(c.toChar()) >= 0) out.append(c.toChar())
            else out.append('%').append("%02X".format(c))
        }
        return out.toString()
    }
}
