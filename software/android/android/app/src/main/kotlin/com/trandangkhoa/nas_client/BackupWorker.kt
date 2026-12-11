package com.trandangkhoa.nas_client

import android.content.Context
import android.app.NotificationManager
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.work.*
import com.trandangkhoa.bridge.nasnet.Nasnet
import go.Seq
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.NetworkInterface
import java.security.KeyStore
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.*
import java.util.concurrent.TimeUnit
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.ConcurrentHashMap
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

object BackupStore {
    private const val TAG = "khoanas-photo-backup"
    private const val ALIAS = "khoanas-backup-v1"
    private fun prefs(c: Context) = c.getSharedPreferences("photo-backup", Context.MODE_PRIVATE)
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    @Synchronized fun read(c: Context): JSONObject {
        val value = prefs(c).getString("profile", null) ?: return JSONObject()
        val data = Base64.decode(value, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, data.copyOfRange(0, 12)))
        return JSONObject(String(cipher.doFinal(data.copyOfRange(12, data.size)), Charsets.UTF_8))
    }
    @Synchronized private fun write(c: Context, profile: JSONObject) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val data = cipher.iv + cipher.doFinal(profile.toString().toByteArray(Charsets.UTF_8))
        check(prefs(c).edit().putString("profile", Base64.encodeToString(data, Base64.NO_WRAP)).commit())
    }
    fun publicState(c: Context): String {
        val profile = read(c)
        profile.put("hasPassword", profile.optString("password").isNotEmpty()).remove("password")
        val status = JSONObject(prefs(c).getString("status", "{}")!!)
        val infos = WorkManager.getInstance(c).getWorkInfosForUniqueWork("$TAG-now").get()
        status.put("running", BackupWorker.busy.get())
        status.put("watching", profile.optBoolean("enabled") && profile.optBoolean("continuous"))
        status.put("connected", BackupWorker.sessions.isNotEmpty())
        status.put("mediaAccess", JSONObject(BackupMediaLibrary.state(c)))
        status.put("queued", infos.any { it.state == WorkInfo.State.ENQUEUED || it.state == WorkInfo.State.BLOCKED })
        if (BackupWorker.sessions.isNotEmpty()) {
            status.put("transfer", BackupWorker.progress())
        }
        val completed = if (profile.optString("id").isEmpty()) JSONObject().put("count", 0).put("items", JSONArray())
            else BackupIndex(c).use { it.summary(destination(profile)) }
        return JSONObject().put("parallel", TransferSettings.get(c)).put("profile", profile).put("status", status).put("completed", completed).toString()
    }
    fun destination(p: JSONObject) = hash("${p.getString("host")}\n${p.getString("share")}\n${p.getString("path")}")
    fun history(c: Context, query: String, offset: Int, snapshot: Long): String {
        val profile = read(c)
        if (profile.optString("id").isEmpty()) return JSONObject().put("items", JSONArray()).put("count", 0).put("total", 0).put("next", -1).toString()
        return BackupIndex(c).use { it.summary(destination(profile), query, offset, snapshot) }.toString()
    }
    fun save(c: Context, value: String) {
        require(!BackupWorker.busy.get()) { "Dừng sao lưu trước khi sửa thiết lập" }
        val p = JSONObject(value)
        val old = read(c)
        val host = p.optString("host").trim()
        val octets = host.split('.').map { it.toIntOrNull() ?: -1 }
        require(octets.size == 4 && octets.all { it in 0..255 } &&
            (octets[0] == 10 || octets[0] == 192 && octets[1] == 168 || octets[0] == 172 && octets[1] in 16..31 || octets[0] == 100 && octets[1] in 64..127)) { "Nhập IP LAN hoặc Tailscale của NAS" }
        p.put("host", host).put("user", p.optString("user").trim())
        require(p.optString("user").isNotEmpty()) { "Nhập tài khoản SMB" }
        require(p.optString("share").isNotBlank() && !p.optString("share").contains(Regex("[/\\\\\u0000]"))) { "Nhập tên chia sẻ SMB" }
        val root = p.optString("path", "Anh-sao-luu").replace('\\', '/').trim('/')
        require(root.isNotBlank() && root.split('/').all { it != ".." && it != "." && it.isNotBlank() && !it.contains(Regex("[<>:\"|?*\u0000]")) }) { "Thư mục đích không hợp lệ" }
        p.put("path", root)
        val sourceMode = p.optString("sourceMode", "folders")
        require(sourceMode in listOf("folders", "library")) { "Nguồn sao lưu không hợp lệ" }
        p.put("sourceMode", sourceMode)
        val sources = p.optJSONArray("sources") ?: JSONArray()
        p.put("sources", sources)
        require(sources.length() <= 16 && (sourceMode == "library" || sources.length() >= 1)) { "Chọn từ 1 đến 16 thư mục nguồn" }
        if (sourceMode == "library") BackupMediaLibrary.requireAccess(c, p)
        val granted = c.contentResolver.persistedUriPermissions.filter { it.isReadPermission }.map { it.uri.toString() }.toSet()
        if (sourceMode == "folders") for (i in 0 until sources.length()) require(granted.contains(sources.getJSONObject(i).getString("uri"))) { "Chọn lại thư mục để cấp quyền đọc" }
        require(p.optBoolean("images", true) || p.optBoolean("videos", true)) { "Chọn ảnh hoặc video để sao lưu" }
        p.put("continuous", p.optBoolean("continuous", false))
        require(p.optInt("minutes", 60) in listOf(15, 60, 360, 1440)) { "Lịch sao lưu không hợp lệ" }
        if (p.optString("password").isEmpty() && listOf("host", "user", "remote").all { p.opt(it) == old.opt(it) }) p.put("password", old.optString("password"))
        require(p.optString("password").isNotEmpty()) { "Nhập mật khẩu SMB cho sao lưu" }
        if (listOf("host", "share", "path").all { p.opt(it) == old.opt(it) }) p.put("verifyAfter", old.optLong("verifyAfter"))
        p.put("id", UUID.randomUUID().toString())
        WorkManager.getInstance(c).cancelAllWorkByTag(TAG).result.get()
        write(c, p)
        // Release only source grants explicitly removed from this feature.
        val kept = (0 until sources.length()).map { sources.getJSONObject(it).getString("uri") }.toSet()
        val previous = old.optJSONArray("sources") ?: JSONArray()
        for (i in 0 until previous.length()) {
            val uri = previous.getJSONObject(i).getString("uri")
            if (uri !in kept) try { c.contentResolver.releasePersistableUriPermission(Uri.parse(uri), android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION) } catch (_: Exception) {}
        }
        if (p.optBoolean("enabled")) {
            val interval = if (p.optBoolean("continuous")) 15L else p.optInt("minutes", 60).toLong()
            val request = PeriodicWorkRequest.Builder(BackupWorker::class.java, interval, TimeUnit.MINUTES)
                .setConstraints(constraints(p)).setInputData(workDataOf("profile" to p.getString("id")))
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).addTag(TAG).build()
            WorkManager.getInstance(c).enqueueUniquePeriodicWork(TAG, ExistingPeriodicWorkPolicy.CANCEL_AND_REENQUEUE, request)
        }
        if (p.optBoolean("enabled") && p.optBoolean("continuous")) watch(c, p)
        else c.stopService(android.content.Intent(c, BackupContinuousService::class.java))
        if (p.optBoolean("enabled")) run(c)
        status(c, "Đã lưu thiết lập", "", 0)
    }
    fun resumeAutomatic(c: Context, scanNow: Boolean = false) {
        val p = read(c)
        c.getSystemService(NotificationManager::class.java).cancel(4202)
        if (!p.optBoolean("enabled") || !p.optBoolean("continuous")) return
        watch(c, p, ExistingWorkPolicy.KEEP)
        val fallback = PeriodicWorkRequest.Builder(BackupWorker::class.java, 15, TimeUnit.MINUTES)
            .setConstraints(constraints(p)).setInputData(workDataOf("profile" to p.getString("id")))
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).addTag(TAG).build()
        WorkManager.getInstance(c).enqueueUniquePeriodicWork(TAG, ExistingPeriodicWorkPolicy.UPDATE, fallback)
        if (scanNow) run(c)
    }
    fun recheck(c: Context) {
        check(BackupWorker.busy.compareAndSet(false, true)) { "Đang gửi tệp. Hãy chờ lượt hiện tại kết thúc rồi kiểm tra lại." }
        try {
            val p = read(c)
            require(p.optString("id").isNotEmpty()) { "Lưu thiết lập trước khi sao lưu lại" }
            p.put("verifyAfter", maxOf(System.currentTimeMillis(), p.optLong("verifyAfter") + 1))
            write(c, p)
            status(c, "Đã yêu cầu kiểm tra lại toàn bộ ảnh và video", "", 0)
        } finally { BackupWorker.busy.set(false) }
        run(c, true)
    }
    fun watch(c: Context, p: JSONObject, policy: ExistingWorkPolicy = ExistingWorkPolicy.REPLACE) {
        if (!p.optBoolean("enabled") || !p.optBoolean("continuous")) return
        val triggers = Constraints.Builder()
            .setRequiredNetworkType(if (p.optBoolean("wifi", true)) NetworkType.UNMETERED else NetworkType.CONNECTED)
            .setRequiresCharging(p.optBoolean("charging", false)).setRequiresBatteryNotLow(true)
            .setTriggerContentUpdateDelay(2, TimeUnit.SECONDS)
            .setTriggerContentMaxDelay(30, TimeUnit.SECONDS)
        val sources = p.getJSONArray("sources")
        for (i in 0 until sources.length()) triggers.addContentUriTrigger(Uri.parse(sources.getJSONObject(i).getString("uri")), true)
        if (p.optString("sourceMode") == "library") triggers.addContentUriTrigger(android.provider.MediaStore.Files.getContentUri("external"), true)
        if (p.optBoolean("images", true)) triggers.addContentUriTrigger(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, true)
        if (p.optBoolean("videos", true)) triggers.addContentUriTrigger(android.provider.MediaStore.Video.Media.EXTERNAL_CONTENT_URI, true)
        val request = OneTimeWorkRequest.Builder(BackupChangeWorker::class.java).setConstraints(triggers.build())
            .setInputData(workDataOf("profile" to p.getString("id"))).addTag(TAG).build()
        WorkManager.getInstance(c).enqueueUniqueWork("$TAG-changes", policy, request)
    }
    private fun constraints(p: JSONObject) = Constraints.Builder()
        .setRequiredNetworkType(if (p.optBoolean("wifi", true)) NetworkType.UNMETERED else NetworkType.CONNECTED)
        .setRequiresCharging(p.optBoolean("charging", false)).setRequiresBatteryNotLow(true).build()
    fun run(c: Context, userInitiated: Boolean = false, followUp: Boolean = false) {
        val p = read(c)
        require(p.optString("id").isNotEmpty()) { "Lưu thiết lập trước khi sao lưu" }
        val manager = WorkManager.getInstance(c)
        // A manual retry should not inherit hours of backoff from a failed run.
        // Keep an active transfer; only replace a pending retry on explicit tap.
        if (BackupWorker.busy.get()) {
            if (userInitiated) return
            BackupWorker.rescanRequested.set(true)
            // If completion raced this request, enqueue below instead of leaving
            // a dirty flag behind after the finishing worker already drained it.
            if (BackupWorker.busy.get()) return
        }
        val active = manager.getWorkInfosForUniqueWork("$TAG-now").get().any { it.state == WorkInfo.State.RUNNING }
        if (active && userInitiated) return
        val request = OneTimeWorkRequest.Builder(BackupWorker::class.java).setConstraints(constraints(p))
            .setInputData(workDataOf("profile" to p.getString("id"))).addTag(TAG)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).build()
        val policy = when {
            followUp || active -> ExistingWorkPolicy.APPEND_OR_REPLACE
            userInitiated -> ExistingWorkPolicy.REPLACE
            else -> ExistingWorkPolicy.KEEP
        }
        manager.enqueueUniqueWork("$TAG-now", policy, request)
        status(c, "Đang chờ mạng, pin và lịch Android", "", 0)
    }
    fun stop(c: Context) {
        val p = read(c).put("enabled", false).put("id", UUID.randomUUID().toString())
        write(c, p)
        c.stopService(android.content.Intent(c, BackupContinuousService::class.java))
        WorkManager.getInstance(c).cancelAllWorkByTag(TAG)
        BackupWorker.sessions.toList().forEach { Nasnet.backupStop(it) }
        status(c, "Đã dừng • tự sao lưu đã tắt", "", 0)
    }
    fun itemStatus(c: Context) = JSONObject(prefs(c).getString("status", "{}")!!).optString("item")
    fun status(c: Context, message: String, file: String, count: Int, item: String = "") {
        val status = JSONObject().put("message", message).put("item", item).put("file", file).put("count", count).put("time", System.currentTimeMillis())
        prefs(c).edit().putString("status", status.toString()).apply()
    }
    fun hash(value: String) = MessageDigest.getInstance("SHA-256").digest(value.toByteArray()).joinToString("") { "%02x".format(it) }
    fun interfaces(): String {
        val result = JSONArray()
        for (net in Collections.list(NetworkInterface.getNetworkInterfaces())) {
            val addresses = JSONArray()
            for (address in net.interfaceAddresses) address.address.hostAddress?.substringBefore('%')?.let { addresses.put("$it/${address.networkPrefixLength}") }
            result.put(JSONObject().put("name",net.name).put("index",net.index).put("mtu",net.mtu).put("up",net.isUp).put("loopback",net.isLoopback).put("addresses",addresses))
        }
        return result.toString()
    }
}

