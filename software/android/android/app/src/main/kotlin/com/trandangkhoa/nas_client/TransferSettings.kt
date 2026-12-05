package com.trandangkhoa.nas_client

import android.content.Context

internal object TransferSettings {
    fun get(c: Context) = c.getSharedPreferences("transfers", Context.MODE_PRIVATE).getInt("parallel", 2).coerceIn(1, 4)
    fun set(c: Context, count: Int) {
        require(count in 1..4) { "Chọn từ 1 đến 4 tệp truyền cùng lúc" }
        check(c.getSharedPreferences("transfers", Context.MODE_PRIVATE).edit().putInt("parallel", count).commit())
    }
}
