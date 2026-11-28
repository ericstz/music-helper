package musichelper.ytsource

import java.io.File

/** PC test tool:  gradlew :ytsource:run --args="<youtube url> <output dir>" */
fun main(args: Array<String>) {
    require(args.isNotEmpty()) { "usage: <youtube url> [output dir]" }
    val track = YouTubeSource.resolve(args[0])
    println("title:    ${track.title}")
    println("uploader: ${track.uploader}")
    println("duration: ${track.durationSec}s  audio: ${track.audioExt} ${track.bitrateKbps} kbps")
    println("thumb:    ${track.thumbnailUrl}")
    if (args.size > 1) {
        val out = File(args[1], "${track.id}.${track.audioExt}")
        out.parentFile.mkdirs()
        var last = -1L
        YouTubeSource.download(track, out) { done, total ->
            val pct = if (total > 0) done * 100 / total else -1
            if (pct / 10 != last / 10) { println("  $pct% ($done / $total bytes)"); last = pct }
        }
        println("saved:    ${out.absolutePath} (${out.length()} bytes)")
    }
}
