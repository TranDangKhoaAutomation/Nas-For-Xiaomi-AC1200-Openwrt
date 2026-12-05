package com.trandangkhoa.nas_client

/** A queued progress callback must never resurrect a notification after completion. */
internal class BackupNoticeLifetime {
    private var closed = false
    @Synchronized fun update(write: () -> Unit) { if (!closed) write() }
    @Synchronized fun close(cancel: () -> Unit) { closed = true; cancel() }
}
