package musichelper.app.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import musichelper.app.ImportState
import musichelper.app.audio.MicRecorder
import musichelper.app.data.SongRecord
import musichelper.engine.Chord

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
    songs: List<SongRecord>,
    import: ImportState,
    recorder: MicRecorder?,
    onYouTube: (String) -> Unit,
    onPickFile: () -> Unit,
    onRecord: () -> Unit,
    onStopRecording: () -> Unit,
    onCancelRecording: () -> Unit,
    onCancelImport: () -> Unit,
    onDismissError: () -> Unit,
    onOpen: (SongRecord) -> Unit,
    onDelete: (SongRecord) -> Unit,
) {
    var toDelete by remember { mutableStateOf<SongRecord?>(null) }
    Scaffold(
        topBar = {
            TopAppBar(title = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.MusicNote, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(8.dp))
                    Text("Music Helper", fontWeight = FontWeight.Bold)
                }
            })
        },
    ) { padding ->
        LazyVerticalGrid(
            columns = GridCells.Adaptive(minSize = 260.dp),
            modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                SourceCard(import, recorder, onYouTube, onPickFile, onRecord, onStopRecording, onCancelRecording, onCancelImport)
            }
            if (songs.isNotEmpty()) {
                item(span = { GridItemSpan(maxLineSpan) }) {
                    Text("Your songs", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(top = 8.dp))
                }
            }
            items(songs, key = { it.id }) { song -> SongCard(song, { onOpen(song) }, { toDelete = song }) }
        }
    }

    if (import is ImportState.Failed) {
        AlertDialog(
            onDismissRequest = onDismissError,
            confirmButton = { TextButton(onClick = onDismissError) { Text("OK") } },
            title = { Text("Something went wrong") },
            text = { Text(import.message) },
        )
    }
    toDelete?.let { song ->
        AlertDialog(
            onDismissRequest = { toDelete = null },
            confirmButton = { TextButton(onClick = { onDelete(song); toDelete = null }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { toDelete = null }) { Text("Cancel") } },
            title = { Text("Delete song?") },
            text = { Text("\"${song.title}\" and its audio will be removed from this tablet.") },
        )
    }
}

@Composable
private fun SourceCard(
    import: ImportState,
    recorder: MicRecorder?,
    onYouTube: (String) -> Unit,
    onPickFile: () -> Unit,
    onRecord: () -> Unit,
    onStopRecording: () -> Unit,
    onCancelRecording: () -> Unit,
    onCancelImport: () -> Unit,
) {
    var link by rememberSaveable { mutableStateOf("") }
    val clipboard = LocalClipboardManager.current
    val busy = import is ImportState.Working || recorder != null
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Text("Get the chords of a song", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
            Text(
                "Paste a YouTube link, or tap Share → Music Helper in the YouTube app.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = link,
                    onValueChange = { link = it },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                    enabled = !busy,
                    placeholder = { Text("https://youtu.be/…") },
                    trailingIcon = {
                        IconButton(enabled = !busy, onClick = { clipboard.getText()?.text?.let { link = it } }) {
                            Icon(Icons.Filled.ContentPaste, "Paste")
                        }
                    },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
                    keyboardActions = KeyboardActions(onGo = { if (link.isNotBlank()) onYouTube(link) }),
                )
                Button(onClick = { onYouTube(link) }, enabled = !busy && link.isNotBlank(), modifier = Modifier.height(56.dp)) {
                    Text("Get chords")
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilledTonalButton(onClick = onPickFile, enabled = !busy) {
                    Icon(Icons.Filled.FolderOpen, null); Spacer(Modifier.width(8.dp)); Text("Open audio file")
                }
                FilledTonalButton(onClick = onRecord, enabled = !busy) {
                    Icon(Icons.Filled.Mic, null); Spacer(Modifier.width(8.dp)); Text("Listen with microphone")
                }
            }
            when {
                recorder != null -> RecordingPanel(recorder, onStopRecording, onCancelRecording)
                import is ImportState.Working -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(import.title, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(import.stage, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        IconButton(onClick = onCancelImport) { Icon(Icons.Filled.Close, "Cancel") }
                    }
                    if (import.progress != null) {
                        LinearProgressIndicator(progress = { import.progress }, modifier = Modifier.fillMaxWidth())
                    } else {
                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    }
                }
            }
        }
    }
}

@Composable
private fun RecordingPanel(recorder: MicRecorder, onStop: () -> Unit, onCancel: () -> Unit) {
    val level by recorder.level.collectAsState()
    val seconds by recorder.seconds.collectAsState()
    val live by recorder.liveChord.collectAsState()
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Box(
            Modifier.size(96.dp).clip(RoundedCornerShape(16.dp)).background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                live?.let { Chord.fromClass(it).name() }?.takeIf { it != "N" } ?: "…",
                style = MaterialTheme.typography.displaySmall, fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
        }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Listening… %d:%02d".format(seconds.toInt() / 60, seconds.toInt() % 60), fontWeight = FontWeight.SemiBold)
            LinearProgressIndicator(progress = { (level * 1.5f).coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth())
            Text(
                "Live guess updates every few seconds. Stop to get the full chord sheet.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Button(onClick = onStop) { Icon(Icons.Filled.Stop, null); Spacer(Modifier.width(6.dp)); Text("Stop") }
        OutlinedButton(onClick = onCancel) { Text("Cancel") }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SongCard(song: SongRecord, onOpen: () -> Unit, onDelete: () -> Unit) {
    Card(
        modifier = Modifier.fillMaxWidth().clip(CardDefaults.shape).combinedClickable(onClick = onOpen, onLongClick = onDelete),
    ) {
        Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f).background(MaterialTheme.colorScheme.surfaceVariant)) {
            if (song.thumbnailUrl != null) {
                AsyncImage(song.thumbnailUrl, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            } else {
                Icon(
                    if (song.source == "mic") Icons.Filled.Mic else Icons.Filled.MusicNote, null,
                    modifier = Modifier.size(48.dp).align(Alignment.Center),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(song.title, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                val meta = listOfNotNull(
                    song.artist.takeIf { it.isNotBlank() },
                    song.key?.name(),
                    "%.0f BPM".format(song.bpm),
                ).joinToString(" · ")
                Text(meta, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            }
            IconButton(onClick = onDelete) { Icon(Icons.Filled.Delete, "Delete", tint = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}
