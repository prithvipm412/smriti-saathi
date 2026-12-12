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

    /** [onResult] gets the recognizer's alternatives (best first), empty if none heard. */
    fun listen(onResult: (List<RecognizedAlternative>) -> Unit) {
        if (!available()) { onResult(emptyList()); return }
        val r = SpeechRecognizer.createSpeechRecognizer(context)
        recognizer = r
        var done = false
        val finish: (List<RecognizedAlternative>) -> Unit = { matches ->
            if (!done) {
                done = true
                if (pendingFinish != null && recognizer === r) pendingFinish = null
                onResult(matches)
                r.destroy()
                if (recognizer === r) recognizer = null
            }
        }
        pendingFinish = finish
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onError(error: Int) = finish(emptyList())
            override fun onResults(results: Bundle?) {
                val texts = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: arrayListOf()
                val scores = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)
                val alternatives = texts.mapIndexed { i, text ->
                    val score = scores?.getOrNull(i)?.takeIf { it > 0f } ?: (1f - i * 0.15f).coerceAtLeast(0.3f)
                    RecognizedAlternative(text, score)
                }
                finish(alternatives)
            }
            override fun onPartialResults(partialResults: Bundle?) {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })
        r.startListening(buildRecognizerIntent())
    }

    private fun buildRecognizerIntent() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, "hi-IN")
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false)
    }

    fun cancel() {
        recognizer?.let { it.stopListening(); it.destroy() }
        recognizer = null
        pendingFinish = null
    }
}
