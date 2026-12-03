package com.trandangkhoa.nas_client

class BackupSweepBudgetExceeded : Exception()

object BackupLoopPolicy {
    fun retrySeconds(failures: Int): Long = when {
        failures <= 1 -> 5
        failures == 2 -> 10
        failures == 3 -> 20
        failures == 4 -> 40
        else -> 60
    }
}
