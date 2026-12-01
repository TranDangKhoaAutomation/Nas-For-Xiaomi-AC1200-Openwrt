package com.trandangkhoa.nas_client

import java.io.File
import java.nio.file.Files
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.*
import org.junit.Test

class OfficePreviewTest {
    private fun fixture(vararg entries: Pair<String, String>, run: (File) -> Unit) {
        val file = Files.createTempFile("office-preview-test", ".zip").toFile()
        try {
            ZipOutputStream(file.outputStream()).use { zip ->
                entries.forEach { (name, contents) ->
                    zip.putNextEntry(ZipEntry(name))
                    zip.write(contents.toByteArray())
                    zip.closeEntry()
                }
            }
            run(file)
        } finally { file.delete() }
    }

    @Test fun wordParagraphsAndTables() {
        fixture("word/document.xml" to """<w:document xmlns:w="word"><w:p><w:r><w:t>Xin chào</w:t></w:r></w:p><w:tc><w:p><w:r><w:t>Việt Nam</w:t></w:r></w:p></w:tc></w:document>""") {
            val result = OfficePreview.extract(it, "docx")
            assertTrue((result["text"] as String).contains("Xin chào\nViệt Nam"))
            assertEquals(false, result["truncated"])
        }
    }
    @Test fun spreadsheetSharedInlineAndCachedFormula() {
        fixture(
            "xl/sharedStrings.xml" to "<sst><si><t>Tiêu đề</t></si></sst>",
            "xl/worksheets/sheet1.xml" to """<worksheet><row><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>Trực tiếp</t></is></c></row><row><c r="A2"><f>2+3</f><v>5</v></c></row></worksheet>""",
        ) {
            val text = OfficePreview.extract(it, "xlsx")["text"] as String
            assertTrue(text.contains("Tiêu đề\t\tTrực tiếp"))
            assertTrue(text.contains("5"))
            assertFalse(text.contains("2+3"))
        }
    }
    @Test fun slidesUseNumericOrder() {
        fixture("ppt/slides/slide10.xml" to "<slide><p><t>Mười</t></p></slide>",
            "ppt/slides/slide2.xml" to "<slide><p><t>Hai</t></p></slide>") {
            val text = OfficePreview.extract(it, "pptx")["text"] as String
            assertTrue(text.indexOf("Hai") < text.indexOf("Mười"))
        }
    }
    @Test fun openDocumentTextAcrossFormats() {
        fixture("content.xml" to """<office xmlns:text="text"><text:p>Đồng bộ <text:span>ảnh</text:span></text:p><text:h>Tiêu đề</text:h></office>""") { file ->
            for (extension in listOf("odt", "ods", "odp")) {
                assertEquals("Đồng bộ ảnh\nTiêu đề", OfficePreview.extract(file, extension)["text"])
            }
        }
    }
    @Test fun dtdAndInternalEntitiesAreRejected() {
        fixture("word/document.xml" to """<!DOCTYPE p [<!ENTITY x SYSTEM "file:///private">]><p><t>&x;</t></p>""") {
            try { OfficePreview.extract(it, "docx"); fail("DTD accepted") }
            catch (_: IllegalArgumentException) {}
        }
    }
    @Test fun oversizedInflatedEntryIsRejected() {
        fixture("word/document.xml" to "<p><t>${"x".repeat(2 * 1024 * 1024)}</t></p>") {
            try { OfficePreview.extract(it, "docx"); fail("Inflation budget ignored") }
            catch (_: IllegalArgumentException) {}
        }
    }
    @Test fun visibleTextIsBounded() {
        fixture("word/document.xml" to "<p><t>${"x".repeat(300000)}</t></p>") {
            val result = OfficePreview.extract(it, "docx")
            assertEquals(256 * 1024, (result["text"] as String).length)
            assertEquals(true, result["truncated"])
        }
    }
    @Test fun externalUrlsAndLegacyBinaryAreRejected() {
        val temp = Files.createTempDirectory("office-preview-url").toFile()
        try {
            for (url in listOf("https://example.com/t/f", "http://user@127.0.0.1:5/t/f", "http://127.0.0.1:5/wrong")) {
                try { OfficePreview.open(url, "test.docx", temp); fail("External URL accepted") }
                catch (_: IllegalArgumentException) {}
            }
            try { OfficePreview.open("http://127.0.0.1:5/t/f", "test.doc", temp); fail("Binary accepted") }
            catch (_: IllegalArgumentException) {}
            assertTrue(temp.listFiles()!!.isEmpty())
        } finally { temp.delete() }
    }
}
