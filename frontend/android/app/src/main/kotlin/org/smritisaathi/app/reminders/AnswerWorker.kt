package org.smritisaathi.app.reminders

import android.content.Context
import androidx.work.*
import org.smritisaathi.app.net.BackendClient
import java.util.concurrent.TimeUnit

/** Drains AnswerOutbox once the phone has connectivity again. */
class AnswerWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val pending = AnswerOutbox.pending(applicationContext)
        if (pending.isEmpty()) return Result.success()
        var anyFailed = false
        for ((idempotencyKey, payload) in pending) {
            try {
                BackendClient.post(applicationContext, "/answers", payload)
                AnswerOutbox.remove(applicationContext, idempotencyKey)
            } catch (e: Exception) {
                anyFailed = true
            }
        }
        return if (anyFailed) Result.retry() else Result.success()
    }

    companion object {
        private const val WORK_NAME = "smriti-answer-flush"

        fun scheduleFlush(context: Context) {
            val request = OneTimeWorkRequestBuilder<AnswerWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, WorkRequest.MIN_BACKOFF_MILLIS, TimeUnit.MILLISECONDS)
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(WORK_NAME, ExistingWorkPolicy.KEEP, request)
        }
    }
}
