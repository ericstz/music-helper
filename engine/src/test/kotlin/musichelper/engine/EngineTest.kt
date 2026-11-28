package musichelper.engine

import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/**
 * Compares the Kotlin engine with the Python reference scripts in reference/, using golden
 * files written by reference/export_model.py and reference/make_golden_beats.py.
 */
class EngineTest {
    private val assets = File(System.getProperty("assetsDir"))

    private fun golden(name: String) =
        javaClass.getResourceAsStream("/golden/$name")?.readBytes() ?: error("missing golden/$name")

    private fun readF32(name: String): Array<FloatArray> {
        val bb = ByteBuffer.wrap(golden(name)).order(ByteOrder.LITTLE_ENDIAN)
        val ndim = bb.int
        val shape = IntArray(ndim) { bb.int }
        check(ndim == 2)
        return Array(shape[0]) { FloatArray(shape[1]) { bb.float } }
    }

    private fun readPcm16(name: String): FloatArray {
        val bb = ByteBuffer.wrap(golden(name)).order(ByteOrder.LITTLE_ENDIAN)
        return FloatArray(bb.remaining() / 2) { bb.short.toFloat() }
    }

    private fun jsonNumbers(json: String, key: String): List<Double> {
        val m = Regex("\"$key\": \\[([^\\]]*)]").find(json) ?: error("no $key")
        return m.groupValues[1].split(",").filter { it.isNotBlank() }.map { it.trim().toDouble() }
    }

    private fun jsonNumber(json: String, key: String) =
        Regex("\"$key\": ([-0-9.eE]+)").find(json)!!.groupValues[1].toDouble()

    private fun maxAbsDiff(a: Array<FloatArray>, b: Array<FloatArray>): Float {
        assertEquals(a.size, b.size, "row count")
        var m = 0f
        for (i in a.indices) {
            assertEquals(a[i].size, b[i].size, "col count")
            for (j in a[i].indices) m = maxOf(m, abs(a[i][j] - b[i][j]))
        }
        return m
    }

    private val models by lazy {
        ChordCnn(File(assets, "chord_cnn.onnx").readBytes()) to Crf(File(assets, "chord_crf.bin").readBytes())
    }

    @Test
    fun filterbankMatchesMadmom() {
        val fb = ChordFrontEnd.filterbank
        assertEquals(113, fb.numBands)
        val diff = maxAbsDiff(fb.dense(), readF32("filterbank.f32"))
        println("filterbank max diff $diff")
        assertTrue(diff < 1e-6f)
    }

    @Test
    fun spectrogramMatchesReference() {
        val spec = ChordFrontEnd.logFilteredSpectrogram(readPcm16("sample2_mono.pcm16"))
        val diff = maxAbsDiff(spec, readF32("sample2_spec.f32"))
        println("spectrogram max diff $diff")
        assertTrue(diff < 1e-4f)
    }

    @Test
    fun cnnAndCrfMatchReference() {
        val (cnn, crf) = models
        val spec = readF32("sample2_spec.f32")
        val feats = cnn.features(spec)
        val diff = maxAbsDiff(feats, readF32("sample2_features.f32"))
        println("cnn features max diff $diff")
        assertTrue(diff < 1e-4f)
        // chunked inference must equal whole-song inference
        val chunked = cnn.features(spec, chunk = 7)
        assertTrue(maxAbsDiff(chunked, feats) < 1e-5f)
        val path = crf.viterbi(feats)
        val expected = String(golden("sample2_path.txt")).trim().split(" ").map { it.toInt() }
        assertContentEquals(expected.toIntArray(), path)
        // madmom docstring: N, F:maj, A:maj, D:min
        val labels = path.toList().fold(mutableListOf<Int>()) { acc, c -> if (acc.lastOrNull() != c) acc += c; acc }
        assertEquals(listOf("N", "F:maj", "A:maj", "D:min"), labels.map { Chord.madmomLabel(it) })
    }

