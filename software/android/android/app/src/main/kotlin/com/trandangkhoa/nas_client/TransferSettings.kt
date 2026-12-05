package com.trandangkhoa.nas_client

import android.content.Context
import com.trandangkhoa.bridge.nasnet.Nasnet

internal object TransferSettings {
    fun get(c: Context) = c.getSharedPreferences("transfers", Context.MODE_PRIVATE).getInt("parallel", 2).coerceIn(1, 4)
    @Synchronized fun apply(c: Context) { Nasnet.setTransferParallelism(get(c).toLong()) }
    @Synchronized fun set(c: Context, count: Int) {
        require(count in 1..4) { "Chọn từ 1 đến 4 luồng truyền dữ liệu" }
        check(c.getSharedPreferences("transfers", Context.MODE_PRIVATE).edit().putInt("parallel", count).commit())
        apply(c)
    }
}
