package com.trandangkhoa.nas_client

import java.io.ByteArrayInputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URI
import java.util.UUID
import java.util.zip.ZipFile
import javax.xml.parsers.SAXParserFactory
import org.xml.sax.Attributes
import org.xml.sax.InputSource
import org.xml.sax.SAXException
import org.xml.sax.helpers.DefaultHandler

/** Text-only preview: never executes macros, formulas, links or embedded objects. */
object OfficePreview {
    private const val MAX_FILE = 32L * 1024 * 1024
    private const val MAX_XML = 2 * 1024 * 1024
    private const val MAX_TEXT = 256 * 1024
    private val extensions = setOf("docx", "xlsx", "pptx", "odt", "ods", "odp")

    fun open(url: String, name: String, cacheDir: File): Map<String, Any> {
        val extension = name.substringAfterLast('.', "").lowercase()
        require(extension in extensions) { "Định dạng tài liệu chưa hỗ trợ" }
        val uri = URI(url)
        require(uri.scheme == "http" && uri.host == "127.0.0.1" && uri.port in 1..65535 &&
            uri.userInfo == null && uri.path.split('/').filter { it.isNotEmpty() }.size == 2) {
            "Đường dẫn tài liệu không hợp lệ"
        }
        val folder = File(cacheDir, "office-preview").apply { mkdirs() }
        val file = File(folder, UUID.randomUUID().toString() + ".tmp")
        val connection = uri.toURL().openConnection() as HttpURLConnection
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 5000
        connection.readTimeout = 8000
        try {
            require(connection.responseCode == 200) { "MYNAS_PREVIEW_UNAVAILABLE" }
            require(connection.contentLengthLong <= MAX_FILE) { "Tài liệu vượt quá 32 MiB" }
            val deadline = System.nanoTime() + 30_000_000_000L
            connection.inputStream.use { input -> file.outputStream().use { output ->
                val buffer = ByteArray(65536)
                var total = 0L
                while (true) {
                    check(System.nanoTime() < deadline && !Thread.currentThread().isInterrupted) { "Quá thời gian đọc tài liệu" }
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    require(total <= MAX_FILE) { "Tài liệu vượt quá 32 MiB" }
                    output.write(buffer, 0, count)
                }
            } }
            return extract(file, extension)
        } catch (error: Exception) {
            throw IllegalStateException(UserErrors.preview(error))
        } finally { connection.disconnect(); file.delete() }
    }

