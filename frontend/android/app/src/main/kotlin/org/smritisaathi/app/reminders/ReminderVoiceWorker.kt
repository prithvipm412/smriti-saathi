package org.smritisaathi.app.reminders

import android.content.Context
import androidx.work.*
import java.util.concurrent.TimeUnit

/**
 * Keeps [ReminderVoiceCache] current in the background: once at every
 * process start, and every 30 minutes, so a recording the family adds,
 * replaces or deletes reaches the phone ahead of the reminder even when the
 * app itself isn't opened. Playback never waits on this.
 */
class ReminderVoiceWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result =
        if (ReminderVoiceCache.prefetch(applicationContext) || runAttemptCount >= 5) Result.success() else Result.retry()

    companion object {
        private const val NOW = "smriti-voice-prefetch"
        private const val PERIODIC = "smriti-voice-prefetch-periodic"

        private fun connected() = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

        fun schedule(context: Context) {
            val workManager = WorkManager.getInstance(context)
            workManager.enqueueUniqueWork(
                NOW, ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<ReminderVoiceWorker>()
                    .setConstraints(connected())
                    .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, WorkRequest.MIN_BACKOFF_MILLIS, TimeUnit.MILLISECONDS)
                    .build()
            )
            workManager.enqueueUniquePeriodicWork(
                PERIODIC, ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<ReminderVoiceWorker>(30, TimeUnit.MINUTES).setConstraints(connected()).build()
            )
        }
    }
}
