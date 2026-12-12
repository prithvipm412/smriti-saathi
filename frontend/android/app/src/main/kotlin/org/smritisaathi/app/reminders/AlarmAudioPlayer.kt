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
 * lets through). Priority, matching frontend/src/platform/native.ts's own
 * speak(): a cached family recording (future hook — nothing populates this
 * yet, see BUGS_FOR_MAC_A.md), then a bundled Sarvam clip if this exact line
 * was pre-rendered (same sha1(text)->hash lookup as native.ts, against the
 * same mp3 assets already bundled for the JS app under public/voice), then
 * on-device TTS.
 */
object AlarmAudioPlayer {
    private const val TAG = "SmritiAlarmAudio"

    private val mainHandler = Handler(Looper.getMainLooper())

    /** [onDone] is always delivered on the main thread, whichever playback path fires it. */
    fun speak(context: Context, text: String, onDone: () -> Unit) {
        val onDoneOnMain: () -> Unit = { mainHandler.post(onDone) }
        val hash = sha1Hash16(text)
        val familyClip = familyRecordingFile(context, hash)
        when {
            familyClip != null -> playFile(familyClip.absolutePath, onDoneOnMain)
            else -> {
                val assetPath = bundledClipAssetPath(context, hash)
                if (assetPath != null) playAsset(context, assetPath, onDoneOnMain) else speakWithTts(context, text, onDoneOnMain)
            }
        }
    }

    private fun sha1Hash16(text: String): String {
        val digest = MessageDigest.getInstance("SHA-1").digest(text.trim().toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }.substring(0, 16)
    }

    private fun familyRecordingFile(context: Context, hash: String): File? {
        val file = File(File(context.filesDir, "family_voice"), "$hash.mp3")
        return if (file.exists()) file else null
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

    private fun playFile(path: String, onDone: () -> Unit) {
        playWithMediaPlayer(onDone) { player -> player.setDataSource(path) }
    }

    private fun playAsset(context: Context, assetPath: String, onDone: () -> Unit) {
        playWithMediaPlayer(onDone) { player ->
            context.assets.openFd(assetPath).use { fd ->
                player.setDataSource(fd.fileDescriptor, fd.startOffset, fd.length)
            }
        }
    }

    private fun playWithMediaPlayer(onDone: () -> Unit, setSource: (MediaPlayer) -> Unit) {
        val player = MediaPlayer()
        try {
            player.setAudioAttributes(alarmAttributes())
            setSource(player)
            player.setOnCompletionListener { it.release(); onDone() }
            player.setOnErrorListener { mp, _, _ -> mp.release(); onDone(); true }
            player.prepare()
            player.start()
        } catch (e: Exception) {
            Log.w(TAG, "Falling back after MediaPlayer failure", e)
            player.release()
            onDone()
        }
    }

    private var tts: TextToSpeech? = null

    private fun speakWithTts(context: Context, text: String, onDone: () -> Unit) {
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
            speakNow(ready, text, onDone)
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
        tts?.stop()
    }
}
