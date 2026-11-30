package com.trandangkhoa.nas_client

import java.io.IOException
import java.net.ServerSocket
import java.net.InetAddress
import java.util.Collections
import org.junit.Assert.*
import org.junit.Test

class PreviewRangeReaderTest {
    private fun fixture(ignoreRange: Boolean = false, block: (String, MutableList<String>) -> Unit) {
        val data = ByteArray(1024 * 1024) { (it % 251).toByte() }
        val ranges = Collections.synchronizedList(mutableListOf<String>())
        val server = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val worker = Thread {
            while (!server.isClosed) {
                try {
                    server.accept().use { socket ->
                        socket.soTimeout = 2000
                        val input = socket.getInputStream().bufferedReader()
                        val method = input.readLine().substringBefore(' ')
                        val headers = mutableMapOf<String, String>()
                        while (true) {
                            val line = input.readLine() ?: break
                            if (line.isEmpty()) break
                            headers[line.substringBefore(':').lowercase()] = line.substringAfter(':').trim()
                        }
                        val output = socket.getOutputStream()
                        if (method == "HEAD") {
                            output.write("HTTP/1.1 200 OK\r\nContent-Length: ${data.size}\r\nConnection: close\r\n\r\n".toByteArray())
                        } else {
                            val range = headers["range"] ?: error("Full GET forbidden")
                            ranges.add(range)
                            val match = Regex("bytes=(\\d+)-(\\d+)").matchEntire(range)!!
                            val first = match.groupValues[1].toInt()
                            val last = match.groupValues[2].toInt()
                            val status = if (ignoreRange) "200 OK" else "206 Partial Content"
                            output.write("HTTP/1.1 $status\r\nContent-Length: ${last-first+1}\r\nContent-Range: bytes $first-$last/${data.size}\r\nConnection: close\r\n\r\n".toByteArray())
                            output.write(data, first, last-first+1)
                        }
                    }
                } catch (_: IOException) { /* Closing the server/client ends the current request. */ }
            }
        }.apply { isDaemon = true; start() }
        try { block("http://127.0.0.1:${server.localPort}/video", ranges) }
        finally { server.close(); worker.join(2000); assertFalse(worker.isAlive) }
    }

    @Test fun readsHeadAndTailWithoutDownloadingWholeVideoAndReusesCachedBlock() = fixture { url, ranges ->
        PreviewRangeReader(url).use { reader ->
            assertEquals(1024L * 1024, reader.size())
            val bytes = ByteArray(12)
            assertEquals(12, reader.readAt(13, bytes, 0, 12))
            assertEquals((13 % 251).toByte(), bytes[0])
            reader.readAt(16, bytes, 0, 12)
            assertEquals(1, ranges.size)
            reader.readAt(1024 * 1024 - 12L, bytes, 0, 12)
            assertEquals(((1024 * 1024 - 12) % 251).toByte(), bytes[0])
            assertEquals(listOf("bytes=0-65535", "bytes=983040-1048575"), ranges)
            assertEquals(-1, reader.readAt(1024L * 1024, bytes, 0, 1))
            assertEquals(0, reader.readAt(0, bytes, 0, 0))
        }
    }

    @Test fun refusesMoreThanByteBudget() = fixture { url, ranges ->
        PreviewRangeReader(url, byteLimit = 64 * 1024).use { reader ->
            reader.readAt(0, ByteArray(10), 0, 10)
            assertThrows(IOException::class.java) { reader.readAt(65536, ByteArray(10), 0, 10) }
            assertEquals(1, ranges.size)
        }
    }

    @Test fun refusesServerIgnoringRange() = fixture(ignoreRange = true) { url, _ ->
        PreviewRangeReader(url).use { reader ->
            assertThrows(IOException::class.java) { reader.readAt(0, ByteArray(10), 0, 10) }
        }
    }

    @Test fun deadlineStopsFurtherNetworkRequests() = fixture { url, ranges ->
        PreviewRangeReader(url, timeoutMillis = 0).use { reader ->
            assertThrows(IOException::class.java) { reader.size() }
            assertTrue(ranges.isEmpty())
        }
    }

    @Test fun closeStopsFurtherReads() = fixture { url, ranges ->
        val reader = PreviewRangeReader(url)
        reader.close()
        assertThrows(IOException::class.java) { reader.readAt(0, ByteArray(10), 0, 10) }
        assertTrue(ranges.isEmpty())
    }

    @Test fun refusesExternalAndCredentialUrls() {
        for (url in listOf("https://127.0.0.1:1234/video", "http://192.168.1.1/video", "http://user:pass@127.0.0.1:1234/video")) {
            assertThrows(IllegalArgumentException::class.java) { PreviewRangeReader(url) }
        }
    }
}
