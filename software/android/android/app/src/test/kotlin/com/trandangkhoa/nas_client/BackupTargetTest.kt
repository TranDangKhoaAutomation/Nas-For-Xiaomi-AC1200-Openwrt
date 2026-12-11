package com.trandangkhoa.nas_client

import org.junit.Assert.assertEquals
import org.junit.Test

class BackupTargetTest {
    @Test fun recheckUsesPriorIndexedLegacyTargetWhenAvailable() {
        assertEquals("Backup/old-hashed.jpg", BackupTarget.legacyFallback("Backup/old-hashed.jpg", "Backup/date/hash.jpg"))
        assertEquals("Backup/date/hash.jpg", BackupTarget.legacyFallback("", "Backup/date/hash.jpg"))
        assertEquals("Backup/date/hash.jpg", BackupTarget.legacyFallback(null, "Backup/date/hash.jpg"))
    }
    @Test fun newBackupsKeepOriginalBasenameAndSourceFoldersWithoutDateFolders() {
        assertEquals("PhoneBackup/DCIM/Camera/IMG_20261211_102030.jpg",
            BackupTarget.path("PhoneBackup", "DCIM/Camera", "IMG_20261211_102030.jpg"))
    }

    @Test fun sameBasenameInDifferentSourceFoldersRemainsDistinct() {
        val first = BackupTarget.path("PhoneBackup", "DCIM/Camera", "image.jpg")
        val second = BackupTarget.path("PhoneBackup", "Pictures/Exports", "image.jpg")
        assertEquals("PhoneBackup/DCIM/Camera/image.jpg", first)
        assertEquals("PhoneBackup/Pictures/Exports/image.jpg", second)
    }

    @Test fun unsafePathComponentsAreContainedWithoutRenamingSafeBasenames() {
        assertEquals("PhoneBackup/DCIM/Camera/photo_1.jpg",
            BackupTarget.path("PhoneBackup", "../DCIM/Camera", "photo:1.jpg"))
    }
}
