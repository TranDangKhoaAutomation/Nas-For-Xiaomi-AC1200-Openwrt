package com.trandangkhoa.nas_client

import java.security.MessageDigest

/** Keep the existing revision keys: an upgrade must never resend completed media. */
internal object BackupIdentity {
    private fun hash(s: String) = MessageDigest.getInstance("SHA-256").digest(s.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
    fun version(source: String, id: String, size: Long, revision: String) = hash("$source\n$id\n$size\n$revision")
    fun scope(host: String, share: String, path: String, version: String) = hash("$host\n$share\n$path\n$version")
    fun state(completed: Boolean, configured: Boolean, included: Boolean, key: String?, activeKey: String): String = when {
        !configured -> "unconfigured"
        completed -> "backed_up"
        !included -> "outside_source"
        key == null -> "unknown"
        key == activeKey -> "uploading"
        else -> "pending"
    }
}
