package com.trandangkhoa.nas_client

import android.app.Activity
import android.content.Intent
import android.content.ContentValues
import android.net.ConnectivityManager
import android.net.Network
import android.net.LinkProperties
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import com.trandangkhoa.bridge.nasnet.Nasnet
import go.Seq
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.NetworkInterface
import java.util.Collections
import java.util.concurrent.Executors
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicBoolean
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaMetadataRetriever
import android.media.MediaDataSource
import android.os.Build
import android.provider.DocumentsContract
import android.provider.MediaStore
import java.security.MessageDigest
import java.io.Closeable
import java.util.concurrent.ConcurrentHashMap

class MainActivity : FlutterActivity() {
    private val workers = Executors.newCachedThreadPool()
    private val localPreviews = ThreadPoolExecutor(2, 2, 0L, TimeUnit.SECONDS, ArrayBlockingQueue<Runnable>(48))
    private val previews = ThreadPoolExecutor(2, 2, 0L, TimeUnit.SECONDS, ArrayBlockingQueue<Runnable>(24))
    private val previewGeneration = AtomicInteger()
    private val previewCacheSweepStarted = AtomicBoolean(false)
    private val previewReaders = ConcurrentHashMap.newKeySet<Closeable>()
    @Volatile private var mediaPlaying = false
    private val main = Handler(Looper.getMainLooper())
    private var channel: MethodChannel? = null
    private var playbackChannel: MethodChannel? = null
    private var exportResult: MethodChannel.Result? = null
    private var exportPath: String? = null
    private var exportModified = 0L
    private var exportTaken = 0L
    private var folderResult: MethodChannel.Result? = null
    private var mediaPermissionResult: MethodChannel.Result? = null
    private var networkCallback: ConnectivityManager.NetworkCallback? = null
    private val pdfs by lazy { PdfPreview(cacheDir) }
    private val batchDownloads by lazy { BatchDownload(this, workers) }
    private val batchUploads by lazy { BatchUpload(applicationContext) }
    private val browsingOrientation by lazy { BrowsingOrientation(this) }

    private fun interfaces(): String {
        val result = JSONArray()
        try {
            for (net in Collections.list(NetworkInterface.getNetworkInterfaces())) {
                val addresses = JSONArray()
                for (address in net.interfaceAddresses) {
                    val host = address.address.hostAddress?.substringBefore('%') ?: continue
                    addresses.put("$host/${address.networkPrefixLength}")
                }
                result.put(JSONObject().put("name", net.name).put("index", net.index)
                    .put("mtu", net.mtu).put("up", net.isUp).put("loopback", net.isLoopback)
                    .put("addresses", addresses))
            }
        } catch (_: Exception) { /* The Go bridge reports a missing usable interface. */ }
        return result.toString()
    }

