package musichelper.engine

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer

/**
 * The CNN feature extractor (chord_cnn.onnx), run with ONNX Runtime.
 *
 * The network is fully convolutional with 11 frames of context on each side, so we
 * process the song in chunks with that overlap. The output is identical to running
 * it on the whole song at once, with bounded memory.
 */
class ChordCnn(modelBytes: ByteArray, threads: Int = Runtime.getRuntime().availableProcessors()) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession = OrtSession.SessionOptions().use { opts ->
        opts.setIntraOpNumThreads(threads.coerceIn(1, 8))
        opts.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        env.createSession(modelBytes, opts)
    }

    /** spec: [T][113]  ->  features: [T][128] */
    fun features(spec: Array<FloatArray>, chunk: Int = 1024, progress: (Float) -> Unit = {}): Array<FloatArray> {
        val t = spec.size
        val bands = ChordFrontEnd.NUM_BANDS
        val out = Array(t) { FloatArray(NUM_FEATURES) }
        var s = 0
        while (s < t) {
            val e = minOf(t, s + chunk)
            // padded rows [s, e + 22) of the zero-padded spectrogram = spec rows [s - 11, e + 11)
            val rows = e - s + 2 * CONTEXT
            val buf = FloatBuffer.allocate(rows * bands)
            for (r in 0 until rows) {
                val src = s - CONTEXT + r
                if (src in 0 until t) buf.put(spec[src]) else buf.put(FloatArray(bands))
            }
            buf.rewind()
            OnnxTensor.createTensor(env, buf, longArrayOf(1, 1, rows.toLong(), bands.toLong())).use { input ->
                session.run(mapOf("spec" to input)).use { result ->
                    // output shape [1, 128, e - s, 1]
                    val fb = (result[0] as OnnxTensor).floatBuffer
                    val n = e - s
                    for (c in 0 until NUM_FEATURES) for (i in 0 until n) out[s + i][c] = fb.get(c * n + i)
                }
            }
            s = e
            progress(s.toFloat() / t)
        }
        return out
    }

    override fun close() = session.close()

    companion object {
        const val NUM_FEATURES = 128
        const val CONTEXT = 11
    }
}