class BackupWorker(c: Context, p: WorkerParameters) : Worker(c,p) {
    companion object {
        val busy = AtomicBoolean(false)
        val rescanRequested = AtomicBoolean(false)
        val sessions = ConcurrentHashMap.newKeySet<String>()
        val activeKeys = ConcurrentHashMap.newKeySet<String>()
        fun progress(): JSONObject {
            var done = 0L; var total = 0L
            for (id in sessions.toList()) try {
                val p = JSONObject(Nasnet.backupProgress(id))
                done += p.optLong("done"); total += p.optLong("total")
            } catch (_: Exception) { }
            return JSONObject().put("done", done).put("total", total)
        }
    }
    private val ownSessions = ConcurrentHashMap<Long, String>()
    private val aborted = AtomicBoolean(false)
    private fun stopSessions() { aborted.set(true); ownSessions.values.toList().forEach { Nasnet.backupStop(it); sessions.remove(it) } }
    override fun onStopped() { stopSessions() }
    override fun doWork(): Result {
        if (!busy.compareAndSet(false,true)) return Result.retry()
        val c = applicationContext
        var count = 0
        val deadline = System.currentTimeMillis() + 7*60*1000
        val notifications = lazy { BackupNotifications(c, id) }
        val ticker = Executors.newSingleThreadScheduledExecutor()
        var foreground = false
        try {
            val p = BackupStore.read(c)
            if (p.optString("id") != inputData.getString("profile")) return Result.success()
            Seq.setContext(c)
            TransferSettings.apply(c)
            count = BackupSweep.run(c, p, {
                ownSessions.computeIfAbsent(Thread.currentThread().id) {
                    Seq.setContext(c)
                    Nasnet.updateInterfaces(BackupStore.interfaces())
                    if (p.optBoolean("remote", true)) Nasnet.start(File(c.filesDir,"tailnet").path)
                    val id = Nasnet.backupStart(p.getString("host"),p.getString("user"),p.getString("password"),p.getString("share"),p.optBoolean("remote",true))
                    sessions.add(id)
                    if (isStopped || aborted.get()) { Nasnet.backupStop(id); sessions.remove(id); throw InterruptedException() }
                    id
                }
            }, deadline, abort = { stopSessions() }, beforeTransfer = { name ->
              synchronized(notifications) {
                notifications.value.name = if (activeKeys.size > 1) "Đang gửi ${activeKeys.size} tệp cùng lúc" else name
                if (!foreground) {
                    setForegroundAsync(notifications.value.foreground()).get(10, TimeUnit.SECONDS)
                    foreground = true
                    ticker.scheduleAtFixedRate({
                        try {
                            val progress = progress()
                            val total = progress.optLong("total")
                            val percent = if (total > 0) ((progress.optLong("done") * 100.0 / total).toInt()).coerceIn(0,100) else null
                            notifications.value.update(percent)
                        } catch (_: Exception) { /* Progress can be unavailable during reconnect. */ }
                    }, 0, 1, TimeUnit.SECONDS)
                } else notifications.value.update(null)
              }
            }) { isStopped }
            if (!isStopped) BackupStore.status(c, if (count > 0) "Đã hoàn tất • $count tệp trong lượt này" else "Đã kiểm tra • chờ ảnh mới", "", count)
            return Result.success()
        } catch (_: SecurityException) {
            BackupStore.status(c,"Mất quyền đọc: mở Sao lưu để cấp lại quyền","",count)
            return Result.failure()
        } catch (error: Exception) {
            if (!isStopped) BackupStore.status(c,UserErrors.backup(error),"",count)
            return Result.retry()
        } finally {
            ticker.shutdownNow()
            if (notifications.isInitialized()) notifications.value.clear()
            stopSessions()
            activeKeys.clear(); busy.set(false)
            // A MediaStore event may arrive after the current cursor snapshot.
            // Append after this job (also when it is still RUNNING in WorkManager),
            // instead of KEEP dropping the event or waiting for the 15-minute fallback.
            if (rescanRequested.getAndSet(false)) try {
                if (BackupStore.read(c).optBoolean("enabled")) BackupStore.run(c, followUp = true)
            } catch (_: Exception) { /* The persisted periodic fallback remains registered. */ }
        }
    }
}

