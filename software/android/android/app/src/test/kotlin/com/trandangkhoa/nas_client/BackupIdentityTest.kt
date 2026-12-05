package com.trandangkhoa.nas_client

import org.junit.Assert.*
import org.junit.Test

class BackupIdentityTest {
    private fun version(id: String = "content://media/external/images/media/41", size: Long = 1024, stamp: String = "1796400000000") =
        BackupIdentity.version("device-media:fixture", id, size, stamp)
    @Test fun preservesPreviouslyPersistedVersionAndDestinationKeys() {
        assertEquals("a3d4ff0c2ed67c056617e5537eb838e43fcf1e8aaa54801686859f4678166152", version())
        assertEquals("2fc76a6261e52149618d41bf3588620c038d0fd2df59f6c5812d9292e1fc2042", BackupIdentity.scope("100.64.1.2", "PHOTOS", "Backup", version()))
    }
    @Test fun newOrEditedFilesNeverInheritTheOldCompletion() {
        val completed = setOf(version())
        assertFalse(completed.contains(version(id = "content://media/external/images/media/42")))
        assertFalse(completed.contains(version(size = 1025)))
        assertFalse(completed.contains(version(stamp = "1796400001000")))
        assertNotEquals(BackupIdentity.scope("nas-a", "PHOTOS", "Backup", version()), BackupIdentity.scope("nas-b", "PHOTOS", "Backup", version()))
    }
    @Test fun completionWinsOverStaleProgressAndRepeatedScans() {
        repeat(4) { assertEquals("backed_up", BackupIdentity.state(true, true, true, "exact-version", "exact-version")) }
        assertEquals("backed_up", BackupIdentity.state(true, true, false, "exact-version", ""))
    }
    @Test fun activeTransferMatchesExactVersionNotDuplicateNames() {
        assertEquals("uploading", BackupIdentity.state(false, true, true, "one", "one"))
        assertEquals("pending", BackupIdentity.state(false, true, true, "two", "one"))
    }
    @Test fun unknownRevisionOrSourceIsNeverShownAsCompleted() {
        assertEquals("unknown", BackupIdentity.state(false, true, true, null, ""))
        assertEquals("outside_source", BackupIdentity.state(false, true, false, "one", ""))
        assertEquals("unconfigured", BackupIdentity.state(false, false, true, "one", ""))
    }
}
