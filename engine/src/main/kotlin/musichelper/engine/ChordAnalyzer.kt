package musichelper.engine

/** Everything the UI needs about one song. Times are in seconds. */
data class Analysis(
    val durationSec: Double,
    val bpm: Double,
    /** Beat times. */
    val beats: DoubleArray,
    /** madmom chord class per beat (see [Chord.fromClass]). */
    val beatChords: IntArray,
    /** Index (0..3) of the first beat that starts a bar. */
    val downbeatPhase: Int,
    /** madmom chord class per 100 ms frame (raw CRF output). */
    val frameChords: IntArray,
    val key: Key?,
) {
    fun chordAt(timeSec: Double): Int {
        val i = beatIndexAt(timeSec)
        return if (i < 0) Chord.NO_CHORD_CLASS else beatChords[i]
    }

    /** Index of the beat interval containing [timeSec], or -1 before the first beat. */
    fun beatIndexAt(timeSec: Double): Int {
        var lo = 0
        var hi = beats.size - 1
        if (hi < 0 || timeSec < beats[0]) return -1
        while (lo < hi) {
            val mid = (lo + hi + 1) ushr 1
            if (beats[mid] <= timeSec) lo = mid else hi = mid - 1
        }
        return lo
    }
}

/** The whole pipeline: spectrogram -> CNN -> CRF, onsets -> tempo -> beats, then the grid. */
class ChordAnalyzer(private val cnn: ChordCnn, private val crf: Crf) {

    fun interface Progress {
        fun update(stage: String, fraction: Float)
    }

    /** [signal]: mono, 44.1 kHz, int16 units. */
    fun analyze(signal: FloatArray, progress: Progress = Progress { _, _ -> }): Analysis {
        val duration = signal.size / ChordFrontEnd.SAMPLE_RATE.toDouble()
        progress.update("Spectrogram", 0f)
        val spec = ChordFrontEnd.logFilteredSpectrogram(signal) { progress.update("Spectrogram", it) }
        progress.update("Recognizing chords", 0f)
        val feats = cnn.features(spec) { progress.update("Recognizing chords", it) }
        val path = crf.viterbi(feats)
        progress.update("Finding the beat", 0f)
        val onset = BeatTracker.onsetEnvelope(signal)
        val bpm = BeatTracker.estimateTempo(onset)
        var beats = BeatTracker.trackBeats(onset, bpm)
        if (beats.size < 4) beats = ChordGrid.fallbackBeats(duration, bpm)
        val beatChords = ChordGrid.beatChords(beats, path, duration)
        val phase = ChordGrid.downbeatPhase(beatChords)
        progress.update("Done", 1f)
        return Analysis(duration, bpm, beats, beatChords, phase, path, KeyEstimator.estimate(path))
    }

    /**
     * Chord class at the end of a short live buffer (a few seconds of mic audio).
     * Uses frames ~0.5–1.5 s before the end, where the analysis window is fully inside the audio.
     */
    fun quickChord(signal: FloatArray): Int {
        val spec = ChordFrontEnd.logFilteredSpectrogram(signal)
        if (spec.size < 20) return Chord.NO_CHORD_CLASS
        val path = crf.viterbi(cnn.features(spec))
        val counts = IntArray(Chord.NO_CHORD_CLASS + 1)
        for (i in path.size - 15 until path.size - 5) counts[path[i]]++
        return counts.indices.maxBy { counts[it] }
    }

    companion object {
        /** Convert PCM16 to the engine's float format (int16 units). */
        fun fromPcm16(pcm: ShortArray) = FloatArray(pcm.size) { pcm[it].toFloat() }
    }
}
