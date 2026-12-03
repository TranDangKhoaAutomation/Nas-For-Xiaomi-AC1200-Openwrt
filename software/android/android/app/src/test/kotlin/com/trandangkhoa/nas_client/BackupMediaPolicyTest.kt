package com.trandangkhoa.nas_client

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BackupMediaPolicyTest {
    @Test fun sharedPhotosAreAllowedButAppDataAndObbAreExcluded() {
        for (path in listOf("DCIM/Camera/", "Pictures/Screenshots/", "Download/", "Movies/", "Android/media/com.example/")) assertTrue(path, BackupMediaPolicy.allowedPath(path))
        for (path in listOf("Android/data/", "Android/obb/file", "/storage/emulated/0/Android/data/com.example/cache/", "ANDROID/DATA", "Android\\data\\com.example\\")) assertFalse(path, BackupMediaPolicy.allowedPath(path))
        assertTrue(BackupMediaPolicy.allowedPath("Pictures/Android/database/"))
    }
}
