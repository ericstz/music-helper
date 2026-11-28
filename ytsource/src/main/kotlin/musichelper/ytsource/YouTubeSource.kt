package musichelper.ytsource

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.schabi.newpipe.extractor.MediaFormat
import org.schabi.newpipe.extractor.NewPipe
import org.schabi.newpipe.extractor.ServiceList
import org.schabi.newpipe.extractor.downloader.Downloader
import org.schabi.newpipe.extractor.downloader.Response
import org.schabi.newpipe.extractor.exceptions.ReCaptchaException
import org.schabi.newpipe.extractor.services.youtube.YoutubeParsingHelper
import org.schabi.newpipe.extractor.stream.AudioStream
import org.schabi.newpipe.extractor.stream.AudioTrackType
import org.schabi.newpipe.extractor.stream.DeliveryMethod
import org.schabi.newpipe.extractor.stream.StreamInfo
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/** A YouTube video resolved to a downloadable audio-only stream. */
data class YtTrack(
    val id: String,
    val pageUrl: String,
    val title: String,
    val uploader: String,
    val durationSec: Long,
    val thumbnailUrl: String?,
    val audioUrl: String,
    /** "m4a" (AAC) or "webm" (Opus). */
    val audioExt: String,
    val bitrateKbps: Int,
)

/**
 * Resolves YouTube links with NewPipeExtractor and downloads the audio the way the
 * NewPipe app does (POST requests with a `range=` URL parameter, in chunks).
 *
 * Note: downloading from YouTube is against YouTube's Terms of Service. This is
 * for personal use; it may break when YouTube changes, which usually means updating
 * the NewPipeExtractor version in ytsource/build.gradle.kts.
 */
object YouTubeSource {
    // same desktop user agent as the NewPipe app
    const val USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:153.0) Gecko/20100101 Firefox/153.0"
    private const val CHUNK = 1L shl 20 // 1 MiB

    val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .build()
    }

    @Volatile private var initialized = false

    @Synchronized
    fun init() {
        if (!initialized) {
            NewPipe.init(OkHttpDownloader(client))
            initialized = true
        }
    }

    /** Pulls a YouTube URL out of arbitrary shared text ("Check this out https://youtu.be/..."). */
    fun extractUrl(text: String): String? =
        Regex("""https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/\S+""").find(text)?.value
            ?.trimEnd('.', ',', ')', '"', '\'')

    /** Blocking network call. */
    fun resolve(url: String): YtTrack {
        init()
        val info = StreamInfo.getInfo(ServiceList.YouTube, url)
        val stream = pickAudio(info.audioStreams)
            ?: throw IOException("No downloadable audio stream found for this video")
        val thumb = info.thumbnails.maxByOrNull { it.width.coerceAtLeast(0) * it.height.coerceAtLeast(0) }?.url
        return YtTrack(
            id = info.id,
            pageUrl = info.url,
            title = info.name,
            uploader = info.uploaderName ?: "",
            durationSec = info.duration,
            thumbnailUrl = thumb,
            audioUrl = stream.content,
            audioExt = if (stream.format == MediaFormat.M4A) "m4a" else "webm",
            bitrateKbps = stream.averageBitrate.coerceAtLeast(stream.bitrate / 1000),
        )
    }

    /** Prefer the original-language track, progressive HTTP, AAC (44.1 kHz: no resampling). */
    private fun pickAudio(streams: List<AudioStream>): AudioStream? {
        val usable = streams.filter { it.isUrl && it.deliveryMethod == DeliveryMethod.PROGRESSIVE_HTTP }
        val original = usable.filter { it.audioTrackType == null || it.audioTrackType == AudioTrackType.ORIGINAL }
            .ifEmpty { usable }
        return original.filter { it.format == MediaFormat.M4A }.maxByOrNull { it.averageBitrate }
            ?: original.maxByOrNull { it.averageBitrate }
    }

    /** Download the audio stream to [dest]. [progress] gets (bytesDone, bytesTotal or -1). */
    fun download(track: YtTrack, dest: File, progress: (Long, Long) -> Unit = { _, _ -> }) {
        init()
        val total = Regex("[?&]clen=(\\d+)").find(track.audioUrl)?.groupValues?.get(1)?.toLong() ?: -1L
        val tmp = File(dest.path + ".part")
        tmp.outputStream().buffered().use { out ->
            var pos = 0L
            var requestNumber = 0
            while (total < 0 || pos < total) {
                val end = if (total > 0) minOf(total, pos + CHUNK) - 1 else pos + CHUNK - 1
                val url = "${track.audioUrl}&range=$pos-$end&rn=${requestNumber++}"
                val req = Request.Builder()
                    .url(url)
                    .post(byteArrayOf(0x78, 0).toRequestBody())
                    .header("User-Agent", if (YoutubeParsingHelper.isVisionOsStreamingUrl(url))
                        YoutubeParsingHelper.getVisionOsUserAgent(null) else USER_AGENT)
                    .header("Accept-Encoding", "identity")
                    .apply {
                        if (YoutubeParsingHelper.isWebStreamingUrl(url)) {
                            header("Origin", "https://www.youtube.com")
                            header("Referer", "https://www.youtube.com")
                            header("Sec-Fetch-Dest", "empty")
                            header("Sec-Fetch-Mode", "cors")
                            header("Sec-Fetch-Site", "cross-site")
                        }
                    }
                    .build()
                val bytes = client.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) throw IOException("Download failed: HTTP ${resp.code}")
                    resp.body?.bytes() ?: ByteArray(0)
                }
                out.write(bytes)
                pos += bytes.size
                progress(pos, total)
                if (bytes.isEmpty() || (total < 0 && bytes.size < CHUNK)) break
            }
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) throw IOException("Could not move download to $dest")
    }
}

/** NewPipeExtractor HTTP client on OkHttp (port of NewPipe's DownloaderImpl). */
private class OkHttpDownloader(private val client: OkHttpClient) : Downloader() {
    override fun execute(request: org.schabi.newpipe.extractor.downloader.Request): Response {
        val body = request.dataToSend()?.toRequestBody()
        val builder = Request.Builder()
            .method(request.httpMethod(), body)
            .url(request.url())
            .addHeader("User-Agent", YouTubeSource.USER_AGENT)
        for ((name, values) in request.headers()) {
            builder.removeHeader(name)
            for (v in values) builder.addHeader(name, v)
        }
        client.newCall(builder.build()).execute().use { resp ->
            if (resp.code == 429) throw ReCaptchaException("reCaptcha challenge requested", request.url())
            return Response(
                resp.code,
                resp.message,
                resp.headers.toMultimap(),
                resp.body?.string(),
                resp.request.url.toString(),
            )
        }
    }
}
