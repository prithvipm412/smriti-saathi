package org.smritisaathi.app.reminders

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.core.content.ContextCompat

data class RecognizedAlternative(val text: String, val confidence: Float)

/**
 * One-shot hi-IN speech recognition for the native reminder flow, independent
 * of the JS app / Capgo plugin (which only runs when the WebView does). Must
 * be created and used from the main thread (Android requirement for
 * SpeechRecognizer). No popup UI, matching the JS app's own `popup:false`.
 */
class NativeSpeech(private val context: Context) {
    private var recognizer: SpeechRecognizer? = null
    private var pendingFinish: ((List<RecognizedAlternative>) -> Unit)? = null

    /**
     * Debug builds only: delivers [text] as if the recognizer had heard it,
     * to the listen in progress (none in progress: ignored). Lets on-device
     * tests drive the real interpret/answer path without a person speaking.
     */
    fun debugInject(text: String): Boolean {
        if (!org.smritisaathi.app.BuildConfig.DEBUG) return false
        val finish = pendingFinish ?: return false
        finish(listOf(RecognizedAlternative(text, 0.9f)))
        return true
    }

    fun available(): Boolean =
        SpeechRecognizer.isRecognitionAvailable(context) &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    /** Bumped by [cancel] and by every new [listen], so a stale session or restart never delivers. */
    private var generation = 0
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())

    /**
     * Listens for up to [windowMillis] of silence before giving up, then calls
     * [onResult] once with the alternatives (best first), or empty if nothing
     * was heard. Google's recognizer ends a session after ~5 s without speech
     * and largely ignores the silence-length extras, so a session that ends
     * with no speech before the window is over is quietly restarted. A slow
     * reply (an elder answering after 6-10 s) is still heard, and the caller
     * repeats the question only once the whole window has passed. Main thread
     * only; one listen at a time.
     */
    fun listen(windowMillis: Long = LISTEN_WINDOW_MILLIS, onResult: (List<RecognizedAlternative>) -> Unit) {
        cancel()
        if (!available()) { onResult(emptyList()); return }
        val gen = ++generation
        val deadline = android.os.SystemClock.elapsedRealtime() + windowMillis
        var done = false
        val finish: (List<RecognizedAlternative>) -> Unit = { matches ->
            if (!done && gen == generation) {
                done = true
                pendingFinish = null
                destroyRecognizer()
                onResult(matches)
            }
        }
        pendingFinish = finish
        startSession(gen, deadline, finish)
    }

    private fun startSession(gen: Int, deadline: Long, finish: (List<RecognizedAlternative>) -> Unit) {
        if (gen != generation) return
        destroyRecognizer()
        val r = SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = r
        val sessionStart = android.os.SystemClock.elapsedRealtime()
        // Nothing heard in this session: try again while the window lasts.
        val retryOrFinish = { error: Int? ->
            if (gen == generation && recognizer === r) {
                val now = android.os.SystemClock.elapsedRealtime()
                val fatal = error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS
                // A session that fails instantly over and over (no service, no network) must not spin.
                val tooFast = now - sessionStart < 300
                if (!fatal && now + MIN_SESSION_MILLIS < deadline) {
                    destroyRecognizer()
                    handler.postDelayed({ startSession(gen, deadline, finish) }, if (tooFast) 600L else RESTART_GAP_MILLIS)
                } else {
                    finish(emptyList())
                }
            }
        }
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onError(error: Int) = retryOrFinish(error)
            override fun onResults(results: Bundle?) {
                val texts = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
                    .filter { it.isNotBlank() }
                if (texts.isEmpty()) { retryOrFinish(null); return }
                val scores = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)
                val alternatives = texts.mapIndexed { i, text ->
                    val score = scores?.getOrNull(i)?.takeIf { it > 0f } ?: (1f - i * 0.15f).coerceAtLeast(0.3f)
                    RecognizedAlternative(text, score)
                }
                if (recognizer === r) finish(alternatives)
            }
            override fun onPartialResults(partialResults: Bundle?) {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })
        r.startListening(buildRecognizerIntent())
    }

    private fun destroyRecognizer() {
        recognizer?.let { try { it.cancel(); it.destroy() } catch (_: Exception) {} }
        recognizer = null
    }

    private fun buildRecognizerIntent() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN")
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false)
        // Honoured by some recognizers; the restart loop above covers the rest.
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 2_000L)
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 2_000L)
    }

    /** Stops listening (including any pending restart); the current [listen] never calls back. */
    fun cancel() {
        generation++
        handler.removeCallbacksAndMessages(null)
        destroyRecognizer()
        pendingFinish = null
    }

    companion object {
        /** Silence allowed before the caller repeats the question (about 12 s, per the elder's pace). */
        const val LISTEN_WINDOW_MILLIS = 12_000L
        /** Don't start a session that would have less than this left of the window. */
        private const val MIN_SESSION_MILLIS = 1_500L
        private const val RESTART_GAP_MILLIS = 150L
    }
}
