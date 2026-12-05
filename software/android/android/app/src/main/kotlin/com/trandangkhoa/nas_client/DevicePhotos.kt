package com.trandangkhoa.nas_client

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.util.Size
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream

/** Local-only queries. Never opens an SMB connection or reads whole videos for a badge. */
internal object DevicePhotos {
    private class PageFull : RuntimeException()
    private fun signature(p: JSONObject) = BackupStore.hash(listOf("id", "host", "user", "share", "path", "remote", "sourceMode", "images", "videos", "enabled", "continuous", "verifyAfter").joinToString("\n") { p.optString(it) })
    private fun active(c: Context) = if (BackupWorker.busy.get()) BackupWorker.activeKeys.toSet() else emptySet<String>()
    private fun configured(p: JSONObject) = p.optString("id").isNotEmpty()
    private fun key(c: Context, p: JSONObject, item: BackupMediaItem): String? {
        if (!configured(p) || item.modified <= 0) return null
        val version = BackupIdentity.version(BackupMediaLibrary.source(c), item.uri.toString(), item.size, item.modified.toString())
        return BackupIdentity.scope(p.getString("host"), p.getString("share"), p.getString("path"), version)
    }
    private fun included(p: JSONObject, video: Boolean) = p.optString("sourceMode") == "library" && p.optBoolean(if (video) "videos" else "images", true)
    fun page(c: Context, beforeModified: Long, beforeId: Long, requested: Int): String {
        val p = BackupStore.read(c)
        val access = BackupMediaLibrary.state(c)
        val options = JSONObject().put("images", access["images"] != "none").put("videos", access["videos"] != "none")
        val items = JSONArray()
        val limit = requested.coerceIn(1, 100)
        val uploading = active(c)
        var more = false
        if (options.getBoolean("images") || options.getBoolean("videos")) BackupIndex(c).use { index ->
            try {
                BackupMediaLibrary.scan(c, options, {}) { item ->
                    val id = item.uri.lastPathSegment?.toLongOrNull() ?: 0
                    if (beforeId > 0 && (item.modified > beforeModified || item.modified == beforeModified && id >= beforeId)) return@scan
                    if (items.length() == limit) { more = true; throw PageFull() }
                    val k = key(c, p, item)
                    val target = k?.let { index.target(it, p.optLong("verifyAfter")) }
                    val video = item.uri.pathSegments.contains("video")
                    items.put(JSONObject().put("uri", item.uri.toString()).put("name", item.name).put("size", item.size)
                        .put("modified", item.modified).put("taken", item.taken).put("duration", item.duration).put("video", video)
                        .put("key", k ?: "").put("target", target ?: "")
                        .put("state", if (configured(p) && p.optString("sourceMode") != "library") "unknown" else BackupIdentity.state(target != null, configured(p), included(p, video), k, if (k in uploading) k.orEmpty() else "")))
                }
            } catch (_: PageFull) { /* One look-ahead item establishes pagination. */ }
        }
        return JSONObject().put("items", items).put("more", more).put("signature", signature(p))
            .put("access", JSONObject(access)).put("destination", if (configured(p)) "${p.optString("share")}/${p.optString("path")}" else "")
            .put("enabled", p.optBoolean("enabled")).toString()
    }
    fun states(c: Context, stamp: String, items: List<*>): String {
        require(items.size <= 2000)
        val p = BackupStore.read(c)
        if (stamp != signature(p)) return JSONObject().put("changed", true).toString()
        val result = JSONObject()
        // Re-read MediaStore revisions in batches. An edited/deleted item must not
        // keep its old green badge simply because it is below the first page.
        val ids = items.mapNotNull { (it as? Map<*, *>)?.get("uri") as? String }.map { checkedUri(it).lastPathSegment!! }
        val revisions = mutableMapOf<String, Pair<Long, Long>>()
        for (chunk in ids.distinct().chunked(400)) {
            val location = if (Build.VERSION.SDK_INT >= 29) MediaStore.MediaColumns.RELATIVE_PATH else MediaStore.MediaColumns.DATA
            var selection = "${MediaStore.MediaColumns._ID} IN (${chunk.joinToString(",") { "?" }})"
            if (Build.VERSION.SDK_INT >= 29) selection += " AND ${MediaStore.MediaColumns.IS_PENDING}=0"
            if (Build.VERSION.SDK_INT >= 30) selection += " AND ${MediaStore.MediaColumns.IS_TRASHED}=0"
            c.contentResolver.query(MediaStore.Files.getContentUri("external"), arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.SIZE, MediaStore.MediaColumns.DATE_MODIFIED, location), selection, chunk.toTypedArray(), null)?.use { cursor ->
                while (cursor.moveToNext()) if (BackupMediaPolicy.allowedPath(cursor.getString(3) ?: "")) revisions[cursor.getString(0)] = cursor.getLong(1) to cursor.getLong(2) * 1000
            } ?: throw IllegalStateException("Chưa đọc được trạng thái ảnh trên điện thoại")
        }
        val uploading = active(c)
        BackupIndex(c).use { index ->
            for (raw in items) {
                val item = raw as? Map<*, *> ?: continue
                val k = (item["key"] as? String)?.takeIf { it.matches(Regex("[0-9a-f]{64}")) }
                val uri = item["uri"] as? String ?: continue
                val revision = revisions[Uri.parse(uri).lastPathSegment] ?: return JSONObject().put("changed", true).toString()
                val current = key(c, p, BackupMediaItem(Uri.parse(uri), "", revision.first, revision.second, 0))
                if (current != k) return JSONObject().put("changed", true).toString()
                val target = k?.let { index.target(it, p.optLong("verifyAfter")) }
                result.put(uri, JSONObject().put("state", if (configured(p) && p.optString("sourceMode") != "library") "unknown" else BackupIdentity.state(target != null, configured(p), included(p, item["video"] == true), k, if (k in uploading) k.orEmpty() else "")).put("target", target ?: ""))
            }
        }
        return JSONObject().put("items", result).toString()
    }
    fun nasStates(c: Context, host: String, user: String, share: String, remote: Boolean, items: List<*>): String {
        require(items.size <= 2000)
        val p = BackupStore.read(c)
        val result = JSONArray()
        if (!configured(p) || p.optString("host") != host || p.optString("user") != user || p.optString("share") != share || p.optBoolean("remote", true) != remote) return result.toString()
        BackupIndex(c).use { index ->
            for (raw in items) {
                val item = raw as? Map<*, *> ?: continue
                val path = item["path"] as? String ?: continue
                val size = (item["size"] as? Number)?.toLong() ?: continue
                val modified = (item["modified"] as? Number)?.toLong() ?: continue
                if (index.matchesTarget(BackupStore.destination(p), path, size, modified, p.optLong("verifyAfter"))) result.put(path)
            }
        }
        return result.toString()
    }
    private fun checkedUri(value: String): Uri {
        val uri = Uri.parse(value)
        require(uri.scheme == "content" && uri.authority == "media" && uri.pathSegments.size == 4 && uri.pathSegments[1] in listOf("images", "video") && uri.pathSegments[2] == "media" && uri.lastPathSegment?.toLongOrNull() != null) { "Ảnh trên thiết bị không hợp lệ" }
        return uri
    }
    fun thumbnail(c: Context, value: String, large: Boolean): ByteArray {
        val uri = checkedUri(value)
        val max = if (large) 2048 else 256
        val bitmap = if (large && uri.pathSegments[1] == "images" && Build.VERSION.SDK_INT >= 28) {
            ImageDecoder.decodeBitmap(ImageDecoder.createSource(c.contentResolver, uri)) { decoder, info, _ ->
                val scale = minOf(1.0, max.toDouble() / maxOf(info.size.width, info.size.height))
                decoder.setTargetSize(maxOf(1, (info.size.width * scale).toInt()), maxOf(1, (info.size.height * scale).toInt()))
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            }
        } else if (Build.VERSION.SDK_INT >= 29) c.contentResolver.loadThumbnail(uri, Size(max, max), null)
        else if (uri.pathSegments[1] == "video") MediaStore.Video.Thumbnails.getThumbnail(c.contentResolver, uri.lastPathSegment!!.toLong(), MediaStore.Video.Thumbnails.MINI_KIND, null)
        else {
            val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            c.contentResolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, opts) }
            opts.inJustDecodeBounds = false
            opts.inSampleSize = 1
            while (opts.outWidth / opts.inSampleSize > max * 2 || opts.outHeight / opts.inSampleSize > max * 2) opts.inSampleSize *= 2
            c.contentResolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, opts) }
        } ?: throw IllegalStateException("Chưa đọc được ảnh xem trước")
        return try { ByteArrayOutputStream().use { out -> bitmap.compress(Bitmap.CompressFormat.JPEG, 85, out); out.toByteArray() } } finally { bitmap.recycle() }
    }
    fun mediaUri(value: String) = checkedUri(value)
}