    override fun configureFlutterEngine(engine: FlutterEngine) {
        super.configureFlutterEngine(engine)
        Seq.setContext(applicationContext)
        playbackChannel = MethodChannel(engine.dartExecutor.binaryMessenger, "com.trandangkhoa.nas/playback")
        PlaybackService.command = { action -> main.post { playbackChannel?.invokeMethod("command", action) } }
        playbackChannel!!.setMethodCallHandler { call, result ->
            val args = call.arguments as? Map<*, *> ?: emptyMap<String, Any>()
            try {
                when (call.method) {
                    "enable" -> startForegroundService(Intent(this, PlaybackService::class.java)
                        .putExtra("name", args["name"] as? String ?: "My Nas")
                        .putExtra("playing", args["playing"] as? Boolean ?: false)
                        .putExtra("buffering", args["buffering"] as? Boolean ?: false)
                        .putExtra("position", (args["position"] as? Number)?.toLong() ?: 0)
                        .putExtra("duration", (args["duration"] as? Number)?.toLong() ?: 0)
                        .putExtra("speed", (args["speed"] as? Number)?.toFloat() ?: 1f))
                    "update" -> PlaybackService.instance?.update(args)
                    "disable" -> stopService(Intent(this, PlaybackService::class.java))
                    else -> { result.notImplemented(); return@setMethodCallHandler }
                }
                result.success(null)
            } catch (_: Exception) { result.error("PLAYBACK", "Chưa bật được phát nền", null) }
        }
        channel = MethodChannel(engine.dartExecutor.binaryMessenger, "com.trandangkhoa.nas/native")
        channel!!.setMethodCallHandler { call, result ->
            val args = call.arguments as? Map<*, *> ?: emptyMap<String, Any>()
            fun text(name: String) = args[name] as? String ?: ""
            fun remote() = args["remote"] as? Boolean ?: true
            if (call.method == "backupMediaPermission") {
                if (mediaPermissionResult != null) { result.error("BUSY", "Đang cấp quyền ảnh/video", null); return@setMethodCallHandler }
                mediaPermissionResult = result
                requestPermissions(BackupMediaLibrary.permissions(), 6221)
                return@setMethodCallHandler
            }
            if (call.method == "deviceMediaThumbnail") {
                try { localPreviews.execute {
                    try {
                        val bytes = DevicePhotos.thumbnail(applicationContext, text("uri"), args["large"] == true)
                        main.post { result.success(bytes) }
                    } catch (_: Exception) { main.post { result.error("MEDIA", "Chưa đọc được ảnh xem trước trên điện thoại", null) } }
                } } catch (_: Exception) { result.success(null) }
                return@setMethodCallHandler
            }
            if (call.method == "deviceMediaOpen") {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(DevicePhotos.mediaUri(text("uri")), if (args["video"] == true) "video/*" else "image/*")
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                    result.success(null)
                } catch (_: Exception) { result.error("MEDIA", "Chưa có ứng dụng mở loại tệp này trên điện thoại", null) }
                return@setMethodCallHandler
            }
            if (call.method == "backupContinuousStart") {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 6220)
                }
                try { BackupContinuousService.start(this); result.success(null) }
                catch (_: Exception) { result.error("BACKUP", "Chưa bật được sao lưu tự động. Hãy thử lại từ trang Sao lưu.", null) }
                return@setMethodCallHandler
            }
            if (call.method == "restoreBrowsingOrientation") {
                browsingOrientation.restore(args["portrait"] as? Boolean ?: true)
                result.success(true)
                return@setMethodCallHandler
            }
            if (call.method == "mediaPlayback") {
                mediaPlaying = args["active"] as? Boolean ?: false
                if (mediaPlaying) {
                    browsingOrientation.clear()
                    invalidatePreviews()
                } else {
                    browsingOrientation.resume()
                }
                result.success(null)
                return@setMethodCallHandler
            }
            if (call.method == "backupPickFolder") {
                if (folderResult != null) { result.error("BUSY", "Đang chọn thư mục", null); return@setMethodCallHandler }
                folderResult = result
                try {
                    startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or Intent.FLAG_GRANT_PREFIX_URI_PERMISSION)
                    }, 6202)
                } catch (_: Exception) { folderResult = null; result.error("FOLDER", "Thiết bị chưa có trình chọn thư mục", null) }
                return@setMethodCallHandler
            }
            if (call.method == "mediaPreview" || call.method == "sourcePreview") {
                val queued = System.nanoTime()
                val generation = previewGeneration.get()
                try {
                    // Disk hits do not wait behind slow network/codec work.
                    localPreviews.execute {
                        val cached = cachedPreview(text("cacheKey"), freshOnly = true)
                        if (cached.isNotEmpty() || mediaPlaying) {
                            main.post { result.success(cached) }
                        } else try {
                            previews.execute {
                                try {
                                    val value = if (!mediaPlaying && generation == previewGeneration.get() && System.nanoTime() - queued < 15_000_000_000L)
                                        preview(text("path"), text("kind"), text("cacheKey"), generation,
                                            if (call.method == "sourcePreview") text("sessionId") else null) else emptyMap()
                                    main.post { result.success(value) }
                                } catch (_: Exception) {
                                    main.post { result.success(emptyMap<String, Any>()) }
                                }
                            }
                        } catch (_: Exception) { main.post { result.success(emptyMap<String, Any>()) } }
                    }
                } catch (_: Exception) { result.success(emptyMap<String, Any>()) }
                return@setMethodCallHandler
            }
            if (call.method == "exportFile") {
                if (exportResult != null) { result.error("BUSY", "Đang chọn nơi lưu tệp", null); return@setMethodCallHandler }
                val file = File(text("path")).canonicalFile
                if (!file.path.startsWith(cacheDir.canonicalPath + File.separator) || !file.isFile) {
                    result.error("FILE", "Tệp tải xuống không hợp lệ", null); return@setMethodCallHandler
                }
                exportPath = file.path; exportResult = result
                exportModified = (args["modifiedMillis"] as? Number)?.toLong() ?: 0L
                exportTaken = (args["takenMillis"] as? Number)?.toLong() ?: 0L
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE); type = "application/octet-stream"
                    putExtra(Intent.EXTRA_TITLE, text("name").substringAfterLast('/').substringAfterLast('\\'))
                }
                startActivityForResult(intent, 6201)
                return@setMethodCallHandler
            }
            if (call.method == "initialLink") { result.success(intent?.dataString); return@setMethodCallHandler }
            if (call.method == "downloadSelection") {
                batchDownloads.begin(args["items"] as? List<*> ?: emptyList<Any>(), result)
                return@setMethodCallHandler
            }
            if (call.method in setOf("connect", "mount", "disconnect", "cancelConnection", "networkLogout", "remove", "removeTree", "rename", "trash", "trashRestore", "trashPurge")) {
                invalidatePreviews()
            }
            workers.execute {
                try {
                    val value: Any? = when (call.method) {
                        "networkStart" -> { Nasnet.updateInterfaces(interfaces()); Nasnet.start(File(filesDir, "tailnet").path); null }
                        "networkState" -> Nasnet.state()
                        "networkHasSession" -> File(filesDir, "tailnet/tailscaled.state").isFile
                        "backupGet" -> BackupStore.publicState(applicationContext)
                        "transferParallelGet" -> TransferSettings.get(applicationContext)
                        "transferParallelSet" -> { TransferSettings.set(applicationContext, (args["count"] as Number).toInt()); null }
                        "uploadSelection" -> batchUploads.run(args["items"] as? List<*> ?: emptyList<Any>())
                        "deviceMediaPage" -> DevicePhotos.page(applicationContext, (args["beforeModified"] as? Number)?.toLong() ?: 0L, (args["beforeId"] as? Number)?.toLong() ?: 0L, (args["limit"] as? Number)?.toInt() ?: 80)
                        "deviceMediaStates" -> DevicePhotos.states(applicationContext, text("signature"), args["items"] as? List<*> ?: emptyList<Any>())
                        "backupNasStates" -> DevicePhotos.nasStates(applicationContext, text("host"), text("user"), text("share"), args["remote"] == true, args["items"] as? List<*> ?: emptyList<Any>())
                        "backupRecheck" -> { BackupStore.recheck(applicationContext); null }
                        "backupHistory" -> BackupStore.history(applicationContext, text("query"), (args["offset"] as? Number)?.toInt() ?: 0,
                            (args["snapshot"] as? Number)?.toLong() ?: System.currentTimeMillis())
                        "backupSave" -> { BackupStore.save(applicationContext, text("profile")); null }
                        "backupRun" -> { BackupStore.run(applicationContext, true); null }
                        "backupStop" -> { BackupStore.stop(applicationContext); null }
                        "networkDiscover" -> Nasnet.discover()
                        "sourceStart" -> Nasnet.sourceStart(text("share"))
                        "sourceList" -> Nasnet.sourceList(text("sessionId"), text("path"), (args["offset"] as? Number)?.toLong() ?: 0L, (args["limit"] as? Number)?.toLong() ?: 500L)
                        "sourceMetadata" -> Nasnet.sourceMetadata(text("sessionId"), text("path"))
                        "sourceMediaURL" -> Nasnet.sourceMediaURL(text("sessionId"), text("path"))
                        "sourceStop" -> { Nasnet.sourceStop(text("sessionId")); null }
                        "backupMetadata" -> Nasnet.backupMetadata(text("path"))
                        "mediaURL" -> Nasnet.mediaURL(text("path"))
                        "mediaCachedPreview" -> cachedPreview(text("cacheKey"))
                        "pdfOpen" -> pdfs.open(text("url"))
                        "officePreview" -> OfficePreview.open(text("url"), text("name"), cacheDir)
                        "pdfPage" -> pdfs.page(text("id"), (args["page"] as? Number)?.toInt() ?: 0,
                            (args["width"] as? Number)?.toInt() ?: 1200)
                        "pdfClose" -> { pdfs.close(text("id")); null }
                        "networkLogin" -> {
                            val url = Nasnet.loginURL()
                            main.post {
                                try {
                                    if (url.isNotEmpty()) {
                                        val uri = android.net.Uri.parse(url)
                                        require(uri.scheme == "https" && uri.host == "login.tailscale.com")
                                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                                    }
                                    result.success(null)
                                } catch (_: Exception) {
                                    result.error("BROWSER", "Không mở được trình duyệt đăng nhập. Kiểm tra trình duyệt trên thiết bị.", null)
                                }
                            }
                            return@execute
                        }
                        "networkLogout" -> { Nasnet.logout(); null }
                        "connect" -> Nasnet.connect(text("host"), text("user"), text("password"), text("domain"), remote())
                        "cancelConnection" -> { Nasnet.cancelConnection(); null }
                        "disconnect" -> { Nasnet.disconnect(); null }
                        "mount" -> Nasnet.mount(text("share"))
                        "list" -> Nasnet.list(text("path"))
                        "probeFile" -> { Nasnet.probeFile(text("path")); null }
                        "mkdir" -> { Nasnet.mkdir(text("path")); null }
                        "rename" -> { Nasnet.rename(text("from"), text("to")); null }
                        "remove" -> { Nasnet.remove(text("path")); null }
                        "removeTree" -> { Nasnet.removeTree(text("path")); null }
                        "trash" -> Nasnet.trash(text("path"))
                        "trashList" -> Nasnet.trashList((args["offset"] as? Number)?.toLong() ?: 0L)
                        "trashRestore" -> Nasnet.trashRestore(text("id"))
                        "trashPurge" -> { Nasnet.trashPurge(text("id")); null }
                        "upload" -> { TransferSettings.apply(applicationContext); Nasnet.upload(text("source"), text("path")); null }
                        "download" -> {
                            TransferSettings.apply(applicationContext)
                            val file = File(text("destination")).canonicalFile
                            require(file.path.startsWith(cacheDir.canonicalPath + File.separator)) { "Đường dẫn tải xuống không hợp lệ" }
                            Nasnet.download(text("path"), file.path); null
                        }
                        "transferState" -> Nasnet.transferState()
                        "cancelTransfer" -> { batchDownloads.cancel(); batchUploads.cancel(); Nasnet.cancelTransfer(); null }
                        "routerRequest" -> Nasnet.routerRequest(text("host"), text("body"), remote())
                        else -> { main.post { result.notImplemented() }; return@execute }
                    }
                    main.post { result.success(value) }
                } catch (error: Exception) {
                    // Trash-list diagnostics contain only the internal metadata path,
                    // never the connection arguments or authentication material.
                    if (call.method == "trashList") android.util.Log.w("MyNasTrash", error.message ?: "trashList failed")
                    // Do not log call arguments, credentials, auth URLs or node state.
                    main.post { result.error("NAS", error.message ?: "Chưa hoàn tất thao tác", null) }
                }
            }
        }
        val callback = object : ConnectivityManager.NetworkCallback() {
            private fun update() { workers.execute { try { Nasnet.updateInterfaces(interfaces()) } catch (_: Exception) {} } }
            override fun onAvailable(network: Network) = update()
            override fun onLost(network: Network) = update()
            override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) = update()
            override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) = update()
        }
        networkCallback = callback
        (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(callback)
    }

    override fun onResume() {
        super.onResume()
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        workers.execute { BackupContinuousService.resumeIfEnabled(applicationContext) }
        workers.execute { try { Nasnet.updateInterfaces(interfaces()) } catch (_: Exception) {} }
    }

    override fun onPause() {
        window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        super.onPause()
    }

    private fun invalidatePreviews() {
        previewGeneration.incrementAndGet()
        val pending = previewReaders.toList()
        workers.execute { pending.forEach { try { it.close() } catch (_: Exception) {} } }
    }

    private fun writePreviewFile(target: File, write: (File) -> Unit) {
        val temporary = File.createTempFile(target.nameWithoutExtension + "-", ".tmp", target.parentFile)
        try {
            write(temporary)
            check(temporary.renameTo(target)) { "Không lưu được ảnh xem trước" }
        } finally { temporary.delete() }
    }

    private fun cachedPreview(cacheKey: String, freshOnly: Boolean = false): Map<String, Any> {
        val folder = File(cacheDir, "media-previews")
        // Called only by localPreviews or the background method-call worker.
        if (previewCacheSweepStarted.compareAndSet(false, true)) PreviewCachePolicy.trim(folder)
        val key = MessageDigest.getInstance("SHA-256").digest(cacheKey.toByteArray()).joinToString("") { "%02x".format(it) }
        val output = File(folder, "$key.jpg")
        val metadata = File(folder, "$key.json")
        if (!metadata.isFile) return emptyMap()
        return try {
            val saved = JSONObject(metadata.readText())
            if (freshOnly && !((saved.optBoolean("hasThumbnail") && output.isFile) ||
                    saved.optLong("retryAfter") > System.currentTimeMillis())) return emptyMap()
            metadata.setLastModified(System.currentTimeMillis())
            mutableMapOf<String, Any>("durationMs" to saved.optLong("durationMs")).apply {
                if (output.isFile) put("thumbnail", output.path)
            }
        } catch (_: Exception) { emptyMap() }
    }

    private fun preview(path: String, kind: String, cacheKey: String, generation: Int, sourceSession: String? = null): Map<String, Any> {
        val folder = File(cacheDir, "media-previews").apply { mkdirs() }
        val key = MessageDigest.getInstance("SHA-256").digest(cacheKey.toByteArray()).joinToString("") { "%02x".format(it) }
        val output = File(folder, "$key.jpg")
        val metadata = File(folder, "$key.json")
        if (metadata.isFile) {
            try {
                val saved = JSONObject(metadata.readText())
                if ((saved.optBoolean("hasThumbnail") && output.isFile) ||
                    saved.optLong("retryAfter") > System.currentTimeMillis()) {
                    metadata.setLastModified(System.currentTimeMillis())
                    return mutableMapOf<String, Any>("durationMs" to saved.optLong("durationMs")).apply {
                        if (output.isFile) put("thumbnail", output.path)
                    }
                }
            } catch (_: Exception) { /* Rebuild damaged cache metadata. */ }
        }
        val url = if (sourceSession == null) Nasnet.mediaURL(path) else Nasnet.sourceMediaURL(sourceSession, path)
        if (generation != previewGeneration.get()) return emptyMap()
        var bitmap: Bitmap? = null
        var duration = 0L
        if (kind == "video") {
            val retriever = MediaMetadataRetriever()
            val reader = PreviewRangeReader(url)
            previewReaders.add(reader)
            if (generation != previewGeneration.get()) { reader.close(); previewReaders.remove(reader); return emptyMap() }
            val source = object : MediaDataSource() {
                override fun getSize() = reader.size()
                override fun readAt(position: Long, buffer: ByteArray, offset: Int, size: Int) = reader.readAt(position, buffer, offset, size)
                override fun close() = reader.close()
            }
            try {
                retriever.setDataSource(source)
                duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
                bitmap = if (Build.VERSION.SDK_INT >= 27) retriever.getScaledFrameAtTime(0, MediaMetadataRetriever.OPTION_CLOSEST_SYNC, 320, 240)
                    else retriever.getFrameAtTime(0, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
            } catch (_: Exception) { /* Keep duration even when this codec cannot produce a frame. */ }
            finally { try { retriever.release() } finally { reader.close(); previewReaders.remove(reader) } }
        } else {
            val reader = ImagePreviewReader(url, preferEmbedded = path.substringAfterLast('.').lowercase() in setOf("jpg", "jpeg"))
            previewReaders.add(reader)
            try {
                if (generation != previewGeneration.get()) return emptyMap()
                val data = reader.read { embedded ->
                    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                    BitmapFactory.decodeByteArray(embedded, 0, embedded.size, bounds)
                    maxOf(bounds.outWidth, bounds.outHeight) >= 96 && minOf(bounds.outWidth, bounds.outHeight) >= 48
                }
                val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeByteArray(data, 0, data.size, options)
                if (options.outWidth > 0 && options.outHeight > 0) {
                    options.inSampleSize = 1
                    while (maxOf(options.outWidth, options.outHeight) / options.inSampleSize > 640) options.inSampleSize *= 2
                    options.inJustDecodeBounds = false
                    bitmap = BitmapFactory.decodeByteArray(data, 0, data.size, options)
                }
            } finally { reader.close(); previewReaders.remove(reader) }
        }

        val result = mutableMapOf<String, Any>("durationMs" to duration)
        if (generation != previewGeneration.get()) { bitmap?.recycle(); return emptyMap() }
        PreviewCachePolicy.withWrites {
            bitmap?.let { frame ->
                try {
                    val scale = minOf(1f, 320f / maxOf(frame.width, frame.height))
                    val thumb = if (scale < 1f) Bitmap.createScaledBitmap(frame, maxOf(1,(frame.width*scale).toInt()), maxOf(1,(frame.height*scale).toInt()), true) else frame
                    writePreviewFile(output) { file ->
                        file.outputStream().use { check(thumb.compress(Bitmap.CompressFormat.JPEG, 75, it)) }
                    }
                    if (thumb !== frame) thumb.recycle()
                    result["thumbnail"] = output.path
                } finally { frame.recycle() }
            }
            writePreviewFile(metadata) { file ->
                file.writeText(JSONObject().put("durationMs", duration).put("hasThumbnail", output.isFile)
                    .put("retryAfter", if (output.isFile) 0L else System.currentTimeMillis() + 60_000).toString())
            }
            PreviewCachePolicy.trim(folder)
        }
        return result
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent); setIntent(intent)
        intent.dataString?.let { channel?.invokeMethod("incomingLink", it) }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 6221) {
            mediaPermissionResult?.success(BackupMediaLibrary.state(this))
            mediaPermissionResult = null
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (batchDownloads.onResult(requestCode, resultCode, data)) return
        if (requestCode == 6202) {
            val reply = folderResult ?: return
            folderResult = null
            val uri = data?.data
            if (resultCode != Activity.RESULT_OK || uri == null) { reply.success(null); return }
            try {
                contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
                var name = "Thư mục ảnh"
                val doc = android.provider.DocumentsContract.buildDocumentUriUsingTree(uri, android.provider.DocumentsContract.getTreeDocumentId(uri))
                contentResolver.query(doc, arrayOf(android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) name = it.getString(0) }
                reply.success(mapOf("uri" to uri.toString(), "name" to name))
            } catch (_: Exception) { reply.error("FOLDER", "Không giữ được quyền đọc. Hãy chọn thư mục trong bộ nhớ thiết bị.", null) }
            return
        }
        if (requestCode != 6201) return
        val result = exportResult ?: return
        val source = exportPath
        val modified = exportModified
        val taken = exportTaken
        exportResult = null; exportPath = null
        exportModified = 0L; exportTaken = 0L
        if (resultCode != Activity.RESULT_OK || data?.data == null || source == null) { result.success(false); return }
        workers.execute {
            try {
                contentResolver.openOutputStream(data.data!!, "w")!!.use { output -> File(source).inputStream().use { it.copyTo(output) } }
                if (modified > 0) try {
                    contentResolver.update(data.data!!, ContentValues().apply {
                        put(DocumentsContract.Document.COLUMN_LAST_MODIFIED, modified)
                    }, null, null)
                } catch (_: Exception) { /* Some SAF providers do not support modified-time restoration. */ }
                if (taken > 0) try {
                    contentResolver.update(data.data!!, ContentValues().apply {
                        put(MediaStore.Images.ImageColumns.DATE_TAKEN, taken)
                    }, null, null)
                } catch (_: Exception) { /* Embedded capture time remains in the downloaded bytes. */ }
                main.post { result.success(true) }
            } catch (error: Exception) { main.post { result.error("EXPORT", error.message, null) } }
        }
    }

    override fun onDestroy() {
        batchDownloads.close()
        batchUploads.cancel()
        browsingOrientation.clear()
        PlaybackService.command = null
        playbackChannel = null
        stopService(Intent(this, PlaybackService::class.java))
        invalidatePreviews()
        previews.shutdownNow()
        localPreviews.shutdownNow()
        pdfs.closeAll()
        networkCallback?.let { try { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(it) } catch (_: Exception) {} }
        super.onDestroy()
    }
}
