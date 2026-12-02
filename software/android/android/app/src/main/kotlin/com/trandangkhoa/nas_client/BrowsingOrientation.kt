package com.trandangkhoa.nas_client

import android.app.Activity
import android.content.pm.ActivityInfo
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings

/** Return to the browsing layout without writing the user's rotation settings. */
class BrowsingOrientation(private val activity: Activity) {
    private val handler = Handler(Looper.getMainLooper())
    private var observer: ContentObserver? = null
    private var savedPortrait: Boolean? = null
    private val watchUserChanges = Runnable {
        val watcher = object : ContentObserver(handler) {
            override fun onChange(selfChange: Boolean, uri: Uri?) {
                clear()
                savedPortrait = null
                activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
            }
        }
        observer = watcher
        activity.contentResolver.registerContentObserver(
            Settings.System.getUriFor(Settings.System.ACCELEROMETER_ROTATION), false, watcher)
        activity.contentResolver.registerContentObserver(
            Settings.System.getUriFor(Settings.System.USER_ROTATION), false, watcher)
    }

    fun restore(portrait: Boolean) {
        clear()
        savedPortrait = portrait
        val automatic = Settings.System.getInt(
            activity.contentResolver, Settings.System.ACCELEROMETER_ROTATION, 1) != 0
        activity.requestedOrientation = when {
            automatic -> ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
            portrait -> ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
            else -> ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        }
        // Some Samsung builds update USER_ROTATION during forced video rotation.
        // Keep the saved browsing layout when rotation is locked, and release the
        // override on the user's next rotation-setting change. Wait until the
        // Activity's own orientation transition has settled before observing it.
        if (!automatic) handler.postDelayed(watchUserChanges, 750)
    }

    fun resume() {
        savedPortrait?.let { restore(it) }
    }

    fun clear() {
        handler.removeCallbacks(watchUserChanges)
        observer?.let { activity.contentResolver.unregisterContentObserver(it) }
        observer = null
    }
}
