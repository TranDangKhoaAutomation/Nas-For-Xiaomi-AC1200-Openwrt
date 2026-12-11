package com.trandangkhoa.nas_client

import android.app.Activity
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import com.trandangkhoa.bridge.nasnet.Nasnet
import io.flutter.plugin.common.MethodChannel
import java.util.Locale
import java.util.concurrent.Executor
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

internal object ExportNames {
    fun valid(name: String) = name.isNotBlank() && name !in listOf(".", "..") &&
        name.none { it == '/' || it == '\\' || it.code < 32 }
    fun unique(name: String, used: Set<String>): String {
        require(valid(name)) { "Tên tệp không hợp lệ" }
        val dot = name.lastIndexOf('.').takeIf { it > 0 } ?: name.length
        var result = name; var suffix = 1
        while (result.lowercase(Locale.ROOT) in used) {
            result = name.substring(0, dot) + " (${suffix++})" + name.substring(dot)
        }
        return result
    }
}

/** One folder picker, then bounded parallel streaming into newly created documents. */
internal class BatchDownload(private val activity: Activity, private val executor: Executor) {
    private data class Item(val path: String, val name: String, val modified: Long = 0, val taken: Long = 0)
    private class Job(val items: List<Item>, val reply: MethodChannel.Result) {
        val cancelled = AtomicBoolean(false)
        val failed = AtomicBoolean(false)
    }
    private val main = Handler(Looper.getMainLooper())
    private var pending: Job? = null
    @Volatile private var active: Job? = null
    fun begin(raw: List<*>, reply: MethodChannel.Result) {
        if (pending != null || active != null) { reply.error("BUSY", "Đang tải các tệp đã chọn", null); return }
        try {
            require(raw.isNotEmpty()) { "Chọn ít nhất một tệp" }
            val items = raw.map {
                val value = it as Map<*, *>
                val path = value["path"] as String
                val metadata = value["metadata"] as? Map<*, *>
                val originalName = (metadata?.get("originalName") as? String) ?: (value["originalName"] as? String)
                val name = originalName?.takeIf { ExportNames.valid(it) } ?: (value["name"] as String)
                require(path.isNotBlank() && ExportNames.valid(name)) { "Tên tệp không hợp lệ" }
                val modified = ((metadata?.get("modifiedMillis") as? Number) ?: (value["modifiedMillis"] as? Number))?.toLong() ?: 0L
                val taken = ((metadata?.get("takenMillis") as? Number) ?: (value["takenMillis"] as? Number))?.toLong() ?: 0L
                Item(path, name, modified, taken)
            }
            pending = Job(items, reply)
            activity.startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            }, 6230)
        } catch (error: Exception) {
            pending = null
            reply.error("EXPORT", error.message ?: "Chưa chọn được nơi lưu", null)
        }
    }
    fun cancel() { active?.cancelled?.set(true); pending?.cancelled?.set(true) }
    fun close() {
        cancel()
        if (active != null) Nasnet.cancelTransfer()
        pending?.reply?.success(mapOf("saved" to 0, "cancelled" to true))
        pending = null
    }
    fun onResult(request: Int, result: Int, intent: Intent?): Boolean {
        if (request != 6230) return false
        val job = pending ?: return true
        pending = null
        val tree = intent?.data
        if (result != Activity.RESULT_OK || tree == null || job.cancelled.get()) {
            job.reply.success(mapOf("saved" to 0, "cancelled" to true)); return true
        }
        active = job
        executor.execute { save(job, tree) }
        return true
    }
    private fun save(job: Job, tree: Uri) {
        val saved = AtomicInteger()
        var batch = ""
        var reply: () -> Unit = {}
        try {
            TransferSettings.apply(activity)
            batch = Nasnet.beginTransferBatch()
            val resolver = activity.contentResolver
            val parentID = DocumentsContract.getTreeDocumentId(tree)
            val parent = DocumentsContract.buildDocumentUriUsingTree(tree, parentID)
            val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentID)
            val names = mutableSetOf<String>(); val ids = mutableSetOf(parentID)
            resolver.query(children, arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { cursor ->
                while (cursor.moveToNext()) { ids.add(cursor.getString(0)); names.add(cursor.getString(1).lowercase(Locale.ROOT)) }
            } ?: throw IllegalStateException("Chưa đọc được thư mục đích")
            TransferQueue(TransferSettings.get(activity)) { Nasnet.cancelTransfer() }.use { queue ->
            for (item in job.items) {
                if (job.cancelled.get() || job.failed.get()) break
                queue.submit {
                if (!job.cancelled.get() && !job.failed.get()) try {
                val output = synchronized(names) {
                val name = ExportNames.unique(item.name, names)
                val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase(Locale.ROOT)) ?: "application/octet-stream"
                val output = DocumentsContract.createDocument(resolver, parent, mime, name)
                    ?: throw IllegalStateException("Chưa tạo được tệp đích")
                // Never open or delete an existing document returned by a provider.
                val id = DocumentsContract.getDocumentId(output)
                check(id !in ids) { "Nơi lưu trả lại tệp đã có; đã dừng để tránh ghi đè" }
                ids.add(id); names.add(name.lowercase(Locale.ROOT))
                output
                }
                try {
                    if (job.cancelled.get() || job.failed.get()) throw InterruptedException("Đã dừng tải")
                    resolver.openFileDescriptor(output, "w")!!.use { descriptor ->
                        val fd = ParcelFileDescriptor.dup(descriptor.fileDescriptor).detachFd()
                        Nasnet.downloadFD(item.path, fd.toLong())
                    }
                    applyMetadata(resolver, output, item)
                    saved.incrementAndGet()
                } catch (error: Exception) {
                    try { DocumentsContract.deleteDocument(resolver, output) } catch (_: Exception) { }
                    throw error
                }
                } catch (error: Exception) { job.failed.set(true); Nasnet.cancelTransfer(); throw error }
                }
            }
            queue.finish()
            }
            reply = { job.reply.success(mapOf("saved" to saved.get(), "cancelled" to job.cancelled.get())) }
        } catch (error: Exception) {
            reply = if (job.cancelled.get()) { { job.reply.success(mapOf("saved" to saved.get(), "cancelled" to true)) } }
            else { { job.reply.error("EXPORT", error.message, mapOf("kind" to "batchDownload", "saved" to saved.get(), "total" to job.items.size)) } }
        } finally { if (batch.isNotEmpty()) Nasnet.endTransferBatch(batch); active = null }
        main.post { reply() }
    }

    private fun applyMetadata(resolver: android.content.ContentResolver, uri: Uri, item: Item) {
        if (item.modified <= 0 && item.taken <= 0) return
        if (item.modified > 0) try {
            resolver.update(uri, ContentValues().apply {
                put(DocumentsContract.Document.COLUMN_LAST_MODIFIED, item.modified)
            }, null, null)
        } catch (_: Exception) { /* SAF providers may not allow restoring modified time. */ }
        if (item.taken > 0) try {
            resolver.update(uri, ContentValues().apply {
                put(MediaStore.Images.ImageColumns.DATE_TAKEN, item.taken)
            }, null, null)
        } catch (_: Exception) { /* Embedded capture time is already preserved in the raw media bytes. */ }
    }
}
