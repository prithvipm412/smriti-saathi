package org.smritisaathi.app.reminders

import android.app.NotificationManager
import android.content.Context
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.WindowManager
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONArray
import org.json.JSONObject
import org.smritisaathi.app.R
import org.smritisaathi.app.net.BackendClient
import org.smritisaathi.app.net.ElderProfileCache
import java.util.UUID
import java.util.concurrent.Executors

/**
 * The full-screen voice-conversation reminder: opened by ReminderAlarmReceiver
 * (dose/check-in alarms) over the lock screen, independent of whether the
 * WebView/JS app is running. Speaks the reminder on the alarm stream, listens
 * automatically, and posts the outcome straight to the backend. "Le li ✅" /
 * "Baad mein ⏰" stay on screen the whole time as a manual fallback.
 */
class ReminderActivity : AppCompatActivity() {
    private var item: ReminderItem? = null
    private var isFallMode = false
    private lateinit var messageView: TextView
    private lateinit var statusView: TextView
    private lateinit var speech: NativeSpeech

    private val mainHandler = Handler(Looper.getMainLooper())
    private val io = Executors.newSingleThreadExecutor()
    private var hasRepeated = false
    /** Family recording for this reminder, if already cached locally (never fetched now). */
    private var familyRecording: java.io.File? = null
    private var prompt = ""
    private var finished = false
    private val startedAt = System.currentTimeMillis()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        showOverLockScreen()
        setContentView(R.layout.activity_reminder)
        speech = NativeSpeech(this)
        messageView = findViewById(R.id.reminderMessage)
        statusView = findViewById(R.id.reminderStatus)

        isFallMode = intent.getBooleanExtra(EXTRA_FALL_MODE, false)
        if (isFallMode) {
            startFallFlow()
            return
        }

        val parsed = ReminderItem.fromBundle(intent.extras)
        if (parsed == null) { finish(); return }
        item = parsed

        findViewById<Button>(R.id.confirmButton).setOnClickListener {
            finishWithManualAnswer(state = "confirmed", value = "yes", label = "Le liya! ✅")
        }
        findViewById<Button>(R.id.snoozeButton).setOnClickListener { finishWithSnooze() }

        val addressTerm = ElderProfileCache.cached(this)?.addressTerm ?: "Mummy"
        prompt = promptText(addressTerm)
        messageView.text = prompt
        statusView.text = STATUS_LISTENING
        familyRecording = ReminderVoiceCache.cachedRecording(this, parsed.kind, parsed.refId)
        android.util.Log.i(TAG, "reminder ${parsed.kind}:${parsed.refId} familyRecording=${familyRecording != null}")

