package musichelper.engine

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Linear-chain conditional random field decoding (madmom.ml.crf.ConditionalRandomField).
 * 25 states: madmom ids 0–11 major chords (root A..G#), 12–23 minor, 24 = no chord.
 */
class Crf(bytes: ByteArray) {
    val numStates: Int
    val numFeatures: Int
    private val pi: FloatArray
    private val tau: FloatArray
    private val c: FloatArray
    private val a: FloatArray // [from * S + to]
    private val w: FloatArray // [feature * S + state]

    init {
        val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        val magic = ByteArray(4).also { bb.get(it) }
        require(String(magic) == "CRF1") { "not a CRF1 file" }
        numStates = bb.int
        numFeatures = bb.int
        fun read(n: Int) = FloatArray(n).also { arr -> for (i in 0 until n) arr[i] = bb.float }
        pi = read(numStates)
        tau = read(numStates)
        c = read(numStates)
        a = read(numStates * numStates)
        w = read(numFeatures * numStates)
    }

    /** Most probable state sequence for observations [T][numFeatures]. */
    fun viterbi(obs: Array<FloatArray>): IntArray {
        val s = numStates
        val t = obs.size
        if (t == 0) return IntArray(0)
        val back = Array(t) { IntArray(s) }
        var v = pi.copyOf()
        val next = FloatArray(s)
        for (i in 0 until t) {
            val o = obs[i]
            for (to in 0 until s) {
                var best = Float.NEGATIVE_INFINITY
                var arg = 0
                for (from in 0 until s) {
                    val x = a[from * s + to] + v[from]
                    if (x > best) { best = x; arg = from }
                }
                back[i][to] = arg
                var emit = c[to].toDouble()
                for (f in 0 until numFeatures) emit += o[f] * w[f * s + to]
                next[to] = (emit + best).toFloat()
            }
            v = next.copyOf()
        }
        for (k in 0 until s) v[k] += tau[k]
        val path = IntArray(t)
        path[t - 1] = v.indices.maxBy { v[it] }
        for (i in t - 2 downTo 0) path[i] = back[i + 1][path[i + 1]]
        return path
    }
}
