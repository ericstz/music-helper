package musichelper.app.data

import android.content.Context
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import musichelper.engine.Analysis
import musichelper.engine.Key
import java.io.File

/** One analyzed song, stored as JSON in filesDir/songs/<id>.json. */
@Serializable
data class SongRecord(
    val id: String,
    val title: String,
    val artist: String = "",
    /** "youtube", "file" or "mic". */
    val source: String,
    val sourceUrl: String? = null,
    val thumbnailUrl: String? = null,
    /** File name inside filesDir/audio. */
    val audioFile: String,
    val createdAt: Long,
    val durationSec: Double,
    val bpm: Double,
    val keyTonic: Int? = null,
    val keyMinor: Boolean = false,
    val beats: DoubleArray,
    val beatChords: IntArray,
    val downbeatPhase: Int,
    val frameChords: IntArray,
    // user settings, remembered per song
    val transpose: Int = 0,
    val capo: Int = 0,
) {
    val key: Key? get() = keyTonic?.let { Key(it, keyMinor) }

    fun analysis() = Analysis(durationSec, bpm, beats, beatChords, downbeatPhase, frameChords, key)

    companion object {
        fun from(
            id: String, title: String, artist: String, source: String, sourceUrl: String?,
            thumbnailUrl: String?, audioFile: String, a: Analysis,
        ) = SongRecord(
            id = id, title = title, artist = artist, source = source, sourceUrl = sourceUrl,
            thumbnailUrl = thumbnailUrl, audioFile = audioFile, createdAt = System.currentTimeMillis(),
            durationSec = a.durationSec, bpm = a.bpm, keyTonic = a.key?.tonic, keyMinor = a.key?.minor ?: false,
            beats = a.beats, beatChords = a.beatChords, downbeatPhase = a.downbeatPhase, frameChords = a.frameChords,
        )
    }
}

class SongStore(context: Context) {
    private val songsDir = File(context.filesDir, "songs").apply { mkdirs() }
    val audioDir = File(context.filesDir, "audio").apply { mkdirs() }
    private val json = Json { ignoreUnknownKeys = true }

    fun list(): List<SongRecord> = songsDir.listFiles { f -> f.extension == "json" }.orEmpty()
        .mapNotNull { runCatching { json.decodeFromString<SongRecord>(it.readText()) }.getOrNull() }
        .sortedByDescending { it.createdAt }

    fun get(id: String): SongRecord? = File(songsDir, "$id.json").takeIf { it.exists() }
        ?.let { runCatching { json.decodeFromString<SongRecord>(it.readText()) }.getOrNull() }

    fun save(song: SongRecord) {
        val tmp = File(songsDir, "${song.id}.json.tmp")
        tmp.writeText(json.encodeToString(SongRecord.serializer(), song))
        tmp.renameTo(File(songsDir, "${song.id}.json"))
    }

    fun delete(song: SongRecord) {
        File(songsDir, "${song.id}.json").delete()
        audioFile(song).delete()
    }

    fun audioFile(song: SongRecord) = File(audioDir, song.audioFile)
}