        postHeard()
        speakAndListen(prompt)
    }

    // --- Fall-detection mode (Part 3): no ReminderItem, no dose/check-in
    // answer posting — only ever ends in "the elder is fine, close quietly"
    // or a POST /api/distress with source: "fall". ---

    private fun startFallFlow() {
        findViewById<Button>(R.id.snoozeButton).visibility = android.view.View.GONE
        val confirmButton = findViewById<Button>(R.id.confirmButton)
        confirmButton.text = "Main theek hoon ✅"
        confirmButton.setOnClickListener { finishFallOk() }

        val addressTerm = ElderProfileCache.cached(this)?.addressTerm ?: "Mummy"
        val prompt = "$addressTerm, aap theek hain? \"Theek hoon\" boliye."
        messageView.text = prompt
        statusView.text = STATUS_LISTENING

        val deadline = System.currentTimeMillis() + FALL_RESPONSE_WINDOW_MILLIS
        mainHandler.postDelayed({ if (!finished) finishFallTimeout() }, FALL_RESPONSE_WINDOW_MILLIS)
        AlarmAudioPlayer.speak(this, prompt) {
            if (finished) return@speak
            listenForFallResponse(deadline)
        }
    }

    private fun listenForFallResponse(deadline: Long) {
        if (finished) return
        statusView.text = STATUS_LISTENING
        speech.listen { alternatives ->
            if (finished) return@listen
            val text = alternatives.firstOrNull()?.text
            when {
                text == null -> if (System.currentTimeMillis() < deadline) listenForFallResponse(deadline) else finishFallTimeout()
                HindiKeywords.isDistress(text) -> finishFallDistress(text)
                HindiKeywords.isYes(text) -> finishFallOk()
                System.currentTimeMillis() < deadline -> listenForFallResponse(deadline)
                else -> finishFallTimeout()
            }
        }
    }

    private fun finishFallOk() {
        if (finished) return
        finished = true
        speech.cancel()
        dismissFallNotification()
        statusView.text = ""
        messageView.text = "Theek hai! 😊"
        mainHandler.postDelayed({ finish() }, 2000)
    }

    private fun finishFallDistress(transcript: String?) {
        if (finished) return
        postDistress(transcript)
        finished = true
        speech.cancel()
        dismissFallNotification()
        statusView.text = ""
        messageView.text = "Parivaar ko bata diya gaya hai 🚨 / Family alerted"
        mainHandler.postDelayed({ finish() }, 2500)
    }

    private fun finishFallTimeout() {
        if (finished) return
        postDistress(null)
        finished = true
        speech.cancel()
        AlarmAudioPlayer.stop()
        dismissFallNotification()
        statusView.text = ""
        messageView.text = "Parivaar ko bata diya gaya hai 🚨 / Family alerted"
        mainHandler.postDelayed({ finish() }, 2500)
    }

    private fun postDistress(transcript: String?) {
        io.execute {
            try {
                val body = JSONObject().apply {
                    put("transcript", transcript)
                    put("uttered_at", nowFormatted())
                    put("source", "fall")
                }
                val response = BackendClient.post(applicationContext, "/distress", body)
                android.util.Log.i(TAG, "distress posted, response=$response")
            } catch (e: Exception) {
                // No offline queue for distress (time-critical, and unlike /api/answers
                // it isn't idempotent-by-design the same way) — best-effort only.
                android.util.Log.w(TAG, "distress POST failed", e)
            }
        }
    }

    private fun dismissFallNotification() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.cancel(FallDetectionService.FALL_NOTIFICATION_ID)
    }

    private fun showOverLockScreen() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(
                WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or
                    WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON or
                    WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD
            )
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun promptKind() = if (item!!.isDose) "dose" else "checkin_ate"

    private fun promptText(addressTerm: String): String =
        if (item!!.isDose) "$addressTerm, ${item!!.title} ka samay ho gaya hai. Le lijiye aur haan boliye."
        else "$addressTerm, kya sab theek hai? Haan ya na boliye."

    private fun postHeard() {
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload("heard", null, null, null)) }
    }

    private fun answerPayload(state: String, value: String?, transcript: String?, latencyMs: Long?) =
        JSONObject().apply {
            put("idempotency_key", UUID.randomUUID().toString())
            put("prompt", promptKind())
            put("ref_id", item!!.refId)
            put("state", state)
            put("value", value)
            put("transcript", transcript)
            put("latency_ms", latencyMs)
            put("answered_at", nowFormatted())
        }

    private fun speakAndListen(text: String) {
        // The family recording stands in for the reminder prompt only, not for
        // other lines the server asks us to say.
        val recording = if (text == prompt) familyRecording else null
        AlarmAudioPlayer.speak(this, text, recording) {
            if (finished) return@speak
            statusView.text = STATUS_LISTENING
            speech.listen { alternatives -> onHeard(alternatives) }
        }
    }

    private fun onHeard(alternatives: List<RecognizedAlternative>) {
        if (finished) return
        if (alternatives.isEmpty()) {
            retryOrClose()
            return
        }
        io.execute { interpretAndAct(alternatives) }
    }

    private fun interpretAndAct(alternatives: List<RecognizedAlternative>) {
        val latencyMs = System.currentTimeMillis() - startedAt
        val topText = alternatives.first().text
        val body = JSONObject().apply {
            put("alternatives", JSONArray().apply {
                alternatives.forEach { put(JSONObject().apply { put("text", it.text); put("confidence", it.confidence) }) }
            })
            put("expected", "yes_no")
            put("context", JSONObject().apply { put("prompt", promptKind()); put("ref_id", item!!.refId) })
        }
        val response = try {
            BackendClient.post(applicationContext, "/interpret", body)
        } catch (e: Exception) {
            null
        }
        if (response == null) {
            mainHandler.post { actOnLocalFallback(topText, latencyMs) }
        } else {
            val intentValue = response.optString("intent")
            val say = response.optString("say", "")
            mainHandler.post { actOnIntent(intentValue, say, topText, latencyMs) }
        }
    }

    private fun actOnIntent(intentValue: String, say: String, transcript: String, latencyMs: Long) {
        when (intentValue) {
            "yes" -> finishAsConfirmed(transcript, latencyMs)
            "no" -> finishAsDeclined(transcript, latencyMs)
            "distress" -> finishAsDistress(transcript, latencyMs)
            "repeat" -> if (say.isNotEmpty()) {
                statusView.text = say
                speakAndListen(say)
            } else retryOrClose()
            else -> retryOrClose() // unclear, off_topic, pause
        }
    }

    private fun actOnLocalFallback(transcript: String, latencyMs: Long) {
        when {
            HindiKeywords.isDistress(transcript) -> finishAsDistress(transcript, latencyMs)
            HindiKeywords.isYes(transcript) -> finishAsConfirmed(transcript, latencyMs)
            HindiKeywords.isNo(transcript) -> finishAsDeclined(transcript, latencyMs)
            else -> retryOrClose()
        }
    }

    private fun retryOrClose() {
        if (!hasRepeated) {
            hasRepeated = true
            statusView.text = "Dobara bol rahe hain... / Repeating once"
            speakAndListen(prompt)
        } else {
            closeQuietly()
        }
    }

    private fun finishAsConfirmed(transcript: String?, latencyMs: Long?) {
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload("confirmed", "yes", transcript, latencyMs)) }
        showOutcomeAndClose("Le liya! ✅ / Confirmed")
    }

    private fun finishAsDeclined(transcript: String?, latencyMs: Long?) {
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload("declined", "no", transcript, latencyMs)) }
        showOutcomeAndClose("Thik hai / Noted")
    }

    private fun finishAsDistress(transcript: String?, latencyMs: Long?) {
        // The server already raises the alert itself when /api/interpret classifies
        // distress (API_CONTRACT.md); this just closes out the dose/check-in entry
        // instead of leaving it stuck on "heard".
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload("unclear", null, transcript, latencyMs)) }
        showOutcomeAndClose("Parivaar ko bata diya gaya hai 🚨 / Family alerted")
    }

    private fun finishWithManualAnswer(state: String, value: String, label: String) {
        if (finished) return
        speech.cancel()
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload(state, value, null, null)) }
        showOutcomeAndClose(label)
    }

    private fun finishWithSnooze() {
        if (finished) return
        speech.cancel()
        AlarmAudioPlayer.stop()
        io.execute { AnswerOutbox.submit(applicationContext, answerPayload("snoozed", "no", null, null)) }
        ReminderAlarmScheduler.scheduleSnooze(this, item!!, System.currentTimeMillis() + SNOOZE_MILLIS)
        showOutcomeAndClose("Baad mein yaad dilayenge ⏰")
    }

    private fun showOutcomeAndClose(text: String) {
        finished = true
        speech.cancel()
        AlarmAudioPlayer.stop()
        dismissNotifications()
        statusView.text = ""
        messageView.text = text
        mainHandler.postDelayed({ finish() }, 2500)
    }

    private fun closeQuietly() {
        finished = true
        speech.cancel()
        AlarmAudioPlayer.stop()
        dismissNotifications()
        finish()
    }

    private fun dismissNotifications() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.cancel(item!!.notificationId)
        manager.cancel(ReminderAlarmReceiver.FULLSCREEN_REQUEST_CODE_OFFSET + item!!.notificationId)
    }

    override fun onDestroy() {
        speech.cancel()
        AlarmAudioPlayer.stop()
        io.shutdown()
        super.onDestroy()
    }

    companion object {
        private const val SNOOZE_MILLIS = 10 * 60 * 1000L
        private const val STATUS_LISTENING = "सुन रहे हैं... / Listening"
        private const val FALL_RESPONSE_WINDOW_MILLIS = 30_000L
        const val EXTRA_FALL_MODE = "smriti.fallMode"
        private const val TAG = "ReminderActivity"
    }
}