    @Test
    fun syntheticSongsMatchReference() {
        val (cnn, crf) = models
        for (name in listOf("synth96", "synth128")) {
            val json = String(golden("$name.json"))
            val signal = readPcm16("$name.pcm16")
            val t0 = System.nanoTime()
            val a = ChordAnalyzer(cnn, crf).analyze(signal)
            val ms = (System.nanoTime() - t0) / 1e6
            val refTempo = jsonNumber(json, "tempo")
            val refBeats = jsonNumbers(json, "beats")
            val refClasses = jsonNumbers(json, "beat_classes").map { it.toInt() }
            println("$name: ${"%.0f".format(ms)} ms, tempo ${"%.2f".format(a.bpm)} (ref ${"%.2f".format(refTempo)}), " +
                "${a.beats.size} beats (ref ${refBeats.size}), key ${a.key?.name()}")
            assertEquals(refTempo, a.bpm, 0.5)
            assertEquals(refBeats.size, a.beats.size)
            for (i in refBeats.indices) assertEquals(refBeats[i], a.beats[i], 0.011, "beat $i")
            assertContentEquals(jsonNumbers(json, "path").map { it.toInt() }.toIntArray(), a.frameChords)
            assertContentEquals(refClasses.toIntArray(), a.beatChords)
            assertEquals(jsonNumber(json, "downbeat_phase").toInt(), a.downbeatPhase)
        }
    }

    @Test
    fun keyAndNames() {
        // C G Am F at 96 BPM -> C major
        val json = String(golden("synth96.json"))
        val path = jsonNumbers(json, "path").map { it.toInt() }.toIntArray()
        assertEquals(Key(0, false), KeyEstimator.estimate(path))
        assertEquals("A", Chord.fromClass(0).name())
        assertEquals("Cm", Chord.fromClass(15).name())
        assertEquals("Bb", Chord.fromClass(1).name(preferFlats = true))
        assertEquals("D", Chord.fromClass(3).transpose(2).name())
    }

    /** Optional: analyze any 44.1 kHz mono PCM16 WAV dropped in reference/audio/ (not in git). */
    @Test
    fun realSongsIfPresent() {
        val dir = File(System.getProperty("referenceAudioDir"))
        val wavs = dir.listFiles { f -> f.extension == "wav" && !f.name.startsWith("test") }.orEmpty()
        val (cnn, crf) = models
        for (wav in wavs) {
            val bytes = wav.readBytes()
            val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
            // minimal WAV parser: find the "data" chunk
            var p = 12
            var dataStart = -1
            var dataLen = 0
            while (p + 8 <= bytes.size) {
                val id = String(bytes, p, 4)
                val len = bb.getInt(p + 4)
                if (id == "fmt ") check(bb.getShort(p + 10).toInt() == 1 && bb.getInt(p + 12) == 44100) { "need mono 44.1k" }
                if (id == "data") { dataStart = p + 8; dataLen = len; break }
                p += 8 + len
            }
            val signal = FloatArray(dataLen / 2) { bb.getShort(dataStart + 2 * it).toFloat() }
            val t0 = System.nanoTime()
            val a = ChordAnalyzer(cnn, crf).analyze(signal)
            val ms = (System.nanoTime() - t0) / 1e6
            val flats = a.key?.prefersFlats() ?: false
            println("${wav.name}: ${"%.1f".format(a.durationSec)} s audio analyzed in ${"%.0f".format(ms)} ms; " +
                "${"%.1f".format(a.bpm)} BPM, key ${a.key?.name()}")
            val bars = a.beatChords.withIndex().groupBy { Math.floorDiv(it.index - a.downbeatPhase, 4) }
            bars.values.take(8).forEach { bar ->
                println("  " + bar.joinToString(" | ") { Chord.fromClass(it.value).name(flats).padEnd(4) })
            }
        }
    }

    @Test
    fun resamplerKeepsPitchAndLevel() {
        val sr = 48000
        val f = 1000.0
        val x = FloatArray(sr) { (10000 * sin(2 * PI * f * it / sr)).toFloat() }
        val y = Resampler.resample(x, sr, 44100)
        assertEquals(44100, y.size)
        var err = 0.0
        for (i in 1000 until 43000) err = maxOf(err, abs(y[i] - 10000 * sin(2 * PI * f * i / 44100)))
        println("resampler max error $err (of 10000)")
        assertTrue(err < 20)
    }
}
