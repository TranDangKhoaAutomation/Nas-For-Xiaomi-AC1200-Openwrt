package com.trandangkhoa.nas_client

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.provider.Settings
import org.json.JSONObject

object BackupMediaPolicy {
    fun allowedPath(path: String): Boolean = !Regex("(^|/)android/(data|obb)(/|$)", RegexOption.IGNORE_CASE)
        .containsMatchIn(path.replace('\\', '/').trimStart('/'))
}

data class BackupMediaItem(val uri: Uri, val name: String, val size: Long, val modified: Long, val taken: Long, val duration: Long = 0)

/** Read the system's shared photo/video library, never another app's private data. */
object BackupMediaLibrary {
    fun permissions(): Array<String> = when {
        Build.VERSION.SDK_INT >= 34 -> arrayOf(Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.READ_MEDIA_VIDEO, Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)
        Build.VERSION.SDK_INT >= 33 -> arrayOf(Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.READ_MEDIA_VIDEO)
        else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
    }
    fun state(c: Context): Map<String, String> {
        fun granted(permission: String) = c.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
        val partial = Build.VERSION.SDK_INT >= 34 && granted(Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)
        fun access(permission: String): String = when {
            granted(permission) -> "full"
            partial -> "partial"
            else -> "none"
        }
        return if (Build.VERSION.SDK_INT >= 33) mapOf("images" to access(Manifest.permission.READ_MEDIA_IMAGES), "videos" to access(Manifest.permission.READ_MEDIA_VIDEO))
        else { val value = if (granted(Manifest.permission.READ_EXTERNAL_STORAGE)) "full" else "none"; mapOf("images" to value, "videos" to value) }
    }
    fun requireAccess(c: Context, p: JSONObject) {
        val access = state(c)
        if (p.optBoolean("images", true) && access["images"] == "none" || p.optBoolean("videos", true) && access["videos"] == "none") {
            throw SecurityException("Cấp quyền ảnh và video trong Sao lưu trước khi quét thiết bị")
        }
    }
    fun source(c: Context) = "device-media:" + Settings.Secure.getString(c.contentResolver, Settings.Secure.ANDROID_ID)

    fun scan(c: Context, p: JSONObject, check: () -> Unit, consume: (BackupMediaItem) -> Unit) {
        requireAccess(c, p)
        val types = mutableListOf<Int>()
        if (p.optBoolean("images", true)) types.add(MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE)
        if (p.optBoolean("videos", true)) types.add(MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO)
        if (types.isEmpty()) return
        val location = if (Build.VERSION.SDK_INT >= 29) MediaStore.MediaColumns.RELATIVE_PATH else MediaStore.MediaColumns.DATA
        val projection = arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.SIZE, MediaStore.MediaColumns.DATE_MODIFIED, location, MediaStore.Files.FileColumns.MEDIA_TYPE, MediaStore.Images.ImageColumns.DATE_TAKEN, MediaStore.Video.VideoColumns.DURATION)
        val conditions = mutableListOf("${MediaStore.MediaColumns.SIZE}>0", "${MediaStore.Files.FileColumns.MEDIA_TYPE} IN (${types.joinToString(",")})")
        if (Build.VERSION.SDK_INT >= 29) conditions.add("${MediaStore.MediaColumns.IS_PENDING}=0")
        if (Build.VERSION.SDK_INT >= 30) conditions.add("${MediaStore.MediaColumns.IS_TRASHED}=0")
        check()
        c.contentResolver.query(MediaStore.Files.getContentUri("external"), projection, conditions.joinToString(" AND "), null, "${MediaStore.MediaColumns.DATE_MODIFIED} DESC, ${MediaStore.MediaColumns._ID} DESC")?.use { cursor ->
                while (cursor.moveToNext()) {
                    check()
                    if (!BackupMediaPolicy.allowedPath(cursor.getString(4) ?: "")) continue
                    val collection = if (cursor.getInt(5) == MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE) MediaStore.Images.Media.EXTERNAL_CONTENT_URI else MediaStore.Video.Media.EXTERNAL_CONTENT_URI
                    consume(BackupMediaItem(ContentUris.withAppendedId(collection, cursor.getLong(0)), cursor.getString(1) ?: "media", cursor.getLong(2), cursor.getLong(3) * 1000, if (cursor.isNull(6)) 0 else cursor.getLong(6), if (cursor.isNull(7)) 0 else cursor.getLong(7)))
                }
        } ?: throw IllegalStateException("Chưa đọc được thư viện ảnh/video")
    }
}
