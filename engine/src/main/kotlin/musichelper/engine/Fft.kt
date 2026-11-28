package musichelper.engine

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Iterative radix-2 complex FFT of a fixed size (power of two), double precision.
 * Not thread-safe: each thread should use its own instance (buffers are reused).
 */
class Fft(val size: Int) {
    init {
        require(size >= 2 && size and (size - 1) == 0) { "FFT size must be a power of two" }
    }

    private val cosTable = DoubleArray(size / 2) { cos(-2.0 * PI * it / size) }
    private val sinTable = DoubleArray(size / 2) { sin(-2.0 * PI * it / size) }
    private val bitReverse = IntArray(size).also { rev ->
        val bits = Integer.numberOfTrailingZeros(size)
        for (i in 0 until size) rev[i] = Integer.reverse(i) ushr (32 - bits)
    }
    private val re = DoubleArray(size)
    private val im = DoubleArray(size)

    /** In-place forward transform of (re, im). */
    fun transform(re: DoubleArray, im: DoubleArray) {
        for (i in 0 until size) {
            val j = bitReverse[i]
            if (j > i) {
                var t = re[i]; re[i] = re[j]; re[j] = t
                t = im[i]; im[i] = im[j]; im[j] = t
            }
        }
        var len = 2
        while (len <= size) {
            val half = len / 2
            val step = size / len
            var start = 0
            while (start < size) {
                var k = 0
                for (j in start until start + half) {
                    val wr = cosTable[k]
                    val wi = sinTable[k]
                    val l = j + half
                    val xr = re[l] * wr - im[l] * wi
                    val xi = re[l] * wi + im[l] * wr
                    re[l] = re[j] - xr
                    im[l] = im[j] - xi
                    re[j] += xr
                    im[j] += xi
                    k += step
                }
                start += len
            }
            len *= 2
        }
    }

    /**
     * Magnitudes |X[k]| for k < numBins of the real input [frame] multiplied by [window].
     * Writes into [out].
     */
    fun windowedMagnitudes(frame: FloatArray, window: DoubleArray, numBins: Int, out: FloatArray) {
        for (i in 0 until size) {
            re[i] = frame[i] * window[i]
            im[i] = 0.0
        }
        transform(re, im)
        for (k in 0 until numBins) {
            // madmom stores the STFT as complex64; round to float before taking |.|
            val r = re[k].toFloat().toDouble()
            val m = im[k].toFloat().toDouble()
            out[k] = sqrt(r * r + m * m).toFloat()
        }
    }

    companion object {
        /** numpy.hanning(n): symmetric Hann window. */
        fun hanning(n: Int): DoubleArray =
            DoubleArray(n) { 0.5 - 0.5 * cos(2.0 * PI * it / (n - 1)) }
    }
}