    fun extract(file: File, extension: String): Map<String, Any> {
        require(extension in extensions && file.length() <= MAX_FILE)
        val output = StringBuilder()
        var truncated = false
        var xmlBytes = 0
        fun append(text: String) {
            val room = MAX_TEXT - output.length
            if (text.length > room) truncated = true
            if (room > 0) output.append(text.take(room))
        }
        ZipFile(file).use { zip ->
            require(zip.size() <= 5000) { "Tài liệu quá nhiều thành phần" }
            fun parse(path: String, handler: DefaultHandler) {
                val entry = zip.getEntry(path) ?: error("Thiếu thành phần tài liệu")
                require(entry.size <= MAX_XML)
                val bytes = zip.getInputStream(entry).use { input ->
                    val output = java.io.ByteArrayOutputStream()
                    val buffer = ByteArray(8192)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        require(output.size() + count <= MAX_XML)
                        output.write(buffer, 0, count)
                    }
                    output.toByteArray()
                }
                xmlBytes += bytes.size
                require(xmlBytes <= 8 * 1024 * 1024)
                val factory = SAXParserFactory.newInstance().apply {
                    isNamespaceAware = true
                    setFeature("http://xml.org/sax/features/external-general-entities", false)
                    setFeature("http://xml.org/sax/features/external-parameter-entities", false)
                }
                val reader = factory.newSAXParser().xmlReader
                reader.entityResolver = org.xml.sax.EntityResolver { _, _ ->
                    throw SAXException("External entities are forbidden")
                }
                // Reject every DTD, including internal entity expansion, before parsing.
                val prefix = bytes.toString(Charsets.UTF_8)
                require(!prefix.contains("<!DOCTYPE", ignoreCase = true) &&
                    !prefix.contains("<!ENTITY", ignoreCase = true) && !prefix.contains('\u0000'))
                reader.contentHandler = handler
                reader.parse(InputSource(ByteArrayInputStream(bytes)))
            }
            fun textHandler(office: Boolean = false) = object : DefaultHandler() {
                var capture = 0
                override fun startElement(uri: String?, local: String, q: String?, a: Attributes) {
                    if ((!office && local == "t") || (office && local in setOf("p", "h"))) capture++
                    if (local == "tab") append("\t")
                    if (local in setOf("br", "line-break")) append("\n")
                }
                override fun characters(ch: CharArray, start: Int, length: Int) {
                    if (capture > 0) append(String(ch, start, length))
                }
                override fun endElement(uri: String?, local: String, q: String?) {
                    if ((!office && local == "t") || (office && local in setOf("p", "h"))) capture--
                    if (local in setOf("p", "h", "tr", "table-row")) append("\n")
                    if (local in setOf("tc", "table-cell")) append("\t")
                }
            }
            val names = zip.entries().asSequence().map { it.name }.toList()
            when (extension) {
                "docx" -> parse("word/document.xml", textHandler())
                "pptx" -> {
                    val slides = names.filter { it.matches(Regex("ppt/slides/slide[0-9]+\\.xml")) }
                        .sortedBy { it.substringAfterLast("slide").substringBefore('.').toInt() }
                    require(slides.isNotEmpty())
                    truncated = slides.size > 100
                    slides.take(100).forEachIndexed { i, path ->
                        append("\n── Trang chiếu ${i + 1} ──\n")
                        parse(path, textHandler())
                    }
                }
                "xlsx" -> {
                    val shared = mutableListOf<String>()
                    if ("xl/sharedStrings.xml" in names) parse("xl/sharedStrings.xml", object : DefaultHandler() {
                        val current = StringBuilder()
                        var capture = false
                        var total = 0
                        override fun startElement(u: String?, l: String, q: String?, a: Attributes) {
                            if (l == "si") current.setLength(0)
                            if (l == "t") capture = true
                        }
                        override fun characters(c: CharArray, s: Int, n: Int) {
                            if (capture) { total += n; require(total <= MAX_TEXT); current.append(c, s, n) }
                        }
                        override fun endElement(u: String?, l: String, q: String?) {
                            if (l == "t") capture = false
                            if (l == "si") { require(shared.size < 20000); shared.add(current.toString()) }
                        }
                    })
                    val sheets = names.filter { it.matches(Regex("xl/worksheets/sheet[0-9]+\\.xml")) }
                        .sortedBy { it.substringAfterLast("sheet").substringBefore('.').toInt() }
                    require(sheets.isNotEmpty())
                    truncated = sheets.size > 20
                    sheets.take(20).forEachIndexed { index, path ->
                        append("\n── Trang tính ${index + 1} ──\n")
                        parse(path, object : DefaultHandler() {
                            var type = ""
                            var capture = false
                            var rows = 0
                            var column = 0
                            var previousColumn = 0
                            val cell = StringBuilder()
                            override fun startElement(u: String?, l: String, q: String?, a: Attributes) {
                                if (l == "row") { rows++; previousColumn = 0; if (rows > 1000) truncated = true }
                                if (l == "c") {
                                    type = a.getValue("t") ?: ""
                                    cell.setLength(0)
                                    column = 0
                                    for (c in (a.getValue("r") ?: "").takeWhile { it in 'A'..'Z' }) {
                                        column = (column * 26 + c.code - 64).coerceAtMost(1024)
                                    }
                                }
                                if (l == "v" || l == "t") capture = true
                            }
                            override fun characters(c: CharArray, s: Int, n: Int) {
                                if (capture) { require(cell.length + n <= MAX_TEXT); cell.append(c, s, n) }
                            }
                            override fun endElement(u: String?, l: String, q: String?) {
                                if (l == "v" || l == "t") capture = false
                                if (rows <= 1000 && l == "c") {
                                    repeat((column - previousColumn - 1).coerceIn(0, 1024)) { append("\t") }
                                    append(if (type == "s") shared.getOrNull(cell.toString().toIntOrNull() ?: -1) ?: "" else cell.toString())
                                    append("\t")
                                    previousColumn = column
                                }
                                if (l == "row" && rows <= 1000) append("\n")
                            }
                        })
                    }
                }
                else -> parse("content.xml", textHandler(office = true))
            }
        }
        return mapOf("text" to output.toString().trim(), "truncated" to truncated)
    }
}
