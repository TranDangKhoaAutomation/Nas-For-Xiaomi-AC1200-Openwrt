package com.trandangkhoa.nas_client

import java.io.Closeable
import java.util.concurrent.ExecutorCompletionService
import java.util.concurrent.Executors
import java.util.concurrent.ExecutionException
import java.util.concurrent.TimeUnit

/** Backpressure keeps at most [limit] files/descriptors in flight, including queued work. */
internal class TransferQueue(limit: Int, private val abort: () -> Unit) : Closeable {
    private val executor = Executors.newFixedThreadPool(limit.coerceIn(1, 4))
    private val completions = ExecutorCompletionService<Unit>(executor)
    private val capacity = limit.coerceIn(1, 4)
    private var pending = 0
    private fun awaitOne() {
        try { completions.take().get() }
        catch (error: ExecutionException) { throw (error.cause ?: error) }
        finally { pending-- }
    }
    fun submit(action: () -> Unit) {
        if (pending == capacity) awaitOne()
        completions.submit(java.util.concurrent.Callable { action() })
        pending++
    }
    fun finish() { while (pending > 0) awaitOne() }
    override fun close() {
        if (pending > 0) abort()
        executor.shutdownNow()
        // Abort closes the SMB transports, so blocked I/O returns before resources are reused.
        check(executor.awaitTermination(35, TimeUnit.SECONDS)) { "Chưa dừng được lượt truyền. Hãy kết nối lại NAS." }
    }
}
