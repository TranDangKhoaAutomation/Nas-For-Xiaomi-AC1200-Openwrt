package com.trandangkhoa.nas_client

import java.io.Closeable
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Small random-access reads for thumbnail extraction, never a full-file GET. */
internal class PreviewRangeReader(
    address: String,
    private val byteLimit: Int = 4 * 1024 * 1024,
    timeoutMillis: Long = 8000,
) : Closeable {
    private val url = URL(address).also {
        require(it.protocol == "http" && it.host == "127.0.0.1" && it.port > 0 && it.userInfo == null)
    }
    private val deadline = System.nanoTime() + timeoutMillis * 1_000_000
    @Volatile private var closed = false
    @Volatile private var active: HttpURLConnection? = null
    private var length = -1L
    private var received = 0
    private var requests = 0
    private val blocks = object : LinkedHashMap<Long, ByteArray>(8, .75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<Long, ByteArray>?) = size > 8
    }

    private fun remaining(): Int {
        val millis = (deadline - System.nanoTime()) / 1_000_000
        if (closed || millis <= 0) throw IOException("Preview expired")
        return minOf(3000L, millis).toInt().coerceAtLeast(1)
    }

    private fun connection(method: String): HttpURLConnection {
        if (++requests > 80) throw IOException("Preview request limit")
        return (url.openConnection() as HttpURLConnection).apply {
            instanceFollowRedirects = false
            connectTimeout = remaining()
            readTimeout = remaining()
            requestMethod = method
            setRequestProperty("X-KhoaNAS-Preview", "1")
            setRequestProperty("Accept-Encoding", "identity")
            active = this
        }
    }

    @Synchronized fun size(): Long {
        remaining()
        if (length >= 0) return length
        val request = connection("HEAD")
        try {
            if (request.responseCode != 200) throw IOException("Preview unavailable")
            length = request.getHeaderFieldLong("Content-Length", -1)
            if (length < 0) throw IOException("Preview size missing")
            return length
        } finally { request.disconnect(); active = null }
    }

    @Synchronized fun readAt(position: Long, buffer: ByteArray, offset: Int, count: Int): Int {
        require(position >= 0 && offset >= 0 && count >= 0 && offset <= buffer.size - count)
        if (count == 0) return 0
        remaining()
        val total = size()
        if (position >= total) return -1
        val start = position / BLOCK * BLOCK
        val data = blocks[start] ?: run {
            val amount = minOf(BLOCK.toLong(), total - start).toInt()
            if (amount > byteLimit - received) throw IOException("Preview byte limit")
            val request = connection("GET")
            request.setRequestProperty("Range", "bytes=$start-${start + amount - 1}")
            try {
                if (request.responseCode != 206 ||
                    request.getHeaderField("Content-Range") != "bytes $start-${start + amount - 1}/$total") {
                    throw IOException("Preview range refused")
                }
                val bytes = ByteArray(amount)
                request.inputStream.use { input ->
                    var cursor = 0
                    while (cursor < amount) {
                        request.readTimeout = remaining()
                        val read = input.read(bytes, cursor, amount - cursor)
                        if (read < 0) throw IOException("Preview truncated")
                        received += read
                        cursor += read
                    }
                }
                blocks[start] = bytes
                bytes
            } finally { request.disconnect(); active = null }
        }
        val begin = (position - start).toInt()
        val copied = minOf(count, data.size - begin)
        data.copyInto(buffer, offset, begin, begin + copied)
        return copied
    }

    override fun close() { closed = true; active?.disconnect() }

    companion object { private const val BLOCK = 64 * 1024 }
}
