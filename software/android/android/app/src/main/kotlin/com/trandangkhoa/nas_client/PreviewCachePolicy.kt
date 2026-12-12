package com.trandangkhoa.nas_client

import java.io.File

/** Only derived, app-private thumbnails are evicted; original NAS files are never touched. */
internal object PreviewCachePolicy {
    const val MAX_ENTRIES = 2048
    const val MAX_BYTES = 64L * 1024 * 1024
    private val ownedName = Regex("[0-9a-f]{64}\\.json")
    private val ownedImageName = Regex("[0-9a-f]{64}\\.jpg")
    private val ownedTemporaryName = Regex("[0-9a-f]{64}-[A-Za-z0-9]{1,32}\\.tmp")

    /** Keep an image/metadata commit and quota cleanup indivisible from other writers. */
    @Synchronized fun <T> withWrites(action: () -> T): T = action()

    @Synchronized fun trim(folder: File, maxEntries: Int = MAX_ENTRIES, maxBytes: Long = MAX_BYTES) {
        val files = folder.listFiles() ?: return
        for (file in files) {
            if (file.isFile && ownedTemporaryName.matches(file.name)) file.delete()
        }
        for (file in files) {
            if (file.isFile && ownedImageName.matches(file.name) &&
                !File(folder, "${file.nameWithoutExtension}.json").isFile) {
                file.delete()
            }
        }
        // Cache hits may touch mtime concurrently. Snapshot each key once so
        // sorting stays consistent and does not issue O(n log n) stat calls.
        val entries = files.filter { it.isFile && ownedName.matches(it.name) }
            .map { it to it.lastModified() }
            .sortedByDescending { it.second }
            .map { it.first }
        var count = 0
        var bytes = 0L
        for (metadata in entries) {
            val image = File(folder, metadata.nameWithoutExtension + ".jpg")
            val size = metadata.length() + if (image.isFile) image.length() else 0L
            if (count < maxEntries && size <= maxBytes - bytes) {
                count++
                bytes += size
            } else {
                image.delete()
                metadata.delete()
            }
        }
    }
}
