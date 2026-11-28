package musichelper.app.ui

import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Replay10
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import kotlinx.coroutines.delay
import musichelper.app.data.SongRecord
import musichelper.engine.Chord
import java.io.File

/** One grid cell: a beat index, or null for padding before the first beat of a pickup bar. */
private typealias Bar = List<Int?>

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SongScreen(song: SongRecord, audio: File, onBack: () -> Unit, onUpdate: (SongRecord) -> Unit) {
    val context = LocalContext.current
    val analysis = remember(song.id) { song.analysis() }

    // ---------------------------------------------------------------- player
    val player = remember(song.id) {
        ExoPlayer.Builder(context).build().apply {
            setMediaItem(MediaItem.fromUri(Uri.fromFile(audio)))
            prepare()
        }
    }
    var isPlaying by remember { mutableStateOf(false) }
    var positionMs by remember { mutableLongStateOf(0L) }
    var speed by rememberSaveable { mutableFloatStateOf(1f) }
    DisposableEffect(player) {
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(playing: Boolean) { isPlaying = playing }
        }
        player.addListener(listener)
        onDispose { player.removeListener(listener); player.release() }
    }
    LaunchedEffect(player) {
        while (true) {
            positionMs = player.currentPosition
            delay(if (isPlaying) 30 else 250)
        }
    }
    LaunchedEffect(speed) { player.playbackParameters = PlaybackParameters(speed) }
    fun seekTo(sec: Double) { player.seekTo((sec * 1000).toLong()); positionMs = player.currentPosition }

    // --------------------------------------------------------------- display
    var instrument by rememberSaveable { mutableStateOf(Instrument.GUITAR) }
    val transpose = song.transpose
    val capo = song.capo
    val shift = transpose - capo
    val flats = song.key?.transpose(shift)?.prefersFlats() ?: false
    fun shown(cls: Int): Chord = Chord.fromClass(cls).transpose(shift)

    val beatIdx = analysis.beatIndexAt(positionMs / 1000.0)
    val currentCls = if (beatIdx >= 0) analysis.beatChords[beatIdx] else Chord.NO_CHORD_CLASS
    val nextCls = run {
        var i = maxOf(beatIdx, 0)
        while (i < analysis.beatChords.size && analysis.beatChords[i] == currentCls) i++
        if (i < analysis.beatChords.size) analysis.beatChords[i] else null
    }
    val usedChords = remember(song.id) {
        analysis.beatChords.filter { it != Chord.NO_CHORD_CLASS }.distinct()
    }

    Scaffold(
        topBar = {
            TopAppBar(
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
                title = {
                    Column {
                        Text(song.title, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        val meta = listOfNotNull(
                            song.artist.takeIf { it.isNotBlank() },
                            song.key?.transpose(transpose)?.let { "Key ${it.name()}" },
                            "%.0f BPM".format(analysis.bpm),
                        ).joinToString(" · ")
                        Text(meta, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                },
                actions = {
                    SingleChoiceSegmentedButtonRow(Modifier.padding(end = 8.dp)) {
                        Instrument.entries.forEachIndexed { i, ins ->
                            SegmentedButton(
                                selected = instrument == ins,
                                onClick = { instrument = ins },
                                shape = SegmentedButtonDefaults.itemShape(i, Instrument.entries.size),
                            ) { Text(ins.label) }
                        }
                    }
                },
            )
        },
        bottomBar = {
            ControlBar(
                isPlaying = isPlaying,
                positionMs = positionMs,
                durationMs = (analysis.durationSec * 1000).toLong(),
                speed = speed,
                transpose = transpose,
                capo = capo,
                onPlayPause = { if (player.isPlaying) player.pause() else player.play() },
                onSeek = { seekTo(it / 1000.0) },
                onBack10 = { seekTo(maxOf(0.0, positionMs / 1000.0 - 10)) },
                onSpeed = { speed = it },
                onTranspose = { onUpdate(song.copy(transpose = it.coerceIn(-11, 11))) },
                onCapo = { onUpdate(song.copy(capo = it.coerceIn(0, 9))) },
            )
        },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            // now / next + chords used
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                NowNext(shown(currentCls), nextCls?.let { shown(it) }, flats, instrument)
                Spacer(Modifier.width(16.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(14.dp), modifier = Modifier.weight(1f)) {
                    items(usedChords) { cls ->
                        val c = shown(cls)
                        ChordDiagram(
                            c, c.name(flats), instrument,
                            highlighted = cls == currentCls,
                            width = 56.dp,
                            modifier = Modifier.clip(RoundedCornerShape(8.dp)).padding(4.dp),
                        )
                    }
                }
            }
            if (capo > 0) {
                Text(
                    "Capo on fret $capo: chord names show the shapes to play.",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary,
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }
            ChordGridView(
                beatChords = analysis.beatChords,
                beats = analysis.beats,
                downbeatPhase = analysis.downbeatPhase,
                currentBeat = beatIdx,
                label = { shown(it).let { c -> if (c.isNone) "N.C." else c.name(flats) } },
                tint = { chordTint(shown(it).root) },
                onTapBeat = { b -> seekTo(analysis.beats[b]); if (!player.isPlaying) player.play() },
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun NowNext(current: Chord, next: Chord?, flats: Boolean, instrument: Instrument) {
    Surface(shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(110.dp)) {
                Text("NOW", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(
                    if (current.isNone) "–" else current.name(flats),
                    fontSize = 44.sp, fontWeight = FontWeight.Black, color = MaterialTheme.colorScheme.primary,
                    maxLines = 1,
                )
            }
            if (!current.isNone && instrument != Instrument.PIANO) {
                ChordDiagram(current, "", instrument, highlighted = true, width = 64.dp)
            } else if (!current.isNone) {
                ChordDiagram(current, "", instrument, highlighted = true, width = 56.dp)
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(80.dp)) {
                Text("NEXT", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(
                    next?.let { if (it.isNone) "–" else it.name(flats) } ?: "",
                    fontSize = 26.sp, fontWeight = FontWeight.Bold, maxLines = 1,
                )
            }
        }
    }
}

@Composable
private fun ChordGridView(
    beatChords: IntArray,
    beats: DoubleArray,
    downbeatPhase: Int,
    currentBeat: Int,
    label: (Int) -> String,
    tint: (Int) -> Color,
    onTapBeat: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    val bars: List<Bar> = remember(beatChords, downbeatPhase) {
        val out = ArrayList<Bar>()
        if (downbeatPhase > 0) out += List(4 - downbeatPhase) { null } + (0 until downbeatPhase).toList()
        var b = downbeatPhase
        while (b < beatChords.size) {
            out += (b until minOf(b + 4, beatChords.size)).toList()
            b += 4
        }
        out
    }
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val barsPerRow = when {
            maxWidth >= 900.dp -> 4
            maxWidth >= 560.dp -> 2
            else -> 1
        }
        val rows = remember(bars, barsPerRow) { bars.chunked(barsPerRow) }
        val listState = rememberLazyListState()
        val currentRow = remember(currentBeat, rows) {
            rows.indexOfFirst { row -> row.any { bar -> bar.any { it == currentBeat } } }
        }
        // follow playback, keeping one row of context above
        LaunchedEffect(currentRow) {
            if (currentRow >= 0 && !listState.isScrollInProgress) {
                listState.animateScrollToItem(maxOf(0, currentRow - 1))
            }
        }
        LazyColumn(
            state = listState,
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            itemsIndexed(rows) { rowIndex, row ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    row.forEach { bar ->
                        BarView(bar, beatChords, currentBeat, label, tint, onTapBeat, Modifier.weight(1f))
                    }
                    repeat(barsPerRow - row.size) { Spacer(Modifier.weight(1f)) }
                }
            }
        }
    }
}

@Composable
private fun BarView(
    bar: Bar,
    beatChords: IntArray,
    currentBeat: Int,
    label: (Int) -> String,
    tint: (Int) -> Color,
    onTapBeat: (Int) -> Unit,
    modifier: Modifier,
) {
    val shape = RoundedCornerShape(10.dp)
    Row(
        modifier.height(64.dp).clip(shape)
            .border(1.dp, MaterialTheme.colorScheme.outline, shape)
            .background(MaterialTheme.colorScheme.surface),
    ) {
        bar.forEachIndexed { i, beat ->
            val isCurrent = beat != null && beat == currentBeat
            val cls = beat?.let { beatChords[it] }
            val changed = beat != null && (beat == 0 || beatChords[beat - 1] != cls)
            val cellTint = cls?.let { tint(it) } ?: Color.Transparent
            Box(
                Modifier.weight(1f).fillMaxHeight()
                    .background(
                        when {
                            isCurrent -> MaterialTheme.colorScheme.primary
                            else -> cellTint.copy(alpha = 0.10f)
                        },
                    )
                    .then(if (beat != null) Modifier.clickable { onTapBeat(beat) } else Modifier),
                contentAlignment = Alignment.CenterStart,
            ) {
                if (changed && cls != null) {
                    Box(Modifier.size(width = 4.dp, height = 64.dp).background(cellTint))
                }
                // full label where the chord changes; faint reminder at the bar start and on the playing beat
                val firstInBar = bar.indexOfFirst { it != null } == i
                if (cls != null && (changed || firstInBar || isCurrent)) {
                    val base = if (isCurrent) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
                    Text(
                        label(cls),
                        modifier = Modifier.padding(start = 10.dp),
                        fontSize = 20.sp, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false,
                        color = if (changed || isCurrent) base else base.copy(alpha = 0.35f),
                    )
                }
                if (i < bar.size - 1) {
                    Box(
                        Modifier.align(Alignment.CenterEnd).width(1.dp).height(20.dp)
                            .background(MaterialTheme.colorScheme.outline.copy(alpha = 0.5f)),
                    )
                }
            }
        }
    }
}

@Composable
private fun ControlBar(
    isPlaying: Boolean,
    positionMs: Long,
    durationMs: Long,
    speed: Float,
    transpose: Int,
    capo: Int,
    onPlayPause: () -> Unit,
    onSeek: (Long) -> Unit,
    onBack10: () -> Unit,
    onSpeed: (Float) -> Unit,
    onTranspose: (Int) -> Unit,
    onCapo: (Int) -> Unit,
) {
    var dragging by remember { mutableStateOf<Float?>(null) }
    Surface(tonalElevation = 3.dp, color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.navigationBarsPadding().padding(horizontal = 16.dp, vertical = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(fmt(dragging?.toLong() ?: positionMs), style = MaterialTheme.typography.bodySmall)
                Slider(
                    value = dragging ?: positionMs.toFloat().coerceAtMost(durationMs.toFloat()),
                    onValueChange = { dragging = it },
                    onValueChangeFinished = { dragging?.let { onSeek(it.toLong()) }; dragging = null },
                    valueRange = 0f..maxOf(1f, durationMs.toFloat()),
                    modifier = Modifier.weight(1f).padding(horizontal = 12.dp),
                )
                Text(fmt(durationMs), style = MaterialTheme.typography.bodySmall)
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IconButton(onClick = onBack10) { Icon(Icons.Filled.Replay10, "Back 10 seconds") }
                FilledIconButton(onClick = onPlayPause, modifier = Modifier.size(56.dp)) {
                    Icon(if (isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (isPlaying) "Pause" else "Play",
                        modifier = Modifier.size(32.dp))
                }
                Spacer(Modifier.width(8.dp))
                Text("Speed", style = MaterialTheme.typography.labelLarge)
                listOf(0.5f, 0.75f, 1f).forEach { s ->
                    TextButton(onClick = { onSpeed(s) }) {
                        Text(
                            if (s == 1f) "1×" else "$s×",
                            fontWeight = if (speed == s) FontWeight.Bold else FontWeight.Normal,
                            color = if (speed == s) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
                Spacer(Modifier.weight(1f))
                Stepper("Transpose", if (transpose > 0) "+$transpose" else "$transpose", { onTranspose(transpose - 1) }, { onTranspose(transpose + 1) })
                Stepper("Capo", "$capo", { onCapo(capo - 1) }, { onCapo(capo + 1) })
            }
        }
    }
}

@Composable
private fun Stepper(label: String, value: String, onMinus: () -> Unit, onPlus: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.labelLarge)
        IconButton(onClick = onMinus) { Icon(Icons.Filled.Remove, "$label down") }
        Text(value, fontWeight = FontWeight.Bold, modifier = Modifier.width(28.dp), maxLines = 1)
        IconButton(onClick = onPlus) { Icon(Icons.Filled.Add, "$label up") }
    }
}

private fun fmt(ms: Long): String {
    val s = (ms / 1000).toInt()
    return "%d:%02d".format(s / 60, s % 60)
}
