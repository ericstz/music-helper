package musichelper.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import musichelper.engine.Chord

enum class Instrument(val label: String) { GUITAR("Guitar"), UKULELE("Ukulele"), PIANO("Piano") }

/** Fret per string, low to high; -1 = muted, 0 = open. Index = root (C = 0). */
private val GUITAR_MAJOR = arrayOf(
    intArrayOf(-1, 3, 2, 0, 1, 0), intArrayOf(-1, 4, 6, 6, 6, 4), intArrayOf(-1, -1, 0, 2, 3, 2),
    intArrayOf(-1, 6, 8, 8, 8, 6), intArrayOf(0, 2, 2, 1, 0, 0), intArrayOf(1, 3, 3, 2, 1, 1),
    intArrayOf(2, 4, 4, 3, 2, 2), intArrayOf(3, 2, 0, 0, 0, 3), intArrayOf(4, 6, 6, 5, 4, 4),
    intArrayOf(-1, 0, 2, 2, 2, 0), intArrayOf(-1, 1, 3, 3, 3, 1), intArrayOf(-1, 2, 4, 4, 4, 2),
)
private val GUITAR_MINOR = arrayOf(
    intArrayOf(-1, 3, 5, 5, 4, 3), intArrayOf(-1, 4, 6, 6, 5, 4), intArrayOf(-1, -1, 0, 2, 3, 1),
    intArrayOf(-1, 6, 8, 8, 7, 6), intArrayOf(0, 2, 2, 0, 0, 0), intArrayOf(1, 3, 3, 1, 1, 1),
    intArrayOf(2, 4, 4, 2, 2, 2), intArrayOf(3, 5, 5, 3, 3, 3), intArrayOf(4, 6, 6, 4, 4, 4),
    intArrayOf(-1, 0, 2, 2, 1, 0), intArrayOf(-1, 1, 3, 3, 2, 1), intArrayOf(-1, 2, 4, 4, 3, 2),
)

/** Strings G C E A. */
private val UKE_MAJOR = arrayOf(
    intArrayOf(0, 0, 0, 3), intArrayOf(1, 1, 1, 4), intArrayOf(2, 2, 2, 0), intArrayOf(0, 3, 3, 1),
    intArrayOf(4, 4, 4, 2), intArrayOf(2, 0, 1, 0), intArrayOf(3, 1, 2, 1), intArrayOf(0, 2, 3, 2),
    intArrayOf(5, 3, 4, 3), intArrayOf(2, 1, 0, 0), intArrayOf(3, 2, 1, 1), intArrayOf(4, 3, 2, 2),
)
private val UKE_MINOR = arrayOf(
    intArrayOf(0, 3, 3, 3), intArrayOf(1, 1, 0, 4), intArrayOf(2, 2, 1, 0), intArrayOf(3, 3, 2, 1),
    intArrayOf(0, 4, 3, 2), intArrayOf(1, 0, 1, 3), intArrayOf(2, 1, 2, 0), intArrayOf(0, 2, 3, 1),
    intArrayOf(4, 3, 4, 2), intArrayOf(2, 0, 0, 0), intArrayOf(3, 1, 1, 1), intArrayOf(4, 2, 2, 2),
)

fun fretsFor(chord: Chord, instrument: Instrument): IntArray? {
    val r = chord.root ?: return null
    return when (instrument) {
        Instrument.GUITAR -> (if (chord.minor) GUITAR_MINOR else GUITAR_MAJOR)[r]
        Instrument.UKULELE -> (if (chord.minor) UKE_MINOR else UKE_MAJOR)[r]
        Instrument.PIANO -> null
    }
}

@Composable
fun ChordDiagram(
    chord: Chord,
    label: String,
    instrument: Instrument,
    modifier: Modifier = Modifier,
    highlighted: Boolean = false,
    width: Dp = 72.dp,
) {
    val fg = if (highlighted) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface
    val dim = MaterialTheme.colorScheme.onSurfaceVariant
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(label, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold, color = fg)
        when (instrument) {
            Instrument.PIANO -> Canvas(Modifier.size(width * 1.6f, width * 0.7f)) { drawPiano(chord, fg, dim) }
            else -> {
                val frets = fretsFor(chord, instrument) ?: return@Column
                Canvas(Modifier.size(width, width * 1.15f)) { drawFretboard(frets, fg, dim) }
            }
        }
    }
}

