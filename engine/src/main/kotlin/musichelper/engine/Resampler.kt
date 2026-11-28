package musichelper.engine

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.sin

/**
 * Windowed-sinc resampler (polyphase table, 16 zero crossings each side).
 * Used to bring 48 kHz (Opus) or other rates to the 44.1 kHz the model expects.
 */
object Resampler {
    private const val HALF_TAPS = 16
    private const val PHASES = 512

    fun resample(input: FloatArray, fromRate: Int, toRate: Int): FloatArray {
        if (fromRate == toRate) return input
        val ratio = fromRate.toDouble() / toRate // input samples per output sample
        val cutoff = minOf(1.0, toRate.toDouble() / fromRate) * 0.97 // anti-alias when downsampling
        val taps = 2 * HALF_TAPS
        // table[p][k]: weight of input sample (base - HALF_TAPS + 1 + k) at fractional offset p/PHASES
        val table = Array(PHASES + 1) { p ->
            val frac = p.toDouble() / PHASES
            val row = FloatArray(taps)
            var sum = 0.0
            for (k in 0 until taps) {
                val x = (k - HALF_TAPS + 1) - frac // distance in input samples
                val w = 0.5 + 0.5 * cos(PI * x / (HALF_TAPS + 1)) // Hann window
                val arg = PI * x * cutoff
                val s = if (arg == 0.0) 1.0 else sin(arg) / arg
                row[k] = (s * w).toFloat()
                sum += row[k]
            }
            for (k in 0 until taps) row[k] = (row[k] / sum).toFloat() // unity DC gain
            row
        }
        val outLen = (input.size.toLong() * toRate / fromRate).toInt()
        val out = FloatArray(outLen)
        parallelChunks(outLen) { from, to ->
            for (i in from until to) {
                val t = (i.toLong() * fromRate).toDouble() / toRate
                val base = floor(t).toInt()
                val p = ((t - base) * PHASES).toInt()
                val row = table[p]
                var acc = 0.0
                val first = base - HALF_TAPS + 1
                for (k in 0 until taps) {
                    val idx = first + k
                    if (idx >= 0 && idx < input.size) acc += input[idx] * row[k]
                }
                out[i] = acc.toFloat()
            }
        }
        return out
    }
}
