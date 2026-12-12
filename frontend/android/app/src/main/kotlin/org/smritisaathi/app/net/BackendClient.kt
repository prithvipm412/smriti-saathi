package org.smritisaathi.app.net

import android.content.Context
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Talks to the same backend the JS app does, independent of whether the
 * WebView/JS is running — needed so a reminder answered from the native
 * full-screen UI (app backgrounded, or even killed) still reaches the
 * server. Reads the server URL and device token from the same storage the
 * JS app writes to (`@capacitor/preferences`, SharedPreferences file
 * "CapacitorStorage", keys "server-url" / "device-token" — see
 * frontend/src/lib/connection.ts), rather than needing its own separate
 * pairing flow. OkHttp honours the app's network_security_config
 * automatically (same debug-only cert trust as the WebView), so this works
 * against the local self-signed dev backend too.
 */
object BackendClient {
    private const val PREFS_NAME = "CapacitorStorage"
    private val JSON = "application/json; charset=utf-8".toMediaType()

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    data class Credentials(val serverUrl: String, val deviceToken: String)

    /** Null if the phone hasn't been paired yet (nothing to talk to). */
    fun credentials(context: Context): Credentials? {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val serverUrl = prefs.getString("server-url", null)?.trimEnd('/') ?: return null
        val deviceToken = prefs.getString("device-token", null) ?: return null
        if (serverUrl.isEmpty() || deviceToken.isEmpty()) return null
        return Credentials(serverUrl, deviceToken)
    }

    @Throws(Exception::class)
    fun get(context: Context, path: String): JSONObject {
        val creds = credentials(context) ?: throw IllegalStateException("Not paired")
        val request = Request.Builder()
            .url("${creds.serverUrl}/api$path")
            .header("Authorization", "Bearer ${creds.deviceToken}")
            .header("X-Device-Token", creds.deviceToken)
            .get()
            .build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw java.io.IOException("GET $path -> ${response.code}: $body")
            return if (body.isEmpty()) JSONObject() else JSONObject(body)
        }
    }

    @Throws(Exception::class)
    fun post(context: Context, path: String, body: JSONObject): JSONObject {
        val creds = credentials(context) ?: throw IllegalStateException("Not paired")
        val request = Request.Builder()
            .url("${creds.serverUrl}/api$path")
            .header("Authorization", "Bearer ${creds.deviceToken}")
            .header("X-Device-Token", creds.deviceToken)
            .post(body.toString().toRequestBody(JSON))
            .build()
        client.newCall(request).execute().use { response ->
            val responseBody = response.body?.string().orEmpty()
            if (!response.isSuccessful) throw java.io.IOException("POST $path -> ${response.code}: $responseBody")
            return if (responseBody.isEmpty()) JSONObject() else JSONObject(responseBody)
        }
    }
}
