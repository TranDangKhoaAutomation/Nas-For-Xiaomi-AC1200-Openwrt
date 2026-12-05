package com.trandangkhoa.nas_client

import java.text.Normalizer
import java.util.Locale

internal object BackupSearch {
    fun fold(text: String): String = Normalizer.normalize(text, Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "").replace('đ', 'd').replace('Đ', 'D').lowercase(Locale.ROOT)
    fun pattern(text: String): String = "%" + fold(text.trim().take(200))
        .replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
}
