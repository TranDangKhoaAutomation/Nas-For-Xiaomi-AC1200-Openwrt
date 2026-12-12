package com.trandangkhoa.nas_client

import java.io.File
import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class PreviewCachePolicyTest {
    @Test fun evictsOldestDerivedPairsByCountAndPreservesUnrelatedFiles() {
        val root = Files.createTempDirectory("mynas-thumbnail-quota-").toFile()
        try {
            for (i in 0..3) {
                val key = "%064x".format(i)
                File(root, "$key.jpg").writeBytes(ByteArray(100))
                File(root, "$key.json").apply { writeText("{}"); setLastModified(1000L + i) }
            }
            val other = File(root, "original-image.jpg").apply { writeBytes(byteArrayOf(4, 5, 6)) }
            PreviewCachePolicy.trim(root, maxEntries = 2)
            assertEquals(2, root.listFiles()!!.count { it.extension == "json" })
            assertFalse(File(root, "%064x.jpg".format(0)).exists())
            assertTrue(File(root, "%064x.jpg".format(3)).isFile)
            assertArrayEquals(byteArrayOf(4, 5, 6), other.readBytes())
        } finally { root.deleteRecursively() }
    }

    @Test fun byteQuotaIncludesImageAndMetadataTogether() {
        val root = Files.createTempDirectory("mynas-thumbnail-byte-quota-").toFile()
        try {
            for (i in 0..2) {
                val key = "%064x".format(i)
                File(root, "$key.jpg").writeBytes(ByteArray(100))
                File(root, "$key.json").apply { writeText("{}"); setLastModified(1000L + i) }
            }
            PreviewCachePolicy.trim(root, maxBytes = 150)
            assertEquals(102L, root.listFiles()!!.sumOf { it.length() })
            assertTrue(File(root, "%064x.jpg".format(2)).isFile)
        } finally { root.deleteRecursively() }
    }

    @Test fun removesOwnedStaleTempsAndOrphanImagesButPreservesUnrelatedFiles() {
        val root = Files.createTempDirectory("mynas-thumbnail-orphans-").toFile()
        try {
            val orphanKey = "%064x".format(10)
            val pairedKey = "%064x".format(11)
            val staleTemp = File(root, "$pairedKey-abc123.tmp").apply { writeBytes(ByteArray(32)) }
            val orphan = File(root, "$orphanKey.jpg").apply { writeBytes(ByteArray(64)) }
            File(root, "$pairedKey.jpg").writeBytes(ByteArray(16))
            File(root, "$pairedKey.json").writeText("{}")
            val unrelatedTemp = File(root, "user-export-abc123.tmp").apply { writeText("keep") }
            val unrelatedImage = File(root, "holiday.jpg").apply { writeText("keep") }

            PreviewCachePolicy.trim(root)

            assertFalse(staleTemp.exists())
            assertFalse(orphan.exists())
            assertTrue(File(root, "$pairedKey.jpg").isFile)
            assertTrue(File(root, "$pairedKey.json").isFile)
            assertEquals("keep", unrelatedTemp.readText())
            assertEquals("keep", unrelatedImage.readText())
        } finally { root.deleteRecursively() }
    }
}
