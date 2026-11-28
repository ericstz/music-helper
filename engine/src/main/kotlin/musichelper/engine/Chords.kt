package musichelper.engine

/**
 * A recognized chord. [root] is a pitch class with C = 0; null root = no chord ("N").
 * The model only distinguishes major and minor triads.
 */
data class Chord(val root: Int?, val minor: Boolean) {
    val isNone get() = root == null

    fun transpose(semitones: Int): Chord =
        if (root == null) this else copy(root = Math.floorMod(root + semitones, 12))

    /** e.g. "C", "F#m", "Bb". [preferFlats] picks Bb over A#. */
    fun name(preferFlats: Boolean = false): String {
        val r = root ?: return "N"
        val n = if (preferFlats) FLAT_NAMES[r] else SHARP_NAMES[r]
        return if (minor) n + "m" else n
    }

    /** Pitch classes of the triad (root, third, fifth). */
    fun notes(): IntArray {
        val r = root ?: return IntArray(0)
        return intArrayOf(r, (r + if (minor) 3 else 4) % 12, (r + 7) % 12)
    }

    companion object {
        val SHARP_NAMES = arrayOf("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
        val FLAT_NAMES = arrayOf("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
        val NONE = Chord(null, false)

        /** madmom class id (0–11 major from A, 12–23 minor from A, 24 = N) -> Chord. */
        fun fromClass(id: Int): Chord {
            if (id == NO_CHORD_CLASS) return NONE
            val rootFromA = id % 12
            return Chord((rootFromA + 9) % 12, id >= 12)
        }

        const val NO_CHORD_CLASS = 24

        /** madmom-style label, e.g. "A:maj", "C#:min", "N". */
        fun madmomLabel(id: Int): String {
            if (id == NO_CHORD_CLASS) return "N"
            val names = arrayOf("A", "A#", "B", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#")
            return names[id % 12] + if (id < 12) ":maj" else ":min"
        }
    }
}

data class Key(val tonic: Int, val minor: Boolean) {
    fun name(): String = (if (prefersFlats()) Chord.FLAT_NAMES else Chord.SHARP_NAMES)[tonic] +
        if (minor) " minor" else " major"

    /** Flat keys: F, Bb, Eb, Ab, Db, Gb major and their relative minors. */
    fun prefersFlats(): Boolean {
        val major = if (minor) (tonic + 3) % 12 else tonic
        return major in setOf(5, 10, 3, 8, 1, 6)
    }

    fun transpose(semitones: Int) = copy(tonic = Math.floorMod(tonic + semitones, 12))
}

object KeyEstimator {
    // Krumhansl–Kessler key profiles
    private val MAJOR = doubleArrayOf(6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
    private val MINOR = doubleArrayOf(6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)

    /** Estimate the key from a frame-wise chord path (madmom class ids). */
    fun estimate(path: IntArray): Key? {
        val hist = DoubleArray(12)
        for (id in path) {
            val ch = Chord.fromClass(id)
            val notes = ch.notes()
            if (notes.isEmpty()) continue
            hist[notes[0]] += 1.0 // root counts double
            for (n in notes) hist[n] += 1.0
        }
        if (hist.sum() == 0.0) return null
        var best: Key? = null
        var bestScore = Double.NEGATIVE_INFINITY
        for (tonic in 0 until 12) for (minor in listOf(false, true)) {
            val prof = if (minor) MINOR else MAJOR
            val score = pearson(hist) { prof[Math.floorMod(it - tonic, 12)] }
            if (score > bestScore) { bestScore = score; best = Key(tonic, minor) }
        }
        return best
    }

    private inline fun pearson(x: DoubleArray, y: (Int) -> Double): Double {
        val ys = DoubleArray(12) { y(it) }
        val mx = x.average(); val my = ys.average()
        var num = 0.0; var dx = 0.0; var dy = 0.0
        for (i in 0 until 12) {
            num += (x[i] - mx) * (ys[i] - my)
            dx += (x[i] - mx) * (x[i] - mx)
            dy += (ys[i] - my) * (ys[i] - my)
        }
        return num / Math.sqrt(dx * dy + 1e-12)
    }
}
