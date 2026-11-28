package musichelper.engine

import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.pow

/**
 * Logarithmically spaced, overlapping, area-normalized triangular filters.
 * Port of madmom.audio.filters.LogarithmicFilterbank (unique_filters=True,
 * norm_filters=True), stored sparsely as (start bin, weights) per band.
 */
class LogFilterbank(
    fftSize: Int,
    sampleRate: Int,
    bandsPerOctave: Int,
    fmin: Double,
    fmax: Double,
    fref: Double = 440.0,
) {
    val numFftBins = fftSize / 2
    private val starts: IntArray
    private val weights: Array<FloatArray>
    val numBands: Int get() = starts.size

    init {
        val binFreqs = DoubleArray(numFftBins) { it * sampleRate.toDouble() / fftSize }
        val bins = frequencies2bins(logFrequencies(bandsPerOctave, fmin, fmax, fref), binFreqs)
        val s = ArrayList<Int>()
        val w = ArrayList<FloatArray>()
        for (i in 0 until bins.size - 2) {
            var start = bins[i]
            var center = bins[i + 1]
            var stop = bins[i + 2]
            if (stop - start < 2) {
                center = start; stop = start + 1
            }
            val filt = triangularFilter(start, center, stop)
            val len = minOf(filt.size, numFftBins - start)
            s += start
            w += filt.copyOf(len)
        }
        starts = s.toIntArray()
        weights = w.toTypedArray()
    }

    /** Filter one magnitude spectrum (length >= numFftBins) into [out] (length numBands). */
    fun apply(spectrum: FloatArray, out: FloatArray) {
        for (b in starts.indices) {
            val start = starts[b]
            val wts = weights[b]
            var acc = 0.0
            for (k in wts.indices) acc += spectrum[start + k] * wts[k]
            out[b] = acc.toFloat()
        }
    }

    /** Dense matrix (numFftBins x numBands), for tests. */
    fun dense(): Array<FloatArray> = Array(numFftBins) { FloatArray(numBands) }.also { m ->
        for (b in starts.indices) for (k in weights[b].indices) m[starts[b] + k][b] = weights[b][k]
    }

    companion object {
        fun logFrequencies(bandsPerOctave: Int, fmin: Double, fmax: Double, fref: Double): DoubleArray {
            val left = floor(log2(fmin / fref) * bandsPerOctave)
            val right = ceil(log2(fmax / fref) * bandsPerOctave)
            val all = ArrayList<Double>()
            var x = left
            while (x < right) {
                all += fref * 2.0.pow(x / bandsPerOctave)
                x += 1.0
            }
            // searchsorted(f, fmin) (left) .. searchsorted(f, fmax, 'right')
            val lo = all.indexOfFirst { it >= fmin }.let { if (it < 0) all.size else it }
            val hi = all.indexOfFirst { it > fmax }.let { if (it < 0) all.size else it }
            return all.subList(lo, maxOf(lo, hi)).toDoubleArray()
        }

        /** Closest FFT bin of every frequency, de-duplicated and sorted (numpy.unique). */
        fun frequencies2bins(freqs: DoubleArray, binFreqs: DoubleArray): IntArray {
            val out = sortedSetOf<Int>()
            for (f in freqs) {
                var idx = searchSortedLeft(binFreqs, f).coerceIn(1, binFreqs.size - 1)
                val left = binFreqs[idx - 1]
                val right = binFreqs[idx]
                if (f - left < right - f) idx -= 1
                out += idx
            }
            return out.toIntArray()
        }

        private fun searchSortedLeft(a: DoubleArray, v: Double): Int {
            var lo = 0
            var hi = a.size
            while (lo < hi) {
                val mid = (lo + hi) ushr 1
                if (a[mid] < v) lo = mid + 1 else hi = mid
            }
            return lo
        }

        private fun triangularFilter(start: Int, center: Int, stop: Int): FloatArray {
            val c = center - start
            val n = stop - start
            val data = FloatArray(n)
            for (i in 0 until c) data[i] = (i.toDouble() / c).toFloat()
            val fall = n - c
            for (i in 0 until fall) data[c + i] = (1.0 - i.toDouble() / fall).toFloat()
            var sum = 0.0
            for (v in data) sum += v
            for (i in data.indices) data[i] = (data[i] / sum).toFloat()
            return data
        }

        private fun log2(x: Double) = ln(x) / ln(2.0)
    }
}
