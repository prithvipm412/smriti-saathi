package org.smritisaathi.app

import android.app.Application

/**
 * Entry point for the native reminder pipeline (full-screen alarms, offline
 * answer outbox, fall detection) that runs alongside — not instead of — the
 * Capacitor/JS app. Filled in as those pieces are added.
 */
class SmritiApplication : Application() {
    override fun onCreate() {
        super.onCreate()
    }
}