object BackupSweep {
    // Reuse one read handle for the common idle scan. Only pending sources need
    // worker-local databases; reopening SQLite for every completed photo adds
    // avoidable work to each MediaStore event on large phone libraries.
    private fun alreadyCompleted(p: JSONObject, source: String, id: String, size: Long, modified: Long, index: BackupIndex): Boolean {
        if (modified <= 0) return false
        val version = BackupIdentity.version(source, id, size, modified.toString())
        val scope = BackupIdentity.scope(p.getString("host"), p.getString("share"), p.getString("path"), version)
        return !index.target(scope, p.optLong("verifyAfter")).isNullOrEmpty()
    }
    private fun copy(c: Context, p: JSONObject, source: String, id: String, uri: Uri, name: String, size: Long, modified: Long, index: BackupIndex, session: () -> String, check: () -> Unit, count: Int, taken: Long = 0, relativeFolder: String = "", mimeType: String = "", requestOriginalLocation: Boolean = false, beforeTransfer: (String) -> Unit, claimed: MutableSet<String>): Boolean {
        val revision = if (modified>0) "$modified" else c.contentResolver.openInputStream(uri)!!.use { stream ->
            val digest=MessageDigest.getInstance("SHA-256");val buffer=ByteArray(1024*1024)
            while (true) { check();val n=stream.read(buffer);if(n<0)break;digest.update(buffer,0,n) }
            digest.digest().joinToString("") { b -> "%02x".format(b) }
        }
        val version = BackupIdentity.version(source, id, size, revision)
        val scope = BackupIdentity.scope(p.getString("host"), p.getString("share"), p.getString("path"), version)
        val safeName = BackupTarget.safeName(name)
        val dot = safeName.lastIndexOf('.')
        val stem=if(dot>0)safeName.substring(0,dot) else safeName
        val suffix=if(dot>0)safeName.substring(dot) else ""
        val sourceName=BackupStore.hash(source).take(8)
        val filename = safeName
        val oldFilename = "${stem}_${version.take(24)}$suffix"
        val month=if(modified>0)SimpleDateFormat("yyyy/MM",Locale.ROOT).format(Date(modified)) else "Khong-ro-ngay"
        val legacy = "${p.getString("path")}/$sourceName/$month/$oldFilename"
        val cleanFolder = BackupTarget.safeFolder(relativeFolder)
        val target = BackupTarget.path(p.getString("path"), cleanFolder, filename)
        val destination = BackupStore.destination(p)
        val completedTarget = index.target(scope, p.optLong("verifyAfter"))
        if (completedTarget != null) {
            if (completedTarget.isEmpty()) index.record(scope, destination, name, legacy, size, modified, taken, enrichOnly = true, sourceFolder = cleanFolder, mimeType = mimeType)
            return false
        }
        // Explicit recheck invalidates only the receipt timestamp. If this exact
        // revision already has an indexed legacy target, let native content-hash
        // verification reuse it instead of creating a second original-name copy.
        val priorTarget = index.target(scope, 0)
        val legacyFallback = BackupTarget.legacyFallback(priorTarget, legacy)
        if (!claimed.add(scope)) return false
        val ownSession = session()
        check()
        BackupWorker.activeKeys.add(scope)
        try {
        beforeTransfer(name)
        BackupStore.status(c,"Đang sao lưu",name,count,scope)
        val result = BackupMediaLibrary.openReadDescriptor(c, uri, requestOriginalLocation)!!.use { descriptor ->
            val fd = ParcelFileDescriptor.dup(descriptor.descriptor.fileDescriptor).detachFd()
            val metadata = JSONObject().put("originalName", name).put("sourceFolder", cleanFolder)
                .put("mimeType", mimeType).put("takenMillis", taken)
                .put("originalLocation", descriptor.originalLocation).toString()
            JSONObject(Nasnet.backupUploadMediaWithMetadataFD(ownSession,fd.toLong(),target,legacyFallback,size,modified,metadata))
        }
        index.record(scope, destination, name, result.getString("path"), size, modified, taken, verifiedAfter = p.optLong("verifyAfter"), sourceFolder = cleanFolder, mimeType = mimeType)
        return true
        } finally { BackupWorker.activeKeys.remove(scope) }
    }
    fun run(c: Context, p: JSONObject, session: () -> String, deadline: Long, restart: () -> Boolean = { false }, beforeTransfer: (String) -> Unit = {}, abort: () -> Unit = {}, stopped: () -> Boolean): Int {
        val count = AtomicInteger()
        val claimed = ConcurrentHashMap.newKeySet<String>()
        fun checkBudget() {
            if (stopped() || Thread.currentThread().isInterrupted) throw InterruptedException()
            if (restart() || System.currentTimeMillis() > deadline) throw BackupSweepBudgetExceeded()
        }
            BackupStore.status(c,"Đang kiểm tra ảnh và video", "",0)
            BackupIndex(c).use { scanIndex ->
            TransferQueue(TransferSettings.get(c), abort).use queueUse@{ queue ->
                if (p.optString("sourceMode", "folders") == "library") {
                    val source = BackupMediaLibrary.source(c)
                    BackupMediaLibrary.scan(c, p, ::checkBudget) { item ->
                        if (alreadyCompleted(p, source, item.uri.toString(), item.size, item.modified, scanIndex)) return@scan
                        queue.submit { BackupIndex(c).use { index ->
                            checkBudget()
                            if (copy(c, p, source, item.uri.toString(), item.uri, item.name, item.size, item.modified, index, session, ::checkBudget, count.get(), item.taken, item.relativePath, item.mimeType, true, beforeTransfer, claimed)) count.incrementAndGet()
                        } }
                    }
                    queue.finish()
                    return@queueUse
                }
                val sources = p.getJSONArray("sources")
                for (i in 0 until sources.length()) {
                    val source = sources.getJSONObject(i)
                    val tree = Uri.parse(source.getString("uri"))
                    data class SourceFolder(val id: String, val depth: Int, val relative: String)
                    val pending = ArrayDeque<SourceFolder>()
                    pending.add(SourceFolder(DocumentsContract.getTreeDocumentId(tree), 0, ""))
                    val seen = mutableSetOf<String>()
                    while (pending.isNotEmpty()) {
                        checkBudget()
                        val folder = pending.removeFirst()
                        val parent = folder.id
                        val depth = folder.depth
                        if (!seen.add(parent)) continue
                        require(seen.size <= 10000 && depth <= 64) { "Quá nhiều thư mục nguồn" }
                        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree,parent)
                        val cols = arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID,DocumentsContract.Document.COLUMN_DISPLAY_NAME,DocumentsContract.Document.COLUMN_MIME_TYPE,DocumentsContract.Document.COLUMN_SIZE,DocumentsContract.Document.COLUMN_LAST_MODIFIED)
                        val cursor = c.contentResolver.query(children,cols,null,null,null) ?: throw IllegalStateException("Mất quyền đọc thư mục")
                        cursor.use {
                            while (it.moveToNext()) {
                                checkBudget()
                                val id = it.getString(0);val name = it.getString(1) ?: "media"
                                val mime = it.getString(2) ?: ""
                                if (mime == DocumentsContract.Document.MIME_TYPE_DIR) { pending.add(SourceFolder(id, depth + 1, listOf(folder.relative, name).filter { it.isNotEmpty() }.joinToString("/")));continue }
                                val ext = name.substringAfterLast('.', "").lowercase(Locale.ROOT)
                                val image = mime.startsWith("image/") || ext in listOf("jpg","jpeg","png","webp","heic","heif","gif","bmp")
                                val video = mime.startsWith("video/") || ext in listOf("mp4","mov","mkv","webm","m4v","3gp","avi")
                                if (!(image && p.optBoolean("images",true) || video && p.optBoolean("videos",true))) continue
                                if (it.isNull(3)) continue
                                val size = it.getLong(3); val modified = it.getLong(4)
                                val uri = DocumentsContract.buildDocumentUriUsingTree(tree,id)
                                if (alreadyCompleted(p, tree.toString(), id, size, modified, scanIndex)) continue
                                // Providers without timestamps need a content fingerprint to detect edits.
                                queue.submit { BackupIndex(c).use { index ->
                                    checkBudget()
                                    if (copy(c, p, tree.toString(), id, uri, name, size, modified, index, session, ::checkBudget, count.get(), relativeFolder = folder.relative, mimeType = mime, beforeTransfer = beforeTransfer, claimed = claimed)) count.incrementAndGet()
                                } }
                            }
                        }
                    }
                }
                queue.finish()
            }
            }
        return count.get()
    }
}

class BackupChangeWorker(c: Context, p: WorkerParameters) : Worker(c, p) {
    override fun doWork(): Result {
        val profile = BackupStore.read(applicationContext)
        if (profile.optString("id") != inputData.getString("profile") || !profile.optBoolean("enabled") || !profile.optBoolean("continuous")) return Result.success()
        if (!isStopped) BackupStore.watch(applicationContext, profile, ExistingWorkPolicy.APPEND_OR_REPLACE)
        BackupStore.run(applicationContext)
        return Result.success()
    }
}
