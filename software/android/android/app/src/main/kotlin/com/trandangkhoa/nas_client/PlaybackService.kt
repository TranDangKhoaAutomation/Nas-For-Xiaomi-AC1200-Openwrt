package com.trandangkhoa.nas_client

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.MediaMetadata
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager

/** Keeps the current Flutter player alive while its viewer is in the background.
 * Closing the viewer/task stops playback; no unattended restart or boot receiver. */
class PlaybackService : Service() {
    companion object {
        private const val CHANNEL = "nas-media"
        private const val NOTIFICATION = 4201
        var command: ((String) -> Unit)? = null
        var instance: PlaybackService? = null
            private set
    }
    private lateinit var session: MediaSession
    private lateinit var wakeLock: PowerManager.WakeLock
    private val handler = Handler(Looper.getMainLooper())
    private var name = "Khoa NAS"
    private var playing = false
    private var buffering = false
    private var position = 0L
    private var duration = 0L
    private var speed = 1f
    private val renewWakeLock = object : Runnable {
        override fun run() {
            if (playing) {
                if (wakeLock.isHeld) wakeLock.release()
                wakeLock.acquire(60 * 60 * 1000L)
                handler.postDelayed(this, 30 * 60 * 1000L)
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        instance = this
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(
            CHANNEL, "Phát nội dung NAS", NotificationManager.IMPORTANCE_LOW,
        ))
        wakeLock = (getSystemService(POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "KhoaNAS:Playback")
        session = MediaSession(this, "KhoaNAS").apply {
            setCallback(object : MediaSession.Callback() {
                override fun onPlay() { command?.invoke("play") }
                override fun onPause() { command?.invoke("pause") }
                override fun onStop() { stopPlayback() }
            }, handler)
            isActive = true
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            "play", "pause" -> command?.invoke(intent.action!!)
            "stop" -> { stopPlayback(); return START_NOT_STICKY }
            else -> {
                name = intent?.getStringExtra("name")?.take(240) ?: "Khoa NAS"
                playing = intent?.getBooleanExtra("playing", false) ?: false
                buffering = intent?.getBooleanExtra("buffering", false) ?: false
                position = intent?.getLongExtra("position", 0) ?: 0
                duration = intent?.getLongExtra("duration", 0) ?: 0
                speed = intent?.getFloatExtra("speed", 1f) ?: 1f
            }
        }
        publish(true)
        return START_NOT_STICKY
    }

    fun update(values: Map<*, *>) {
        name = (values["name"] as? String)?.take(240) ?: name
        playing = values["playing"] as? Boolean ?: false
        buffering = values["buffering"] as? Boolean ?: false
        position = (values["position"] as? Number)?.toLong() ?: 0
        duration = (values["duration"] as? Number)?.toLong() ?: 0
        speed = (values["speed"] as? Number)?.toFloat() ?: 1f
        publish(false)
    }

    private fun publish(start: Boolean) {
        session.setMetadata(MediaMetadata.Builder()
            .putString(MediaMetadata.METADATA_KEY_TITLE, name)
            .putString(MediaMetadata.METADATA_KEY_ARTIST, "Khoa NAS")
            .putLong(MediaMetadata.METADATA_KEY_DURATION, duration).build())
        session.setPlaybackState(PlaybackState.Builder()
            .setActions(PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or
                PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_STOP)
            .setState(if (!playing) PlaybackState.STATE_PAUSED else if (buffering)
                PlaybackState.STATE_BUFFERING else PlaybackState.STATE_PLAYING,
                position, if (playing) speed else 0f).build())
        if (playing && !wakeLock.isHeld) renewWakeLock.run()
        if (!playing) {
            handler.removeCallbacks(renewWakeLock)
            if (wakeLock.isHeld) wakeLock.release()
        }
        fun action(value: String) = PendingIntent.getService(this, value.hashCode(),
            Intent(this, PlaybackService::class.java).setAction(value),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val open = PendingIntent.getActivity(this, 0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val notification = Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle(name).setContentText(if (playing) "Đang phát · Khoa NAS" else "Đã tạm dừng · Khoa NAS")
            .setContentIntent(open).setOnlyAlertOnce(true).setOngoing(playing)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .addAction(Notification.Action.Builder(
                if (playing) android.R.drawable.ic_media_pause else android.R.drawable.ic_media_play,
                if (playing) "Tạm dừng" else "Phát", action(if (playing) "pause" else "play")).build())
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,
                "Dừng", action("stop")).build())
            .setStyle(Notification.MediaStyle().setMediaSession(session.sessionToken)
                .setShowActionsInCompactView(0, 1)).build()
        if (start) {
            if (Build.VERSION.SDK_INT >= 29) startForeground(NOTIFICATION, notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
            else startForeground(NOTIFICATION, notification)
        } else getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification)
    }

    private fun stopPlayback() {
        command?.invoke("stop")
        stopSelf()
    }
    override fun onTaskRemoved(rootIntent: Intent?) { stopPlayback() }
    override fun onBind(intent: Intent?): IBinder? = null
    override fun onDestroy() {
        instance = null
        handler.removeCallbacks(renewWakeLock)
        if (wakeLock.isHeld) wakeLock.release()
        session.release()
        stopForeground(STOP_FOREGROUND_REMOVE)
        command?.invoke("serviceStopped")
        super.onDestroy()
    }
}
