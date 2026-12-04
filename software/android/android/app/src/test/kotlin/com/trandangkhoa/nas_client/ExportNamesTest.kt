package com.trandangkhoa.nas_client

import org.junit.Assert.*
import org.junit.Test

class ExportNamesTest {
    @Test fun neverOverwritesExistingNamesIgnoringCase() {
        assertEquals("Photo (2).JPG", ExportNames.unique("Photo.JPG", setOf("photo.jpg", "photo (1).jpg")))
        assertEquals("report (1)", ExportNames.unique("report", setOf("report")))
        assertEquals(".hidden (1)", ExportNames.unique(".hidden", setOf(".hidden")))
    }
    @Test fun acceptsUnicodeAndRejectsPaths() {
        assertTrue(ExportNames.valid("Ảnh mùa hè.jpg"))
        for (name in listOf("", ".", "..", "a/b", "a\\b", "bad\u0000name")) assertFalse(name, ExportNames.valid(name))
    }
}
