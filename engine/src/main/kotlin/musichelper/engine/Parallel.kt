package musichelper.engine

import java.util.concurrent.Executors
import java.util.concurrent.Future

/** Run [block] over [0, n) split into contiguous chunks, one per CPU core. */
internal fun parallelChunks(n: Int, block: (from: Int, to: Int) -> Unit) {
    val threads = Runtime.getRuntime().availableProcessors().coerceIn(1, 8)
    if (n < 64 || threads == 1) {
        block(0, n)
        return
    }
    val pool = Executors.newFixedThreadPool(threads)
    try {
        val chunk = (n + threads - 1) / threads
        val futures = ArrayList<Future<*>>()
        var from = 0
        while (from < n) {
            val to = minOf(n, from + chunk)
            val f = from
            futures += pool.submit { block(f, to) }
            from = to
        }
        futures.forEach { it.get() }
    } finally {
        pool.shutdown()
    }
}
