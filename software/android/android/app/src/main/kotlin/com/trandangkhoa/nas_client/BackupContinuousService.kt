package com.trandangkhoa.nas_client

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.database.ContentObserver
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.provider.MediaStore
import com.trandangkhoa.bridge.nasnet.Nasnet
import go.Seq
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.CopyOnWriteArrayList

/** User-enabled NAS backup connection. Scheduled/URI work remains the fallback. */
class BackupContinuousService : Service() {
    companion object {
        private const val CHANNEL = "nas-continuous-backup"
        private const val NOTIFICATION = 4202
        @Volatile private var instance: BackupContinuousService? = null
        val active: Boolean get() = instance != null
        @Volatile var connected = false
            private set
        fun requestScan() { instance?.apply { scanRequested.set(true); wake.release() } }
        fun start(c: Context) {
            val p = BackupStore.read(c)
            if (!p.optBoolean("enabled") || !p.optBoolean("continuous")) return
            if (active) { requestScan(); return }
            c.startForegroundService(Intent(c, BackupContinuousService::class.java))
        }
        fun resumeIfEnabled(c: Context) {
            try { start(c) } catch (_: Exception) {
                BackupStore.status(c, "Mở Sao lưu để bật lại kết nối nền", "", 0)
            }
        }
    }

    private val worker = Executors.newSingleThreadExecutor()
    private val stopped = AtomicBoolean(false)
    private val scanRequested = AtomicBoolean(true)
    private val wake = Semaphore(0)
    private val handler = Handler(Looper.getMainLooper())
    private val scanSoon = Runnable { scanRequested.set(true); wake.release() }
    private var launched = false
    @Volatile private var ownSession = ""
    private var profileID = ""
    private var openedAt = 0L
    private var lastScan = 0L
    private lateinit var wakeLock: PowerManager.WakeLock
    private val observers = CopyOnWriteArrayList<ContentObserver>()
    private var networkCallback: ConnectivityManager.NetworkCallback? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "KhoaNAS:Backup")
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, "Sao lưu liên tục", NotificationManager.IMPORTANCE_LOW))
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) { scanRequested.set(true); wake.release() }
            override fun onLost(network: Network) { closeLink(); scanRequested.set(true); wake.release() }
            override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) { wake.release() }
        }
        networkCallback = callback
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(callback)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == "stop") {
            stopped.set(true)
            closeLink()
            BackupStore.stop(this)
            stopSelf()
            return START_NOT_STICKY
        }
        val notification = notification("Đang chuẩn bị kết nối NAS")
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
            else startForeground(NOTIFICATION, notification)
        } catch (_: Exception) {
            BackupStore.status(this, "Android chưa cho chạy kết nối liên tục • lịch sao lưu vẫn được giữ", "", 0)
            stopSelf()
            return START_NOT_STICKY
        }
        if (!launched) {
            launched = true
            worker.execute { maintainConnection() }
        } else requestScan()
        return START_NOT_STICKY
    }

    private fun notification(message: String): Notification {
        val open = PendingIntent.getActivity(this, 4202, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop = PendingIntent.getService(this, 4203, Intent(this, BackupContinuousService::class.java)
            .setAction("stop"), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return Notification.Builder(this, CHANNEL).setSmallIcon(android.R.drawable.stat_sys_upload)
            .setContentTitle("Khoa NAS • Sao lưu liên tục").setContentText(message)
            .setContentIntent(open).setOnlyAlertOnce(true).setOngoing(true)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, "Dừng sao lưu", stop).build()).build()
    }

    private fun publish(message: String, count: Int = 0) {
        if (stopped.get()) return
        BackupStore.status(this, message, "", count)
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification(message))
    }

    private fun waitingReason(p: JSONObject): String? {
        val cm = getSystemService(ConnectivityManager::class.java)
        val caps = cm.getNetworkCapabilities(cm.activeNetwork) ?: return "Chờ kết nối mạng"
        if (!caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return "Chờ kết nối mạng"
        if (p.optBoolean("wifi", true) && !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)) return "Chờ Wi-Fi không tính phí"
        val battery = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val charging = (battery?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0
        if (p.optBoolean("charging") && !charging) return "Chờ cắm sạc"
        val level = battery?.getIntExtra(BatteryManager.EXTRA_LEVEL, 100) ?: 100
        val scale = battery?.getIntExtra(BatteryManager.EXTRA_SCALE, 100) ?: 100
        if (!charging && level * 100L < scale * 15L) return "Chờ pin trên 15%"
        return null
    }

    private fun observe(p: JSONObject) {
        observers.forEach { contentResolver.unregisterContentObserver(it) }
        observers.clear()
        val sources = p.getJSONArray("sources")
        val uris = (0 until sources.length()).map { Uri.parse(sources.getJSONObject(it).getString("uri")) }.toMutableList()
        if (p.optString("sourceMode") == "library") uris.add(MediaStore.Files.getContentUri("external"))
        if (p.optBoolean("images", true)) uris.add(MediaStore.Images.Media.EXTERNAL_CONTENT_URI)
        if (p.optBoolean("videos", true)) uris.add(MediaStore.Video.Media.EXTERNAL_CONTENT_URI)
        for (uri in uris) {
            val observer = object : ContentObserver(handler) {
                override fun onChange(selfChange: Boolean) {
                    handler.removeCallbacks(scanSoon)
                    handler.postDelayed(scanSoon, 2000)
                }
            }
            try {
                contentResolver.registerContentObserver(uri, true, observer)
                observers.add(observer)
                if (stopped.get() && observers.remove(observer)) contentResolver.unregisterContentObserver(observer)
            }
            catch (_: SecurityException) { /* The minute scan covers providers without observer access. */ }
        }
    }

    private fun maintainConnection() {
        var failures = 0
        try {
            Seq.setContext(applicationContext)
            while (!stopped.get()) {
                try {
                    val p = BackupStore.read(this)
                    if (!p.optBoolean("enabled") || !p.optBoolean("continuous")) break
                    if (profileID != p.getString("id")) {
                        closeLink(); profileID = p.getString("id"); observe(p); scanRequested.set(true)
                    }
                    val waiting = waitingReason(p)
                    if (waiting != null) { closeLink(); publish(waiting); wake.tryAcquire(30, TimeUnit.SECONDS); wake.drainPermits(); continue }
                    if (!BackupWorker.busy.compareAndSet(false, true)) { wake.tryAcquire(2, TimeUnit.SECONDS); continue }
                    try {
                        wakeLock.acquire(10 * 60 * 1000L)
                        Nasnet.updateInterfaces(BackupStore.interfaces())
                        if (p.optBoolean("remote", true)) Nasnet.start(File(filesDir, "tailnet").path)
                        val shouldScan = scanRequested.get() || System.currentTimeMillis() - lastScan > 60_000
                        val age = System.currentTimeMillis() - openedAt
                        if (ownSession.isEmpty() || age > 6 * 60 * 1000 || shouldScan && age > 60_000) {
                            closeLink(); publish("Đang kết nối NAS")
                            val id = Nasnet.backupStart(p.getString("host"), p.getString("user"), p.getString("password"), p.getString("share"), p.optBoolean("remote", true))
                            synchronized(this) {
                                if (stopped.get()) Nasnet.backupStop(id)
                                else { ownSession = id; openedAt = System.currentTimeMillis() }
                            }
                            if (stopped.get()) break
                        }
                        Nasnet.backupPing(ownSession)
                        connected = true
                        BackupWorker.sessionID = ownSession
                        if (shouldScan) {
                            scanRequested.set(false)
                            publish("Đang kiểm tra ảnh và video")
                            val count = BackupSweep.run(this, p, { ownSession }, System.currentTimeMillis() + 7 * 60 * 1000, restart = { scanRequested.get() }) { stopped.get() || ownSession.isEmpty() }
                            lastScan = System.currentTimeMillis()
                            publish("Đã kết nối • chờ ảnh mới", count)
                        }
                        failures = 0
                    } finally {
                        BackupWorker.busy.set(false)
                        if (wakeLock.isHeld) wakeLock.release()
                    }
                    wake.tryAcquire(30, TimeUnit.SECONDS); wake.drainPermits()
                } catch (_: BackupSweepBudgetExceeded) {
                    closeLink(); scanRequested.set(true)
                    publish("Đang tiếp tục ảnh chưa gửi")
                    wake.tryAcquire(1, TimeUnit.SECONDS)
                } catch (_: SecurityException) {
                    closeLink(); publish("Mất quyền đọc • mở Sao lưu để cấp lại quyền"); break
                } catch (_: InterruptedException) { break }
                catch (_: Exception) {
                    closeLink(); publish("Chưa nối được NAS • sẽ tự thử lại")
                    failures++
                    wake.tryAcquire(BackupLoopPolicy.retrySeconds(failures), TimeUnit.SECONDS); wake.drainPermits()
                }
            }
        } finally { closeLink(); stopSelf() }
    }

    @Synchronized private fun closeLink() {
        val id = ownSession
        ownSession = ""
        connected = false
        if (BackupWorker.sessionID == id) BackupWorker.sessionID = ""
        if (id.isNotEmpty()) Nasnet.backupStop(id)
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        BackupStore.status(this, "Android đã tạm dừng kết nối liên tục • ảnh mới vẫn được xếp hàng. Mở app để nối lại.", "", 0)
        stopped.set(true); closeLink(); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf()
    }
    override fun onBind(intent: Intent?): IBinder? = null
    override fun onDestroy() {
        stopped.set(true); closeLink(); wake.release()
        handler.removeCallbacks(scanSoon)
        observers.forEach { contentResolver.unregisterContentObserver(it) }; observers.clear()
        networkCallback?.let { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(it) }
        if (wakeLock.isHeld) wakeLock.release()
        worker.shutdownNow()
        if (instance === this) instance = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }
}