private fun DrawScope.drawFretboard(frets: IntArray, fg: Color, dim: Color) {
    val strings = frets.size
    val shown = 4 // fret spaces drawn
    val maxFret = frets.max()
    val minFretted = frets.filter { it > 0 }.minOrNull() ?: 1
    val base = if (maxFret <= shown) 1 else minFretted
    val top = size.height * 0.16f
    val left = size.width * 0.16f
    val right = size.width * 0.92f
    val bottom = size.height * 0.97f
    val dx = (right - left) / (strings - 1)
    val dy = (bottom - top) / shown
    val line = 1.5.dp.toPx()

    // nut or position marker
    if (base == 1) {
        drawLine(fg, Offset(left, top), Offset(right, top), strokeWidth = line * 3)
    } else {
        drawContext.canvas.nativeCanvas.drawText(
            "${base}fr", 0f, top + dy * 0.65f,
            android.graphics.Paint().apply { color = android.graphics.Color.GRAY; textSize = dy * 0.5f; isAntiAlias = true },
        )
    }
    for (f in 0..shown) drawLine(dim, Offset(left, top + f * dy), Offset(right, top + f * dy), strokeWidth = line)
    for (s in 0 until strings) drawLine(dim, Offset(left + s * dx, top), Offset(left + s * dx, bottom), strokeWidth = line)

    val r = minOf(dx, dy) * 0.32f
    // barre: lowest played string is fretted at the lowest fret, and 2+ strings share it
    val firstPlayed = frets.indexOfFirst { it >= 0 }
    val atMin = frets.indices.filter { frets[it] == minFretted }
    val barre = firstPlayed >= 0 && frets[firstPlayed] == minFretted && atMin.size >= 2 &&
        (atMin.first()..atMin.last()).all { frets[it] >= minFretted }
    if (barre) {
        val y = top + (minFretted - base + 0.5f) * dy
        drawRoundRect(
            fg, topLeft = Offset(left + atMin.first() * dx - r, y - r),
            size = Size((atMin.last() - atMin.first()) * dx + 2 * r, 2 * r), cornerRadius = CornerRadius(r, r),
        )
    }
    for (s in 0 until strings) {
        val x = left + s * dx
        when (val f = frets[s]) {
            -1 -> {
                val c = top * 0.5f; val h = r * 0.7f
                drawLine(dim, Offset(x - h, c - h), Offset(x + h, c + h), strokeWidth = line)
                drawLine(dim, Offset(x - h, c + h), Offset(x + h, c - h), strokeWidth = line)
            }
            0 -> drawCircle(dim, r * 0.7f, Offset(x, top * 0.5f), style = Stroke(line))
            else -> if (!(barre && f == minFretted)) drawCircle(fg, r, Offset(x, top + (f - base + 0.5f) * dy))
        }
    }
}

private fun DrawScope.drawPiano(chord: Chord, fg: Color, dim: Color) {
    val notes = chord.notes()
    if (notes.isEmpty()) return
    // absolute keys over two octaves (root position triad)
    val root = notes[0]
    val pressed = setOf(root, root + (if (chord.minor) 3 else 4), root + 7)
    val whitePcs = intArrayOf(0, 2, 4, 5, 7, 9, 11)
    val whiteCount = 14
    val w = size.width / whiteCount
    val line = 1.dp.toPx()
    for (i in 0 until whiteCount) {
        val key = (i / 7) * 12 + whitePcs[i % 7]
        val x = i * w
        if (key in pressed) drawRect(fg, Offset(x, 0f), Size(w, size.height))
        drawRect(dim, Offset(x, 0f), Size(w, size.height), style = Stroke(line))
    }
    val blackAfter = intArrayOf(0, 1, 3, 4, 5) // white key index (in octave) followed by a black key
    for (oct in 0 until 2) for (wi in blackAfter) {
        val key = oct * 12 + whitePcs[wi] + 1
        val x = (oct * 7 + wi + 1) * w - w * 0.3f
        drawRect(if (key in pressed) fg else dim, Offset(x, 0f), Size(w * 0.6f, size.height * 0.6f))
    }
}
