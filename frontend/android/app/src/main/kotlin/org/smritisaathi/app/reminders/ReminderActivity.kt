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
        // One conversation at a time: stop the JS app's own copy of this reminder.
        org.smritisaathi.app.MainActivity.finishIfRunning()
        speech = NativeSpeech(this)
        registerDebugSpeechHook()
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
        forgetJsConversation()

        findViewById<Button>(R.id.confirmButton).setOnClickListener {
            finishWithManualAnswer(state = "confirmed", value = "yes", label = "Le liya! ✅")
        }
        findViewById<Button>(R.id.snoozeButton).setOnClickListener { finishWithSnooze() }

        val addressTerm = ElderProfileCache.cached(this)?.addressTerm ?: "Mummy"
        if (!parsed.isDose) {
            familyRecording = ReminderVoiceCache.cachedRecording(this, parsed.kind, parsed.refId)
            android.util.Log.i(TAG, "reminder ${parsed.kind}:${parsed.refId} familyRecording=${familyRecording != null}")
            postHeard()
            startCheckin(addressTerm)
            return
        }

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

    private fun answerPayload(state: String, value: String?, transcript: String?, latencyMs: Long?, prompt: String = promptKind()) =
        JSONObject().apply {
            put("idempotency_key", UUID.randomUUID().toString())
            put("prompt", prompt)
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
            android.util.Log.i(TAG, "dose listening repeated=$hasRepeated")
            speech.listen { alternatives -> onHeard(alternatives) }
        }
    }

    private fun onHeard(alternatives: List<RecognizedAlternative>) {
        if (finished) return
        android.util.Log.i(TAG, "dose heard ${alternatives.size} alternatives")
        if (org.smritisaathi.app.BuildConfig.DEBUG) android.util.Log.d(TAG, "heard: ${alternatives.firstOrNull()?.text}")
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
        if (org.smritisaathi.app.BuildConfig.DEBUG) android.util.Log.d(TAG, "dose interpret -> $intentValue")
        // The server reads "baad mein" as "no", which would count as a refused
        // dose; for a dose it means "remind me later", same as the button.
        if (intentValue != "distress" && HindiKeywords.isSnooze(transcript)) { finishWithSnooze(); return }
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
            HindiKeywords.isSnooze(transcript) -> finishWithSnooze()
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

    // --- Check-in (bug #5): the same three questions as Elder.tsx runCheckin
    // (checkin_ate -> checkin_mood -> checkin_help), same Hindi lines, so the
    // bundled Sarvam clips play. Every answer goes through AnswerOutbox.
    // Speech and listening are strictly serialized: each step bumps [step],
    // and any speech/recognizer/interpret callback from an older step is
    // dropped. /api/interpret checks distress first at every question. ---

    private data class Question(val prompt: String, val text: String, val reprompt: String, val expected: String)

    private var questions: List<Question> = emptyList()
    private var questionIndex = 0
    private var questionAttempt = 0
    private var questionAllowRepeat = true
    private var questionStartedAt = 0L
    private var step = 0

    private fun startCheckin(addressTerm: String) {
        val hi = ADDRESS_TERM_HI[addressTerm] ?: addressTerm
        questions = listOf(
            Question("checkin_ate", "नमस्ते $hi, आपने खाना खा लिया?", "खाना खा लिया? हाँ या नहीं?", "yes_no"),
            Question("checkin_mood", "आज मन कैसा है?", "आज मन अच्छा, ठीक या उदास है?", "mood"),
            Question("checkin_help", "कुछ मदद चाहिए?", "कुछ मदद चाहिए? हाँ या नहीं?", "yes_no"),
        )
        askQuestion(0)
    }

    private fun askQuestion(index: Int) {
        if (finished) return
        questionIndex = index
        questionAttempt = 0
        questionAllowRepeat = true
        val q = questions[index]
        messageView.text = q.text
        showCheckinButtons(q, allowSnooze = index == 0)
        // The family recording stands in for the first question only, like the JS app.
        speakThenListen(q.text, if (index == 0) familyRecording else null)
    }

    private fun speakThenListen(text: String, recording: java.io.File? = null) {
        val token = ++step
        speech.cancel()
        statusView.text = ""
        AlarmAudioPlayer.speak(this, text, recording) {
            if (finished || token != step) return@speak
            statusView.text = STATUS_LISTENING
            android.util.Log.i(TAG, "checkin listening q=${questions[questionIndex].prompt} attempt=$questionAttempt")
            questionStartedAt = System.currentTimeMillis()
            speech.listen { alternatives -> if (!finished && token == step) onCheckinHeard(token, alternatives) }
        }
    }

    private fun onCheckinHeard(token: Int, alternatives: List<RecognizedAlternative>) {
        android.util.Log.i(TAG, "checkin heard ${alternatives.size} alternatives")
        if (org.smritisaathi.app.BuildConfig.DEBUG) android.util.Log.d(TAG, "heard: ${alternatives.firstOrNull()?.text}")
        if (alternatives.isEmpty()) { checkinRetryOrClose(); return }
        val q = questions[questionIndex]
        val transcript = alternatives.first().text
        val latencyMs = System.currentTimeMillis() - questionStartedAt
        statusView.text = ""
        io.execute {
            val body = JSONObject().apply {
                put("alternatives", JSONArray().apply {
                    alternatives.forEach { put(JSONObject().apply { put("text", it.text); put("confidence", it.confidence) }) }
                })
                put("expected", q.expected)
                put("context", JSONObject().apply { put("prompt", q.prompt); put("ref_id", item!!.refId) })
            }
            val response = try { BackendClient.post(applicationContext, "/interpret", body) } catch (e: Exception) { null }
            if (org.smritisaathi.app.BuildConfig.DEBUG) android.util.Log.d(TAG, "interpret q=${q.prompt} -> ${response?.optString("intent")}/${response?.optString("value")}")
            mainHandler.post {
                if (finished || token != step) return@post
                if (response == null) checkinLocalFallback(q, transcript, latencyMs)
                else checkinAct(q, response, transcript, latencyMs)
            }
        }
    }

    private fun checkinAct(q: Question, response: JSONObject, transcript: String, latencyMs: Long) {
        val intentValue = response.optString("intent")
        val flags = response.optJSONArray("flags")?.toString().orEmpty()
        when {
            q.prompt == "checkin_help" && HindiKeywords.isPlainHelpRequest(transcript) ->
                answerAndContinue(q, "confirmed", "yes", transcript, latencyMs)
            intentValue == "distress" || flags.contains("\"distress\"") -> {
                // The server already raised the alert when it classified distress.
                submitCheckin(q, "unclear", "distress", transcript, latencyMs)
                finishCheckinDistress()
            }
            intentValue == "pause" || flags.contains("\"pause\"") -> {
                submitCheckin(q, "unclear", "pause", transcript, latencyMs)
                io.execute {
                    try { BackendClient.post(applicationContext, "/elder/pause", JSONObject().put("paused", true).put("by", "elder")) }
                    catch (e: Exception) { android.util.Log.w(TAG, "pause POST failed", e) }
                }
                finishCheckinSpeaking("ठीक है, मैं चुप हूँ। जब चाहें बटन दबाइए।", "Theek hai ⏸")
            }
            intentValue == "repeat" && questionAllowRepeat -> {
                questionAllowRepeat = false
                val say = response.optString("say", "")
                if (say.isEmpty()) speakThenListen(q.text)
                else {
                    val token = ++step
                    statusView.text = say
                    AlarmAudioPlayer.speak(this, say) { if (!finished && token == step) speakThenListen(q.text) }
                }
            }
            q.expected == "yes_no" && (intentValue == "yes" || intentValue == "no") ->
                answerAndContinue(q, if (intentValue == "no") "declined" else "confirmed", intentValue, transcript, latencyMs)
            q.expected == "mood" && intentValue == "mood" ->
                answerAndContinue(q, "confirmed", response.optString("value", "okay"), transcript, latencyMs)
            else -> checkinRetryOrClose()
        }
    }

    /** /api/interpret unreachable (offline): small local word lists; distress still alerts. */
    private fun checkinLocalFallback(q: Question, transcript: String, latencyMs: Long) {
        val mood = HindiKeywords.mood(transcript)
        when {
            q.prompt == "checkin_help" && HindiKeywords.isPlainHelpRequest(transcript) ->
                answerAndContinue(q, "confirmed", "yes", transcript, latencyMs)
            HindiKeywords.isDistress(transcript) -> {
                submitCheckin(q, "unclear", "distress", transcript, latencyMs)
                postCheckinDistress(transcript)
                finishCheckinDistress()
            }
            q.expected == "mood" && mood != null -> answerAndContinue(q, "confirmed", mood, transcript, latencyMs)
            q.expected == "yes_no" && HindiKeywords.isYes(transcript) -> answerAndContinue(q, "confirmed", "yes", transcript, latencyMs)
            q.expected == "yes_no" && HindiKeywords.isNo(transcript) -> answerAndContinue(q, "declined", "no", transcript, latencyMs)
            else -> checkinRetryOrClose()
        }
    }

    private fun checkinRetryOrClose() {
        if (finished) return
        if (questionAttempt == 0) {
            questionAttempt = 1
            speakThenListen(questions[questionIndex].reprompt)
        } else {
            closeQuietly()
        }
    }

    private fun answerByButton(value: String) {
        if (finished || questions.isEmpty()) return
        ++step
        speech.cancel()
        AlarmAudioPlayer.stop()
        val q = questions[questionIndex]
        val state = if (q.expected == "yes_no" && value == "no") "declined" else "confirmed"
        answerAndContinue(q, state, value, null, null)
    }

    /** Records the answer, says the same acknowledgement as the JS app, then asks the next question (or closes). */
    private fun answerAndContinue(q: Question, state: String, value: String, transcript: String?, latencyMs: Long?) {
        android.util.Log.i(TAG, "checkin answer q=${q.prompt} state=$state value=$value voice=${transcript != null}")
        submitCheckin(q, state, value, transcript, latencyMs)
        val token = ++step
        speech.cancel()
        hideCheckinButtons()
        statusView.text = ""
        val ack = if (state == "declined") ACK_NO else ACK_YES
        if (questionIndex == questions.size - 1) { finishCheckinSpeaking(ack, "Shukriya! ✅"); return }
        AlarmAudioPlayer.speak(this, ack) { if (!finished && token == step) askQuestion(questionIndex + 1) }
    }

    private fun submitCheckin(q: Question, state: String, value: String?, transcript: String?, latencyMs: Long?) {
        val payload = answerPayload(state, value, transcript, latencyMs, prompt = q.prompt)
        io.execute { AnswerOutbox.submit(applicationContext, payload) }
    }

    private fun postCheckinDistress(transcript: String?) {
        io.execute {
            try {
                BackendClient.post(applicationContext, "/distress", JSONObject().apply {
                    put("transcript", transcript); put("uttered_at", nowFormatted()); put("source", "voice")
                })
            } catch (e: Exception) {
                android.util.Log.w(TAG, "distress POST failed", e)
            }
        }
    }

    private fun finishCheckinDistress() =
        finishCheckinSpeaking("मैं अभी रोहन को बुला रही हूँ। आप शांत रहिए।", "Parivaar ko bata diya gaya hai 🚨 / Family alerted")

    /** Ends the check-in: no more listening; says [line], then closes. */
    private fun finishCheckinSpeaking(line: String, label: String) {
        android.util.Log.i(TAG, "checkin finished: $label")
        finished = true
        ++step
        speech.cancel()
        hideCheckinButtons()
        dismissNotifications()
        statusView.text = ""
        messageView.text = label
        AlarmAudioPlayer.speak(this, line) { mainHandler.postDelayed({ finish() }, 1000) }
    }

    private fun showCheckinButtons(q: Question, allowSnooze: Boolean) {
        val first = findViewById<Button>(R.id.confirmButton)
        val second = findViewById<Button>(R.id.snoozeButton)
        val third = findViewById<Button>(R.id.thirdButton)
        listOf(first, second, third).forEach { it.visibility = android.view.View.VISIBLE }
        if (q.expected == "mood") {
            first.text = "Achha 😊"; first.setOnClickListener { answerByButton("good") }
            second.text = "Theek 🙂"; second.setOnClickListener { answerByButton("okay") }
            third.text = "Udaas 😔"; third.setOnClickListener { answerByButton("low") }
        } else {
            first.text = "Haan ✅"; first.setOnClickListener { answerByButton("yes") }
            second.text = "Nahi ❌"; second.setOnClickListener { answerByButton("no") }
            if (allowSnooze) { third.text = "Baad mein ⏰"; third.setOnClickListener { finishWithSnooze() } }
            else third.visibility = android.view.View.GONE
        }
    }

    private fun hideCheckinButtons() {
        listOf(R.id.confirmButton, R.id.snoozeButton, R.id.thirdButton).forEach {
            findViewById<Button>(it).visibility = android.view.View.INVISIBLE
        }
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
        android.util.Log.i(TAG, "closing quietly (no reply)")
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

    private var debugReceiver: android.content.BroadcastReceiver? = null

    /**
     * Debug builds only: `adb shell am broadcast -a org.smritisaathi.app.debug.SAY
     * -p org.smritisaathi.app --es text "..."` delivers text as the answer to
     * the listen in progress, through the normal interpret/outbox path.
     */
    private fun registerDebugSpeechHook() {
        if (!org.smritisaathi.app.BuildConfig.DEBUG) return
        val receiver = object : android.content.BroadcastReceiver() {
            override fun onReceive(context: Context, intent: android.content.Intent) {
                val text = intent.getStringExtra("text") ?: return
                android.util.Log.d(TAG, "debug speech inject accepted=${speech.debugInject(text)}")
            }
        }
        androidx.core.content.ContextCompat.registerReceiver(
            this, receiver, android.content.IntentFilter(DEBUG_SAY_ACTION),
            androidx.core.content.ContextCompat.RECEIVER_EXPORTED,
        )
        debugReceiver = receiver
    }

    /**
     * The JS app saves its in-progress conversation (`active-conversation:<scope>`
     * in Capacitor Preferences, see Elder.tsx) and resumes it on its next
     * launch. Once this native screen owns the same reminder, that saved copy
     * would re-ask questions already answered here, so drop it, but only if
     * it is for this same dose/check-in.
     */
    private fun forgetJsConversation() {
        val current = item ?: return
        try {
            val scope = ReminderVoiceCache.encodedScope(this) ?: return
            val prefs = getSharedPreferences("CapacitorStorage", Context.MODE_PRIVATE)
            val key = "active-conversation:$scope"
            val saved = JSONObject(prefs.getString(key, null) ?: return)
            val prompt = saved.optString("prompt")
            val sameKind = if (current.isDose) prompt == "dose" else prompt.startsWith("checkin_")
            if (sameKind && saved.optInt("refId", -1) == current.refId) {
                prefs.edit().remove(key).apply()
                android.util.Log.i(TAG, "Dropped the JS app's saved copy of this reminder's conversation")
            }
        } catch (e: Exception) {
            android.util.Log.w(TAG, "Could not check the JS saved conversation", e)
        }
    }

    override fun onDestroy() {
        if (item != null) forgetJsConversation()
        debugReceiver?.let { unregisterReceiver(it) }
        debugReceiver = null
        speech.cancel()
        AlarmAudioPlayer.stop()
        io.shutdown()
        super.onDestroy()
    }

    companion object {
        private val ADDRESS_TERM_HI = mapOf("Mummy" to "मम्मी", "Papa" to "पापा", "Dadi" to "दादी", "Nani" to "नानी", "Nanu" to "नानू", "Dada" to "दादा")
        private const val ACK_YES = "शुक्रिया, मैंने नोट कर लिया।"
        private const val ACK_NO = "कोई बात नहीं, मैं रोहन को बता देती हूँ।"
        private const val DEBUG_SAY_ACTION = "org.smritisaathi.app.debug.SAY"
        private const val SNOOZE_MILLIS = 10 * 60 * 1000L
        private const val STATUS_LISTENING = "सुन रहे हैं... / Listening"
        private const val FALL_RESPONSE_WINDOW_MILLIS = 30_000L
        const val EXTRA_FALL_MODE = "smriti.fallMode"
        private const val TAG = "ReminderActivity"
    }
}
