package org.smritisaathi.app.net

import android.content.Context
import android.util.Log

/**
 * The elder's name/address-term/language aren't persisted to disk by the JS
 * app (only held in React state while a session is open) — see
 * frontend/src/pages/Elder.tsx. The native reminder pipeline needs
 * `address_term` to speak a natural "Mummy, ..." line even when the app
 * hasn't been opened in a while, so it fetches and caches `/api/elder`
 * itself, independent of the WebView.
 */
object ElderProfileCache {
    private const val PREFS_NAME = "smriti_native_cache"
    private const val TAG = "SmritiElderProfile"

    data class Profile(val name: String, val addressTerm: String, val language: String)

    fun cached(context: Context): Profile? {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val addressTerm = prefs.getString("address_term", null) ?: return null
        val name = prefs.getString("elder_name", "") ?: ""
        val language = prefs.getString("language", "hi-IN") ?: "hi-IN"
        return Profile(name, addressTerm, language)
    }

    /** Fetches `/api/elder` and refreshes the cache; falls back to the existing cache on failure. */
    fun refresh(context: Context): Profile? {
        return try {
            val json = BackendClient.get(context, "/elder")
            val profile = Profile(
                name = json.optString("name", ""),
                addressTerm = json.optString("address_term", "Aap"),
                language = json.optString("language", "hi-IN"),
            )
            context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit()
                .putString("elder_name", profile.name)
                .putString("address_term", profile.addressTerm)
                .putString("language", profile.language)
                .apply()
            profile
        } catch (e: Exception) {
            Log.w(TAG, "Could not refresh elder profile, using cache if any", e)
            cached(context)
        }
    }
}
