package musichelper.app.audio

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import musichelper.engine.ChordAnalyzer
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs

/**
 * Records mono 44.1 kHz PCM16 from the microphone into memory, shows a level meter
 * and a live chord guess, and can save the take as a WAV file.
 */
class MicRecorder(private val analyzer: ChordAnalyzer) {
    private val samples = FloatGrowable(44100 * 60)
    private val lock = Any()
    private var recordJob: Job? = null
    private var liveJob: Job? = null

    private val _level = MutableStateFlow(0f)
    val level: StateFlow<Float> = _level
    private val _seconds = MutableStateFlow(0.0)
    val seconds: StateFlow<Double> = _seconds
    private val _liveChord = MutableStateFlow<Int?>(null)
    val liveChord: StateFlow<Int?> = _liveChord

    @SuppressLint("MissingPermission") // caller checks RECORD_AUDIO
    fun start(scope: CoroutineScope) {
        val rate = 44100
        val minBuf = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        // UNPROCESSED avoids voice-call noise suppression / AGC that damage music; fall back if unsupported
        val sources = listOf(
            MediaRecorder.AudioSource.UNPROCESSED,
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            MediaRecorder.AudioSource.MIC,
        )
        val rec = sources.firstNotNullOfOrNull { src ->
            runCatching {
                AudioRecord(src, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(minBuf, rate))
            }.getOrNull()?.takeIf {
                if (it.state != AudioRecord.STATE_INITIALIZED) { it.release(); false } else true
            }
        } ?: error("Microphone is not available")
        recordJob = scope.launch(Dispatchers.IO) {
            val buf = ShortArray(2048)
            rec.startRecording()
            try {
                while (isActive) {
                    val n = rec.read(buf, 0, buf.size)
                    if (n <= 0) continue
                    var peak = 0
                    synchronized(lock) {
                        for (i in 0 until n) {
                            samples.add(buf[i].toFloat())
                            peak = maxOf(peak, abs(buf[i].toInt()))
                        }
                        _seconds.value = samples.size / 44100.0
                    }
                    _level.value = peak / 32768f
                }
            } finally {
                rec.stop()
                rec.release()
            }
        }
        // every ~1.5 s, guess the chord from the last 6 s
        liveJob = scope.launch(Dispatchers.Default) {
            while (isActive) {
                delay(1500)
                val tail = synchronized(lock) { samples.tail(44100 * 6) }
                if (tail.size >= 44100 * 3) _liveChord.value = runCatching { analyzer.quickChord(tail) }.getOrNull()
            }
        }
    }

    suspend fun stop(): FloatArray {
        liveJob?.cancel()
        recordJob?.cancel()
        recordJob?.join()
        return synchronized(lock) { samples.toArray() }
    }

    fun cancel() {
        liveJob?.cancel()
        recordJob?.cancel()
    }

    companion object {
        /** Write mono 44.1 kHz PCM16 WAV (so the take can be played back with the chords). */
        fun writeWav(signal: FloatArray, file: File) {
            val dataLen = signal.size * 2
            val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
                put("RIFF".toByteArray()); putInt(36 + dataLen); put("WAVE".toByteArray())
                put("fmt ".toByteArray()); putInt(16); putShort(1); putShort(1)
                putInt(44100); putInt(44100 * 2); putShort(2); putShort(16)
                put("data".toByteArray()); putInt(dataLen)
            }
            RandomAccessFile(file, "rw").use { raf ->
                raf.setLength(0)
                raf.write(header.array())
                val body = ByteBuffer.allocate(dataLen).order(ByteOrder.LITTLE_ENDIAN)
                for (s in signal) body.putShort(s.toInt().coerceIn(-32768, 32767).toShort())
                raf.write(body.array())
            }
        }
    }
}
