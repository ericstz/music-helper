package musichelper.engine

import kotlin.math.ceil
import kotlin.math.floor

/** Beat-synchronous chord grid helpers (mirrors beats_ref.beat_chords / downbeat_phase). */
object ChordGrid {
    /** Chord class per beat interval: majority vote of the 10 fps frame classes. */
    fun beatChords(beats: DoubleArray, path: IntArray, durationSec: Double, chordFps: Int = ChordFrontEnd.FPS): IntArray {
        if (beats.isEmpty()) return IntArray(0)
        val ibi = if (beats.size > 1) median(DoubleArray(beats.size - 1) { beats[it + 1] - beats[it] }) else 0.5
        val edges = DoubleArray(beats.size + 1) { if (it < beats.size) beats[it] else minOf(durationSec, beats.last() + ibi) }
        return IntArray(beats.size) { b ->
            val lo = floor(edges[b] * chordFps).toInt()
            val hi = maxOf(lo + 1, ceil(edges[b + 1] * chordFps).toInt())
            val counts = IntArray(Chord.NO_CHORD_CLASS + 1)
            var any = false
            for (f in lo until minOf(hi, path.size)) {
                if (f >= 0) { counts[path[f]]++; any = true }
            }
            if (!any) Chord.NO_CHORD_CLASS else counts.indices.maxBy { counts[it] }
        }
    }

    /** Which beat (0..beatsPerBar-1) starts a bar: the phase where most chord changes land. */
    fun downbeatPhase(beatClasses: IntArray, beatsPerBar: Int = 4): Int {
        val scores = IntArray(beatsPerBar)
        for (i in 1 until beatClasses.size) {
            if (beatClasses[i] != beatClasses[i - 1]) scores[i % beatsPerBar]++
        }
        return scores.indices.maxBy { scores[it] }
    }

    /** Regular grid used when no beats could be found (e.g. silence or free-time audio). */
    fun fallbackBeats(durationSec: Double, bpm: Double = 120.0): DoubleArray {
        val step = 60.0 / bpm
        val n = maxOf(1, (durationSec / step).toInt())
        return DoubleArray(n) { it * step }
    }

    private fun median(v: DoubleArray): Double {
        val s = v.sorted()
        val m = s.size / 2
        return if (s.size % 2 == 1) s[m] else 0.5 * (s[m - 1] + s[m])
    }
}
