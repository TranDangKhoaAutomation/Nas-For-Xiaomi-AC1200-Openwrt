package com.trandangkhoa.nas_client
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.IBinder
/** Compatibility entry point: idle observation is now scheduled by Android. */
class BackupContinuousService : Service() {
    companion object {
        fun start(c: Context) { BackupStore.resumeAutomatic(c, scanNow = true) }
        fun resumeIfEnabled(c: Context) {
            try { BackupStore.resumeAutomatic(c, scanNow = true) }
            catch (error: Exception) { BackupStore.status(c, UserErrors.backup(error), "", 0) }
        }
    }
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == "stop") BackupStore.stop(this) else BackupStore.resumeAutomatic(this, scanNow = true)
        getSystemService(NotificationManager::class.java).cancel(4202)
        stopSelf()
        return START_NOT_STICKY
    }
    override fun onBind(intent: Intent?): IBinder? = null
}
