package com.trandangkhoa.nas_client

import java.io.Closeable
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Reads a JPEG's embedded preview before requesting the remaining original bytes. */
internal class ImagePreviewReader(address: String, timeoutMillis: Long = 12000,
                                  private val preferEmbedded: Boolean = true) : Closeable {
    private val url = URL(address).also {
        require(it.protocol == "http" && it.host == "127.0.0.1" && it.port > 0 && it.userInfo == null)
    }
    private val deadline = System.nanoTime() + timeoutMillis * 1_000_000
    @Volatile private var closed = false
    @Volatile private var active: HttpURLConnection? = null

    private fun remaining(): Int {
        val millis = (deadline - System.nanoTime()) / 1_000_000
        if (closed || millis <= 0) throw IOException("Preview expired")
        return minOf(4000L, millis).toInt().coerceAtLeast(1)
    }

    fun read(acceptEmbedded: (ByteArray) -> Boolean = { true }): ByteArray {
        if (!preferEmbedded) return range(0, MAX_IMAGE_BYTES - 1, maxTotal = MAX_IMAGE_BYTES).bytes
        val first = range(0, PREFIX_BYTES - 1L)
        JpegEmbeddedPreview.extract(first.bytes)?.let { if (acceptEmbedded(it)) return it }
        if (first.total > MAX_IMAGE_BYTES) throw IOException("Image too large")
        if (first.bytes.size.toLong() == first.total) return first.bytes
        val rest = range(first.bytes.size.toLong(), first.total - 1)
        if (rest.total != first.total || rest.modified != first.modified) throw IOException("Preview changed")
        return first.bytes + rest.bytes
    }

    private data class Part(val bytes: ByteArray, val total: Long, val modified: String?)

    private fun range(start: Long, end: Long, maxTotal: Long? = null): Part {
        val request = (url.openConnection() as HttpURLConnection).apply {
            instanceFollowRedirects = false
            connectTimeout = remaining()
            readTimeout = remaining()
            setRequestProperty("Range", "bytes=$start-$end")
            setRequestProperty("X-KhoaNAS-Preview", "1")
            setRequestProperty("Accept-Encoding", "identity")
        }
        active = request
        try {
            remaining()
            if (request.responseCode != 206) throw IOException("Preview range refused")
            val match = Regex("bytes (\\d+)-(\\d+)/(\\d+)")
                .matchEntire(request.getHeaderField("Content-Range") ?: "")
                ?: throw IOException("Preview range missing")
            val from = match.groupValues[1].toLongOrNull() ?: throw IOException("Preview range invalid")
            val last = match.groupValues[2].toLongOrNull() ?: throw IOException("Preview range invalid")
            val total = match.groupValues[3].toLongOrNull() ?: throw IOException("Preview size invalid")
            if (total < 1 || from != start || last != minOf(end, total - 1) || last < from) {
                throw IOException("Preview range invalid")
            }
            if (maxTotal != null && total > maxTotal) throw IOException("Image too large")
            if (last - from + 1 > MAX_IMAGE_BYTES) throw IOException("Preview byte limit")
            val amount = (last - from + 1).toInt()
            if (request.contentLengthLong != amount.toLong()) throw IOException("Preview length invalid")
            val bytes = ByteArray(amount)
            request.inputStream.use { input ->
                var offset = 0
                while (offset < amount) {
                    request.readTimeout = remaining()
                    val count = input.read(bytes, offset, minOf(16384, amount - offset))
                    if (count < 0) throw IOException("Preview truncated")
                    offset += count
                }
            }
            remaining()
            return Part(bytes, total, request.getHeaderField("Last-Modified"))
        } finally {
            request.disconnect()
            active = null
        }
    }

    override fun close() { closed = true; active?.disconnect() }

    companion object {
        const val PREFIX_BYTES = 128 * 1024
        const val MAX_IMAGE_BYTES = 12L * 1024 * 1024
    }
}

/** TIFF offsets are untrusted and must remain inside this JPEG APP1 segment. */
internal object JpegEmbeddedPreview {
    fun extract(bytes: ByteArray): ByteArray? {
        fun u8(i: Int) = bytes[i].toInt() and 255
        if (bytes.size < 4 || u8(0) != 255 || u8(1) != 216) return null
        var cursor = 2
        while (cursor + 4 <= bytes.size) {
            if (u8(cursor) != 255) return null
            while (cursor < bytes.size && u8(cursor) == 255) cursor++
            if (cursor >= bytes.size) return null
            val marker = u8(cursor++)
            if (marker == 218 || marker == 217) return null
            if (marker == 1 || marker in 208..215) continue
            if (cursor + 2 > bytes.size) return null
            val length = (u8(cursor) shl 8) or u8(cursor + 1)
            if (length < 2 || length > bytes.size - cursor) return null
            val segmentEnd = cursor + length
            val exif = cursor + 2
            if (marker == 225 && length >= 16 &&
                bytes.copyOfRange(exif, exif + 6).contentEquals(byteArrayOf(69, 120, 105, 102, 0, 0))) {
                val base = exif + 6
                val little = u8(base) == 73 && u8(base + 1) == 73
                if (!little && !(u8(base) == 77 && u8(base + 1) == 77)) return null
                fun number(offset: Long, count: Int): Long? {
                    if (offset < 0 || offset > (segmentEnd - base - count).toLong()) return null
                    val at = base + offset.toInt()
                    var value = 0L
                    for (i in 0 until count) {
                        val index = if (little) at + count - i - 1 else at + i
                        value = (value shl 8) or u8(index).toLong()
                    }
                    return value
                }
                if (number(2, 2) != 42L) return null
                val first = number(4, 4) ?: return null
                if (first < 8) return null
                val count = number(first, 2) ?: return null
                if (count > 256) return null
                val second = number(first + 2 + count * 12, 4) ?: return null
                if (second < 8 || second == first) return null
                val entries = number(second, 2) ?: return null
                if (entries > 256) return null
                var start: Long? = null
                var size: Long? = null
                for (i in 0 until entries.toInt()) {
                    val at = second + 2 + i * 12
                    val tag = number(at, 2) ?: return null
                    val type = number(at + 2, 2) ?: return null
                    val values = number(at + 4, 4) ?: return null
                    if ((tag == 513L || tag == 514L) && type == 4L && values == 1L) {
                        val value = number(at + 8, 4) ?: return null
                        if (tag == 513L) start = value else size = value
                    }
                }
                val offset = start ?: return null
                val amount = size ?: return null
                if (amount !in 4..65535 || offset < second + 2 + entries * 12 + 4 ||
                    offset > segmentEnd.toLong() - base - amount) return null
                val from = base + offset.toInt()
                val to = from + amount.toInt()
                if (u8(from) != 255 || u8(from + 1) != 216 || u8(to - 2) != 255 || u8(to - 1) != 217) return null
                return bytes.copyOfRange(from, to)
            }
            cursor = segmentEnd
        }
        return null
    }
}
