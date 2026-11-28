package musichelper.engine

import kotlin.math.ceil
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Beat tracking: spectral-flux onset envelope (100 fps), autocorrelation tempo estimate
 * with a log-normal prior at 120 BPM, then Ellis (2007) dynamic-programming beat tracking.
 * Mirrors reference/beats_ref.py.
 */
object BeatTracker {
    const val FPS = 100
    private const val FRAME = 2048
    private const val HOP = 441 // 44100 / 100

    private val filterbank by lazy { LogFilterbank(FRAME, ChordFrontEnd.SAMPLE_RATE, 12, 30.0, 16000.0) }

    /** Onset strength per 10 ms frame, normalized to unit standard deviation. */
    fun onsetEnvelope(signal: FloatArray): DoubleArray {
        val n = ceil(signal.size / HOP.toDouble()).toInt()
        val fb = filterbank
        val window = Fft.hanning(FRAME)
        val logSpec = Array(n) { FloatArray(fb.numBands) }
        parallelChunks(n) { from, to ->
            val fft = Fft(FRAME)
            val frame = FloatArray(FRAME)
            val mags = FloatArray(FRAME / 2)
            for (i in from until to) {
                // frame i covers samples [i*HOP - FRAME/2, i*HOP + FRAME/2)
                val start = i * HOP - FRAME / 2
                for (k in 0 until FRAME) {
                    val idx = start + k
                    frame[k] = if (idx >= 0 && idx < signal.size) signal[idx] / 32767f else 0f
                }
                fft.windowedMagnitudes(frame, window, FRAME / 2, mags)
                val row = logSpec[i]
                fb.apply(mags, row)
                for (b in row.indices) row[b] = log10(1.0 + 100.0 * row[b]).toFloat()
            }
        }
        val flux = DoubleArray(n)
        for (i in 1 until n) {
            var s = 0.0
            val a = logSpec[i]; val b = logSpec[i - 1]
            for (k in a.indices) s += max(0f, a[k] - b[k])
            flux[i] = s
        }
        // remove the slow trend: subtract a centered ~1 s moving average
        val trend = movingAverage(flux, FPS / 2)
        for (i in 0 until n) flux[i] = max(0.0, flux[i] - trend[i])
        val mean = flux.average()
        var v = 0.0
        for (x in flux) v += (x - mean) * (x - mean)
        val std = sqrt(v / max(1, n)) + 1e-9
        for (i in 0 until n) flux[i] /= std
        return flux
    }

    /** Centered moving average with window 2*half+1, zero-padded at the edges (numpy 'same'). */
    private fun movingAverage(x: DoubleArray, half: Int): DoubleArray {
        val out = DoubleArray(x.size)
        val w = 2 * half + 1
        var acc = 0.0
        for (i in 0 until minOf(half, x.size)) acc += x[i]
        for (i in x.indices) {
            val add = i + half
            if (add < x.size) acc += x[add]
            val drop = i - half - 1
            if (drop >= 0) acc -= x[drop]
            out[i] = acc / w
        }
        return out
    }

    fun estimateTempo(onset: DoubleArray, minBpm: Double = 50.0, maxBpm: Double = 220.0, priorBpm: Double = 120.0): Double {
        val n = onset.size
        val mean = onset.average()
        val x = DoubleArray(n) { onset[it] - mean }
        val minLag = (60.0 * FPS / maxBpm).toInt()
        val maxLag = minOf(n - 1, (60.0 * FPS / minBpm).toInt())
        if (maxLag <= minLag + 2) return priorBpm
        var ac0 = 0.0
        for (v in x) ac0 += v * v
        if (ac0 == 0.0) return priorBpm
        val lags = (minLag..maxLag).toList()
        val score = DoubleArray(lags.size)
        for ((j, lag) in lags.withIndex()) {
            var s = 0.0
            for (i in 0 until n - lag) s += x[i] * x[i + lag]
            val bpm = 60.0 * FPS / lag
            val z = (ln(bpm) / ln(2.0) - ln(priorBpm) / ln(2.0))
            score[j] = s / ac0 * exp(-0.5 * z * z)
        }
        val best = score.indices.maxBy { score[it] }
        var lag = lags[best].toDouble()
        if (best > 0 && best < score.size - 1) {
            val a = score[best - 1]; val b = score[best]; val c = score[best + 1]
            val denom = a - 2 * b + c
            if (denom != 0.0) lag += 0.5 * (a - c) / denom
        }
        return 60.0 * FPS / lag
    }

    /** Beat times in seconds. */
    fun trackBeats(onset: DoubleArray, bpm: Double, tightness: Double = 100.0): DoubleArray {
        val n = onset.size
        if (n == 0) return DoubleArray(0)
        val period = 60.0 * FPS / bpm
        val h = period.toInt()
        val gauss = DoubleArray(2 * h + 1) { val w = it - h; exp(-0.5 * (w * 32.0 / period) * (w * 32.0 / period)) }
        val local = DoubleArray(n)
        for (i in 0 until n) {
            var s = 0.0
            for (k in -h..h) {
                val j = i + k
                if (j in 0 until n) s += onset[j] * gauss[k + h]
            }
            local[i] = s
        }
        val wLo = -(2 * period).roundToInt()
        val wHi = -(period / 2).roundToInt()
        val window = (wLo..wHi).toList().toIntArray()
        val txwt = DoubleArray(window.size) { val r = ln(-window[it] / period); -tightness * r * r }
        val cum = DoubleArray(n)
        val back = IntArray(n) { -1 }
        val localMax = local.max()
        var first = true
        for (i in 0 until n) {
            var bestScore = Double.NEGATIVE_INFINITY
            var bestJ = -1
            for (k in window.indices) {
                val j = i + window[k]
                if (j < 0) continue
                val sc = cum[j] + txwt[k]
                if (sc > bestScore) { bestScore = sc; bestJ = j }
            }
            if (bestJ < 0) { cum[i] = local[i]; continue }
            if (first && local[i] < 0.01 * localMax) {
                cum[i] = local[i]
            } else {
                first = false
                cum[i] = local[i] + bestScore
                back[i] = bestJ
            }
        }
        // last beat: last local maximum of cum above half the median local-max score
        val maxima = (1 until n - 1).filter { cum[it] > cum[it - 1] && cum[it] >= cum[it + 1] }
        val med = if (maxima.isEmpty()) 0.0 else median(maxima.map { cum[it] })
        var i = maxima.lastOrNull { cum[it] > 0.5 * med } ?: cum.indices.maxBy { cum[it] }
        val beats = ArrayList<Int>()
        while (i >= 0) { beats += i; i = back[i] }
        beats.reverse()
        // trim weak beats at the edges
        if (beats.isNotEmpty()) {
            val strength = beats.map { local[it] }
            val thr = 0.5 * sqrt(strength.sumOf { it * it } / strength.size)
            val firstKeep = strength.indexOfFirst { it > thr }
            val lastKeep = strength.indexOfLast { it > thr }
            if (firstKeep >= 0) return DoubleArray(lastKeep - firstKeep + 1) { beats[firstKeep + it] / FPS.toDouble() }
        }
        return DoubleArray(beats.size) { beats[it] / FPS.toDouble() }
    }

    private fun median(v: List<Double>): Double {
        val s = v.sorted()
        val m = s.size / 2
        return if (s.size % 2 == 1) s[m] else 0.5 * (s[m - 1] + s[m])
    }
}
