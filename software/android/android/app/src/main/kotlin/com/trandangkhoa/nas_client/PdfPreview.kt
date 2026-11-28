package com.trandangkhoa.nas_client

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URI
import java.util.UUID
import kotlin.math.sqrt

/** PDFs stay in the application's private cache and are deleted on close. */
class PdfPreview(cacheDir: File) {
    private val folder = File(cacheDir, "pdf-preview").apply { mkdirs() }
    private data class Document(
        val file: File, val descriptor: ParcelFileDescriptor, val renderer: PdfRenderer,
    ) {
        fun close() {
            try { renderer.close() } finally {
                try { descriptor.close() } finally { file.delete() }
            }
        }
    }
    private val documents = mutableMapOf<String, Document>()
    private var closed = false

    init {
        // Remove only previews left by a previous process that Android killed.
        folder.listFiles()?.filter { it.isFile && it.extension == "pdf" }?.forEach { it.delete() }
    }

    fun open(url: String): Map<String, Any> {
        val uri = URI(url)
        require(uri.scheme == "http" && uri.host == "127.0.0.1" &&
            uri.port in 1..65535 && uri.userInfo == null &&
            uri.path.split('/').filter { it.isNotEmpty() }.size == 2) {
            "Đường dẫn PDF không hợp lệ"
        }
        val file = File(folder, UUID.randomUUID().toString() + ".pdf")
        val connection = uri.toURL().openConnection() as HttpURLConnection
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 5000
        connection.readTimeout = 10000
        var descriptor: ParcelFileDescriptor? = null
        var renderer: PdfRenderer? = null
        try {
            val limit = 32L * 1024 * 1024
            require(connection.responseCode == 200) { "Không đọc được PDF từ NAS" }
            require(connection.contentLengthLong <= limit) { "PDF vượt quá 32 MiB để xem trong app" }
            val deadline = System.nanoTime() + 30_000_000_000L
            connection.inputStream.use { input ->
                file.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024)
                    var total = 0L
                    while (true) {
                        check(!Thread.currentThread().isInterrupted && System.nanoTime() < deadline) {
                            "Quá thời gian đọc PDF"
                        }
                        val read = input.read(buffer)
                        if (read < 0) break
                        total += read
                        require(total <= limit) { "PDF vượt quá 32 MiB để xem trong app" }
                        output.write(buffer, 0, read)
                    }
                }
            }
            val openedDescriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
            descriptor = openedDescriptor
            val openedRenderer = PdfRenderer(openedDescriptor)
            renderer = openedRenderer
            require(openedRenderer.pageCount in 1..2000) { "PDF có quá nhiều trang" }
            synchronized(this) {
                check(!closed && documents.size < 2) { "Hãy đóng PDF đang mở trước" }
                val id = UUID.randomUUID().toString()
                documents[id] = Document(file, openedDescriptor, openedRenderer)
                return mapOf("id" to id, "pages" to openedRenderer.pageCount)
            }
        } catch (error: Exception) {
            try { renderer?.close() } finally {
                try { descriptor?.close() } finally { file.delete() }
            }
            // Do not include URL tokens or document contents in channel errors.
            throw IllegalStateException("Chưa mở được PDF. Kiểm tra kết nối, mật khẩu hoặc giới hạn 32 MiB.")
        } finally {
            connection.disconnect()
        }
    }

    @Synchronized
    fun page(id: String, index: Int, requestedWidth: Int): ByteArray {
        val document = documents[id] ?: error("PDF đã đóng")
        require(index in 0 until document.renderer.pageCount) { "Trang PDF không hợp lệ" }
        document.renderer.openPage(index).use { page ->
            val width = requestedWidth.coerceIn(320, 1400)
            val ratio = page.height.toDouble() / page.width.coerceAtLeast(1)
            val rawHeight = (width * ratio).coerceAtLeast(1.0)
            val scale = minOf(1.0, 4096.0 / rawHeight,
                sqrt(3_000_000.0 / (width * rawHeight)))
            val bitmap = Bitmap.createBitmap(
                (width * scale).toInt().coerceAtLeast(1),
                (rawHeight * scale).toInt().coerceAtLeast(1), Bitmap.Config.ARGB_8888,
            )
            try {
                bitmap.eraseColor(Color.WHITE)
                page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                return ByteArrayOutputStream().use { output ->
                    bitmap.compress(Bitmap.CompressFormat.PNG, 100, output)
                    output.toByteArray()
                }
            } finally { bitmap.recycle() }
        }
    }

    @Synchronized
    fun close(id: String) { documents.remove(id)?.close() }

    @Synchronized
    fun closeAll() {
        closed = true
        documents.values.forEach { try { it.close() } catch (_: Exception) {} }
        documents.clear()
    }
}
