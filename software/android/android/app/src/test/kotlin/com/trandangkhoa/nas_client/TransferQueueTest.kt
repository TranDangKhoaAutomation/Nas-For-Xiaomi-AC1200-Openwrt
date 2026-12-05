package com.trandangkhoa.nas_client

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

class TransferQueueTest {
    @Test fun limitsConcurrentFilesAndWaitsForAll() {
        val running = AtomicInteger(); val peak = AtomicInteger(); val completed = AtomicInteger()
        val both = CountDownLatch(2)
        TransferQueue(2) { fail("successful batch aborted") }.use { queue ->
            repeat(8) {
                queue.submit {
                    val n = running.incrementAndGet(); peak.updateAndGet { maxOf(it, n) }
                    both.countDown(); assertTrue(both.await(2, TimeUnit.SECONDS))
                    Thread.sleep(10); completed.incrementAndGet(); running.decrementAndGet()
                }
            }
            queue.finish()
        }
        assertEquals(2, peak.get()); assertEquals(8, completed.get()); assertEquals(0, running.get())
    }
    @Test fun failureAbortsOtherFilesAndDoesNotReturnEarly() {
        val blocked = CountDownLatch(1); val release = CountDownLatch(1)
        val left = CountDownLatch(1); val aborts = AtomicInteger()
        try {
            TransferQueue(2) { aborts.incrementAndGet(); release.countDown() }.use { queue ->
                queue.submit { blocked.countDown(); try { release.await() } finally { left.countDown() } }
                queue.submit { blocked.await(); throw IllegalStateException("own test failure") }
                queue.finish()
            }
            fail("lost transfer failure")
        } catch (e: IllegalStateException) { assertEquals("own test failure", e.message) }
        assertEquals(1, aborts.get()); assertEquals(0L, left.count)
    }
    @Test fun producerFailureAlsoStopsSubmittedWork() {
        val finished = CountDownLatch(1)
        try {
            TransferQueue(1) { }.use { queue ->
                queue.submit { try { Thread.sleep(10000) } finally { finished.countDown() } }
                Thread.sleep(30)
                throw IllegalArgumentException("source removed")
            }
        } catch (_: IllegalArgumentException) { }
        assertTrue(finished.await(1, TimeUnit.SECONDS))
    }
}
