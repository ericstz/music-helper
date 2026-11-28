package musichelper.engine

import kotlin.math.ceil
import kotlin.math.log10

/**
 * Spectrogram front-end of madmom's CNN chord model:
 * 8192-sample Hann frames at 10 fps, magnitude STFT, 24-bands/octave log filterbank
 * (60–2600 Hz, 113 bands), then log10(1 + x).
 *
 * Input samples are mono, 44.1 kHz, in int16 units (-32768..32767), exactly like madmom
 * (it keeps the int16 dtype and divides the window by 32767).
 */
object ChordFrontEnd {
    const val SAMPLE_RATE = 44100
    const val FRAME_SIZE = 8192
    const val FPS = 10
    const val HOP = SAMPLE_RATE.toDouble() / FPS // 4410.0
    const val NUM_BANDS = 113

    val filterbank by lazy { LogFilterbank(FRAME_SIZE, SAMPLE_RATE, 24, 60.0, 2600.0) }

    fun numFrames(numSamples: Int) = ceil(numSamples / HOP).toInt()

    /** Returns [numFrames][113] log-filtered spectrogram. */
    fun logFilteredSpectrogram(
        signal: FloatArray,
        progress: (Float) -> Unit = {},
    ): Array<FloatArray> {
        val n = numFrames(signal.size)
        val fb = filterbank
        check(fb.numBands == NUM_BANDS) { "filterbank has ${fb.numBands} bands" }
        val window = Fft.hanning(FRAME_SIZE).also { w -> for (i in w.indices) w[i] /= 32767.0 }
        val out = Array(n) { FloatArray(NUM_BANDS) }
        // split frames over threads; each thread owns its FFT + buffers
        parallelChunks(n) { from, to ->
            val fft = Fft(FRAME_SIZE)
            val frame = FloatArray(FRAME_SIZE)
            val mags = FloatArray(FRAME_SIZE / 2)
            for (i in from until to) {
                val start = (i * HOP).toInt() - FRAME_SIZE / 2
                for (k in 0 until FRAME_SIZE) {
                    val idx = start + k
                    frame[k] = if (idx >= 0 && idx < signal.size) signal[idx] else 0f
                }
                fft.windowedMagnitudes(frame, window, FRAME_SIZE / 2, mags)
                val row = out[i]
                fb.apply(mags, row)
                for (b in row.indices) row[b] = log10(row[b] + 1.0).toFloat()
                if (from == 0 && i % 64 == 0) progress(i.toFloat() / maxOf(1, to))
            }
        }
        return out
    }
}
