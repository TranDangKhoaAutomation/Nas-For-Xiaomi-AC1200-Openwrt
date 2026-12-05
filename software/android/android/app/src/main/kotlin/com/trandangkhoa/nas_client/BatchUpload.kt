package com.trandangkhoa.nas_client

import android.content.Context
import com.trandangkhoa.bridge.nasnet.Nasnet
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/** Files and their offset ranges share the bounded native I/O budget. */
internal class BatchUpload(private val context: Context) {
    @Volatile private var active: AtomicBoolean? = null
    fun cancel() { active?.set(true) }
    @Synchronized fun run(items: List<*>): Map<String, Any> {
        val cancelled = AtomicBoolean(false)
        val failed = AtomicBoolean(false)
        val saved = AtomicInteger()
        active = cancelled
        TransferSettings.apply(context)
        val batch = Nasnet.beginTransferBatch()
        try {
            require(items.isNotEmpty()) { "Chọn ít nhất một tệp" }
            val inputs = items.map {
                val item = it as Map<*, *>
                val source = item["source"] as String; val path = item["path"] as String
                require(source.isNotBlank() && path.isNotBlank()) { "Chưa chọn được tệp tải lên" }
                source to path
            }
            TransferQueue(TransferSettings.get(context)) { Nasnet.cancelTransfer() }.use { queue ->
                for ((source, path) in inputs) {
                    if (cancelled.get() || failed.get()) break
                    queue.submit {
                        if (!cancelled.get() && !failed.get()) try {
                            Nasnet.upload(source, path)
                            saved.incrementAndGet()
                        } catch (error: Exception) { failed.set(true); Nasnet.cancelTransfer(); throw error }
                    }
                }
                queue.finish()
            }
            return mapOf("saved" to saved.get(), "cancelled" to cancelled.get())
        } catch (error: Exception) {
            if (cancelled.get()) return mapOf("saved" to saved.get(), "cancelled" to true)
            throw IllegalStateException("Đã gửi ${saved.get()}/${items.size} tệp. ${error.message}", error)
        } finally { Nasnet.endTransferBatch(batch); active = null }
    }
}
