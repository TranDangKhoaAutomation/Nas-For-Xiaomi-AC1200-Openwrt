package com.trandangkhoa.nas_client

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.Collections

class BackupNoticeLifetimeTest {
    @Test fun delayedProgressDoesNotRestoreACompletedNotification() {
        val life = BackupNoticeLifetime()
        val events = mutableListOf<String>()
        life.update { events.add("progress") }
        life.close { events.add("cancel") }
        repeat(10) { life.update { events.add("stale-progress") } }
        assertEquals(listOf("progress", "cancel"), events)
    }
    @Test fun concurrentProgressFinishesBeforeCancellation() {
        val life = BackupNoticeLifetime()
        val entered = CountDownLatch(1); val release = CountDownLatch(1)
        val events = Collections.synchronizedList(mutableListOf<String>())
        val writer = Thread { life.update { entered.countDown(); assertTrue(release.await(2, TimeUnit.SECONDS)); events.add("progress") } }
        writer.start(); assertTrue(entered.await(2, TimeUnit.SECONDS))
        val closer = Thread { life.close { events.add("cancel") } }; closer.start()
        release.countDown(); writer.join(2500); closer.join(2500)
        assertFalse(writer.isAlive); assertFalse(closer.isAlive)
        life.update { events.add("late") }
        assertEquals(listOf("progress", "cancel"), events)
    }
}
