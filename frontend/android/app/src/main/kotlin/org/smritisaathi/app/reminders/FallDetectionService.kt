package org.smritisaathi.app.reminders

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import kotlin.math.sqrt

/**
 * Off by default (see FallDetectionSettingsActivity). A foreground service
 * (type "health") so it survives in the background the way the reminder
 * alarms don't need to — this one must be continuously watching, not woken
 * at a scheduled time.
 *
 * State machine on the accelerometer's magnitude in g (1g at rest):
 *   IDLE -> free-fall (<0.5g) -> impact (>2.5g) within 1s -> mostly still
 *   for 10s -> alert. A big motion during the "mostly still" window (the
 *   elder got up and is walking normally) aborts back to IDLE instead of
 *   alerting — the stillness is what distinguishes "fell and is down" from
 *   "dropped the phone but is fine".
 */
class FallDetectionService : Service(), SensorEventListener {
    private lateinit var sensorManager: SensorManager
    private var phase = Phase.IDLE
    private var freefallAtMillis = 0L
    private var impactAtMillis = 0L
    private var alertCooldownUntilMillis = 0L

    override fun onCreate() {
        super.onCreate()
        sensorManager = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)?.let {
            sensorManager.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(FOREGROUND_NOTIFICATION_ID, buildForegroundNotification())
        // A START_STICKY restart (after the process was killed) must not revive
        // fall detection once the user has turned it off.
        if (!isEnabled(this) && intent?.getBooleanExtra(EXTRA_TEST_TRIGGER, false) != true) {
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }
        // Debug-only manual trigger: a real fall (free-fall + impact + 10s stillness) can't
        // safely be tested by actually dropping the phone, so QA can fire the same alert path
        // this way instead. BuildConfig.DEBUG keeps it out of release builds entirely.
        if (org.smritisaathi.app.BuildConfig.DEBUG && intent?.getBooleanExtra(EXTRA_TEST_TRIGGER, false) == true) {
            triggerFallAlert()
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        sensorManager.unregisterListener(this)
        super.onDestroy()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onSensorChanged(event: SensorEvent) {
        val now = System.currentTimeMillis()
        if (now < alertCooldownUntilMillis) return
        val magnitudeG = sqrt(
            (event.values[0] * event.values[0] + event.values[1] * event.values[1] + event.values[2] * event.values[2]).toDouble()
        ) / SensorManager.GRAVITY_EARTH

        when (phase) {
            Phase.IDLE -> if (magnitudeG < FREE_FALL_THRESHOLD_G) {
                phase = Phase.FREE_FALL
                freefallAtMillis = now
            }
            Phase.FREE_FALL -> when {
                now - freefallAtMillis > FREE_FALL_WINDOW_MILLIS -> phase = Phase.IDLE
                magnitudeG > IMPACT_THRESHOLD_G -> {
                    phase = Phase.AWAITING_STILLNESS
                    impactAtMillis = now
                }
            }
            Phase.AWAITING_STILLNESS -> when {
                kotlin.math.abs(magnitudeG - 1.0) > STILLNESS_BAND_G -> phase = Phase.IDLE // moving normally again, false alarm
                now - impactAtMillis >= STILLNESS_WINDOW_MILLIS -> triggerFallAlert()
            }
        }
    }

    private fun triggerFallAlert() {
        phase = Phase.IDLE
        alertCooldownUntilMillis = System.currentTimeMillis() + ALERT_COOLDOWN_MILLIS

        val activityIntent = Intent(this, ReminderActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(ReminderActivity.EXTRA_FALL_MODE, true)
        }
        try {
            startActivity(activityIntent)
        } catch (e: Exception) {
            // Fall through to the full-screen-intent notification below.
        }
        postFullScreenNotification(activityIntent)
    }

    private fun postFullScreenNotification(activityIntent: Intent) {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(ALERT_CHANNEL_ID, "Fall alerts", NotificationManager.IMPORTANCE_HIGH).apply {
                    setSound(null, null)
                }
            )
        }
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) PendingIntent.FLAG_MUTABLE else 0)
        val pendingIntent = PendingIntent.getActivity(this, FALL_NOTIFICATION_ID, activityIntent, flags)
        val notification = NotificationCompat.Builder(this, ALERT_CHANNEL_ID)
            .setContentTitle("Smriti Saathi")
            .setContentText("Mummy, aap theek hain?")
            .setSmallIcon(applicationInfo.icon)
            .setColor(androidx.core.content.ContextCompat.getColor(this, org.smritisaathi.app.R.color.reminder_accent))
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setFullScreenIntent(pendingIntent, true)
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .build()
        manager.notify(FALL_NOTIFICATION_ID, notification)
    }

    private fun buildForegroundNotification(): android.app.Notification {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(SERVICE_CHANNEL_ID, "Fall detection", NotificationManager.IMPORTANCE_LOW)
            )
        }
        return NotificationCompat.Builder(this, SERVICE_CHANNEL_ID)
            .setContentTitle("Gir jaane ka pata lagaya ja raha hai")
            .setContentText("Fall detection is on")
            .setSmallIcon(applicationInfo.icon)
            .setColor(androidx.core.content.ContextCompat.getColor(this, org.smritisaathi.app.R.color.reminder_accent))
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private enum class Phase { IDLE, FREE_FALL, AWAITING_STILLNESS }

    companion object {
        private const val SERVICE_CHANNEL_ID = "smriti_fall_service"
        private const val ALERT_CHANNEL_ID = "smriti_fall_alert"
        private const val FOREGROUND_NOTIFICATION_ID = 777003
        const val FALL_NOTIFICATION_ID = 777002
        const val EXTRA_TEST_TRIGGER = "smriti.testTrigger"

        private const val FREE_FALL_THRESHOLD_G = 0.5
        private const val IMPACT_THRESHOLD_G = 2.5
        private const val FREE_FALL_WINDOW_MILLIS = 1000L
        private const val STILLNESS_WINDOW_MILLIS = 10_000L
        private const val STILLNESS_BAND_G = 0.3
        private const val ALERT_COOLDOWN_MILLIS = 60_000L

        private const val PREFS_NAME = "smriti_native_cache"
        private const val KEY_ENABLED = "fall_detection_enabled"

        fun isEnabled(context: Context): Boolean = prefs(context).getBoolean(KEY_ENABLED, false)

        fun setEnabled(context: Context, enabled: Boolean) {
            prefs(context).edit().putBoolean(KEY_ENABLED, enabled).apply()
            if (enabled) start(context) else context.stopService(Intent(context, FallDetectionService::class.java))
        }

        fun startIfEnabled(context: Context) {
            if (isEnabled(context)) start(context)
        }

        private fun start(context: Context) {
            val intent = Intent(context, FallDetectionService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent) else context.startService(intent)
        }

        private fun prefs(context: Context): SharedPreferences =
            context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    }
}
