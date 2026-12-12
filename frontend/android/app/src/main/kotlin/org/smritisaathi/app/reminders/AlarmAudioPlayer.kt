package org.smritisaathi.app.reminders

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.io.File
import java.security.MessageDigest
import java.util.Locale

/**
 * Speaks a reminder line on the ALARM stream, so it's heard even with the
 * phone on silent or in Do Not Disturb (alarms are the one stream DND always
 * lets through). Priority: the family's own recording for this reminder, if
 * one is already cached on the phone (ReminderVoiceCache; never downloaded
 * here, so a reminder is never delayed); then a bundled Sarvam clip if this
 * exact line was pre-rendered (same sha1(text)->hash lookup as native.ts,
 * against the same mp3 assets already bundled for the JS app under
 * public/voice); then on-device TTS. A source that is missing, fails to
 * prepare or errors while playing silently falls through to the next one.
 *
 * Only one source ever plays at a time: every [speak] first [stop]s whatever
 * was playing, and callbacks from a stopped source are dropped (generation
 * counter), so a stale completion can't start the microphone early.
 * Main thread only.
 */
object AlarmAudioPlayer {
    private const val TAG = "SmritiAlarmAudio"
    /** Upper bound on one clip, in case a player never reports completion. */
    private const val MAX_CLIP_MILLIS = 60_000L

    private val mainHandler = Handler(Looper.getMainLooper())
    private var generation = 0
    private var player: MediaPlayer? = null
    private var watchdog: Runnable? = null

    /** [onDone] is always delivered on the main thread, once, unless [stop] is called first. */
    fun speak(context: Context, text: String, familyRecording: File? = null, onDone: () -> Unit) {
        stop()
        val gen = generation
        val done: () -> Unit = { mainHandler.post { if (gen == generation) onDone() } }
        val tts = { if (gen == generation) speakWithTts(context, text, gen, done) }
        val sarvam = {
            if (gen == generation) {
                val assetPath = bundledClipAssetPath(context, sha1Hash16(text))
                if (assetPath == null) tts()
                else playWithMediaPlayer(gen, "sarvam", done, tts) { p ->
                    context.assets.openFd(assetPath).use { fd -> p.setDataSource(fd.fileDescriptor, fd.startOffset, fd.length) }
                }
            }
        }
        if (familyRecording == null) sarvam()
        else playWithMediaPlayer(gen, "family", done, sarvam) { p -> p.setDataSource(familyRecording.absolutePath) }
    }

    private fun sha1Hash16(text: String): String {
        val digest = MessageDigest.getInstance("SHA-1").digest(text.trim().toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }.substring(0, 16)
    }

    private fun bundledClipAssetPath(context: Context, hash: String): String? {
        val path = "public/voice/$hash.mp3"
        return try {
            context.assets.open(path).use { }
            path
        } catch (e: Exception) {
            null
        }
    }

    private fun alarmAttributes() = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_ALARM)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()

    private fun playWithMediaPlayer(
        gen: Int,
        label: String,
        onComplete: () -> Unit,
        onFail: () -> Unit,
        setSource: (MediaPlayer) -> Unit,
    ) {
        val p = MediaPlayer()
        player = p
        val fail = { reason: String ->
            Log.w(TAG, "$label clip unavailable ($reason); trying next source")
            releasePlayer(p)
            if (gen == generation) onFail()
        }
        try {
            p.setAudioAttributes(alarmAttributes())
            setSource(p)
            p.setOnCompletionListener { releasePlayer(p); onComplete() }
            p.setOnErrorListener { _, what, extra -> fail("error $what/$extra"); true }
            p.prepare()
            p.start()
            Log.i(TAG, "Playing $label clip")
            val limit = p.duration.takeIf { it > 0 }?.let { minOf(it + 3_000L, MAX_CLIP_MILLIS) } ?: MAX_CLIP_MILLIS
            val w = Runnable { if (player === p) { releasePlayer(p); onComplete() } }
            watchdog = w
            mainHandler.postDelayed(w, limit)
        } catch (e: Exception) {
            fail(e.javaClass.simpleName)
        }
    }

    private fun releasePlayer(p: MediaPlayer) {
        if (player === p) {
            player = null
            watchdog?.let { mainHandler.removeCallbacks(it) }
            watchdog = null
        }
        try { p.release() } catch (_: Exception) {}
    }

    private var tts: TextToSpeech? = null

    private fun speakWithTts(context: Context, text: String, gen: Int, onDone: () -> Unit) {
        val existing = tts
        if (existing != null) {
            speakNow(existing, text, onDone)
            return
        }
        var engine: TextToSpeech? = null
        engine = TextToSpeech(context.applicationContext) { status ->
            val ready = engine
            if (status != TextToSpeech.SUCCESS || ready == null) { onDone(); return@TextToSpeech }
            tts = ready
            mainHandler.post { if (gen == generation) speakNow(ready, text, onDone) }
        }
    }

    private fun speakNow(engine: TextToSpeech, text: String, onDone: () -> Unit) {
        val utteranceId = "smriti-${System.currentTimeMillis()}"
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {}
            override fun onDone(id: String?) { if (id == utteranceId) onDone() }
            @Deprecated("Deprecated in Java")
            override fun onError(id: String?) { if (id == utteranceId) onDone() }
        })
        engine.language = Locale.forLanguageTag("hi-IN")
        engine.setSpeechRate(0.9f)
        engine.setAudioAttributes(alarmAttributes())
        val result = engine.speak(text, TextToSpeech.QUEUE_FLUSH, android.os.Bundle(), utteranceId)
        if (result != TextToSpeech.SUCCESS) onDone()
    }

    fun stop() {
        generation++
        player?.let { p ->
            try { if (p.isPlaying) p.stop() } catch (_: Exception) {}
            releasePlayer(p)
        }
        tts?.stop()
    }
}
