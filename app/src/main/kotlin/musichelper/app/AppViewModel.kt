package musichelper.app

import android.app.Application
import android.net.Uri
import android.provider.OpenableColumns
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import musichelper.app.audio.AudioDecoder
import musichelper.app.audio.MicRecorder
import musichelper.app.data.SongRecord
import musichelper.app.data.SongStore
import musichelper.engine.ChordAnalyzer
import musichelper.engine.ChordCnn
import musichelper.engine.Crf
import musichelper.ytsource.YouTubeSource
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

sealed interface ImportState {
    data object Idle : ImportState
    data class Working(val title: String, val stage: String, val progress: Float?) : ImportState
    data class Failed(val message: String) : ImportState
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    val store = SongStore(app)

    private val _songs = MutableStateFlow(store.list())
    val songs: StateFlow<List<SongRecord>> = _songs

    private val _import = MutableStateFlow<ImportState>(ImportState.Idle)
    val import: StateFlow<ImportState> = _import

    private val _openSong = MutableStateFlow<SongRecord?>(null)
    val openSong: StateFlow<SongRecord?> = _openSong

    private val _recorder = MutableStateFlow<MicRecorder?>(null)
    val recorder: StateFlow<MicRecorder?> = _recorder

    private var job: Job? = null

    /** Model loading takes ~1 s; done once, lazily, off the main thread. */
    private val analyzer: ChordAnalyzer by lazy {
        val assets = getApplication<Application>().assets
        ChordAnalyzer(
            ChordCnn(assets.open("chord_cnn.onnx").use { it.readBytes() }),
            Crf(assets.open("chord_crf.bin").use { it.readBytes() }),
        )
    }

    val isBusy get() = job?.isActive == true

    fun open(song: SongRecord?) { _openSong.value = song }

    fun dismissError() { if (_import.value is ImportState.Failed) _import.value = ImportState.Idle }

    fun cancelImport() {
        job?.cancel()
        _import.value = ImportState.Idle
    }

    fun delete(song: SongRecord) {
        store.delete(song)
        refresh()
    }

    fun updateSong(song: SongRecord) {
        store.save(song)
        if (_openSong.value?.id == song.id) _openSong.value = song
        refresh()
    }

    private fun refresh() { _songs.value = store.list() }

    // ------------------------------------------------------------------ YouTube
    fun importYouTube(text: String) {
        val url = YouTubeSource.extractUrl(text) ?: text.trim()
        if (url.isBlank()) return
        launchImport("YouTube") {
            stage("Looking up the video…", null)
            val track = withContext(Dispatchers.IO) { YouTubeSource.resolve(url) }
            val id = "yt_${track.id}"
            store.get(id)?.let { existing -> _openSong.value = existing; return@launchImport }
            title(track.title)
            val audio = File(store.audioDir, "$id.${track.audioExt}")
            stage("Downloading audio…", 0f)
            withContext(Dispatchers.IO) {
                YouTubeSource.download(track, audio) { done, total ->
                    if (total > 0) stage("Downloading audio…", done.toFloat() / total)
                }
            }
            analyzeAndSave(audio) { a ->
                SongRecord.from(id, track.title, track.uploader, "youtube", track.pageUrl, track.thumbnailUrl, audio.name, a)
            }
        }
    }

    // --------------------------------------------------------------- local file
    fun importFile(uri: Uri) {
        launchImport("Audio file") {
            val ctx = getApplication<Application>()
            val name = ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { c -> if (c.moveToFirst()) c.getString(0) else null } ?: "Audio file"
            title(name.substringBeforeLast('.'))
            val id = "file_${System.currentTimeMillis()}"
            val ext = name.substringAfterLast('.', "audio").lowercase().take(5)
            val audio = File(store.audioDir, "$id.$ext")
            stage("Copying…", null)
            withContext(Dispatchers.IO) {
                ctx.contentResolver.openInputStream(uri)!!.use { input -> audio.outputStream().use { input.copyTo(it) } }
            }
            analyzeAndSave(audio) { a ->
                SongRecord.from(id, name.substringBeforeLast('.'), "", "file", null, null, audio.name, a)
            }
        }
    }

    // --------------------------------------------------------------- microphone
    fun startRecording() {
        if (_recorder.value != null || isBusy) return
        viewModelScope.launch {
            try {
                val rec = withContext(Dispatchers.Default) { MicRecorder(analyzer) } // loads the model if needed
                rec.start(viewModelScope)
                _recorder.value = rec
            } catch (e: Exception) {
                _import.value = ImportState.Failed(e.message ?: e.toString())
            }
        }
    }

    fun cancelRecording() {
        _recorder.value?.cancel()
        _recorder.value = null
    }

    fun stopRecording() {
        val rec = _recorder.value ?: return
        _recorder.value = null
        val title = "Recording " + SimpleDateFormat("MMM d, HH:mm", Locale.getDefault()).format(Date())
        launchImport(title) {
            val signal = rec.stop()
            if (signal.size < 44100 * 3) error("Recording is too short (need at least 3 seconds)")
            val id = "mic_${System.currentTimeMillis()}"
            val audio = File(store.audioDir, "$id.wav")
            stage("Saving recording…", null)
            withContext(Dispatchers.IO) { MicRecorder.writeWav(signal, audio) }
            val a = analyze(signal)
            save(SongRecord.from(id, title, "", "mic", null, null, audio.name, a))
        }
    }

    // ------------------------------------------------------------------ helpers
    private var currentTitle = ""

    private fun title(t: String) { currentTitle = t; stage((_import.value as? ImportState.Working)?.stage ?: "", null) }

    private fun stage(stage: String, progress: Float?) {
        _import.value = ImportState.Working(currentTitle, stage, progress)
    }

    private fun launchImport(title: String, block: suspend () -> Unit) {
        if (isBusy) return
        currentTitle = title
        job = viewModelScope.launch {
            try {
                block()
                _import.value = ImportState.Idle
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                _import.value = ImportState.Failed(friendlyError(e))
            }
        }
    }

    private suspend fun analyzeAndSave(audio: File, makeRecord: (musichelper.engine.Analysis) -> SongRecord) {
        stage("Decoding audio…", 0f)
        val signal = withContext(Dispatchers.Default) { AudioDecoder.decode(audio) { stage("Decoding audio…", it) } }
        val a = analyze(signal)
        save(makeRecord(a))
    }

    private suspend fun analyze(signal: FloatArray) = withContext(Dispatchers.Default) {
        stage("Loading chord model…", null)
        val an = analyzer
        an.analyze(signal) { s, f -> stage("$s…", f) }
    }

    private fun save(record: SongRecord) {
        store.save(record)
        refresh()
        _openSong.value = record
    }

    private fun friendlyError(e: Throwable): String {
        val msg = e.message ?: e.javaClass.simpleName
        return when {
            e is java.net.UnknownHostException -> "No internet connection."
            e.javaClass.name.contains("ReCaptcha") -> "YouTube is asking for a captcha (too many requests). Try again later."
            e.javaClass.name.contains("ContentNotAvailable") || e.javaClass.name.contains("AgeRestricted") ->
                "This video isn't available for download: $msg"
            e.javaClass.name.startsWith("org.schabi.newpipe") ->
                "Couldn't read this YouTube video ($msg). If this keeps happening, YouTube changed something and NewPipeExtractor needs an update."
            else -> msg
        }
    }

    override fun onCleared() {
        _recorder.value?.cancel()
    }
}
