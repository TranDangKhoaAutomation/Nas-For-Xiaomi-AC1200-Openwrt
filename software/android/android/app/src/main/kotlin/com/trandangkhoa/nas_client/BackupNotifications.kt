package com.trandangkhoa.nas_client

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.work.ForegroundInfo
import androidx.work.WorkManager
import java.util.UUID

/** Created only when the sweep finds a source version that needs transfer/checking. */
internal class BackupNotifications(private val context: Context, worker: UUID) {
    companion object { private const val CHANNEL = "nas-upload-progress-v2" }
    private val id = 0x4d000000 or (worker.hashCode() and 0x00ffffff)
    private val cancel = WorkManager.getInstance(context).createCancelPendingIntent(worker)
    private val manager = context.getSystemService(NotificationManager::class.java)
    private val lifetime = BackupNoticeLifetime()
    @Volatile var name: String = ""
    init { manager.createNotificationChannel(NotificationChannel(CHANNEL, "Tiến trình sao lưu ảnh và video", NotificationManager.IMPORTANCE_LOW).apply { setSound(null, null); enableVibration(false) }) }
    private fun notification(percent: Int? = null): Notification {
        val open = PendingIntent.getActivity(context, 4202, Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return Notification.Builder(context, CHANNEL).setSmallIcon(android.R.drawable.stat_sys_upload)
            .setContentTitle("My Nas • Đang sao lưu ảnh và video").setContentText(name)
            .setContentIntent(open).setOnlyAlertOnce(true).setOngoing(true).setVisibility(Notification.VISIBILITY_PRIVATE)
            .setProgress(100, percent ?: 0, percent == null)
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, "Dừng lượt này", cancel).build()).build()
    }
    fun foreground(): ForegroundInfo = if (Build.VERSION.SDK_INT >= 29) ForegroundInfo(id, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else ForegroundInfo(id, notification())
    fun update(percent: Int?) = lifetime.update { manager.notify(id, notification(percent)) }
    fun clear() = lifetime.close { manager.cancel(id) }
}
