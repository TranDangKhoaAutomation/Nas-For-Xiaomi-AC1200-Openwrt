package com.trandangkhoa.nas_client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BackupLoopPolicyTest {
    @Test fun retryHasBackoffAndNeverBecomesABusyLoop() {
        val waits = (1..100).map { BackupLoopPolicy.retrySeconds(it) }
        assertEquals(5L, waits.first())
        assertTrue(waits.all { it in 5L..60L })
        assertTrue(waits.zipWithNext().all { (a, b) -> b >= a })
        assertEquals(60L, waits.last())
    }
}
