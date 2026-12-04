package com.trandangkhoa.nas_client

import org.junit.Assert.*
import org.junit.Test

class UserErrorsTest {
    @Test fun backgroundErrorsExplainTheCauseWithoutRawPaths() {
        val cases = mapOf(
            "private/photo.jpg: STATUS_LOGON_FAILURE" to "tài khoản và mật khẩu SMB",
            "private/photo.jpg: STATUS_SHARING_VIOLATION" to "Tệp đang được sử dụng",
            "private/photo.jpg: permission denied" to "chưa có quyền ghi",
            "private/photo.jpg: no space left on device" to "đầy hoặc hết hạn mức",
            "private/photo.jpg: read-only file system" to "đang chỉ đọc",
            "private/photo.jpg: connection error: i/o timeout" to "Kết nối NAS bị gián đoạn",
            "private/photo.jpg: input/output error" to "lỗi đọc/ghi",
            "private/photo.jpg: ảnh nguồn đang được sửa" to "Ảnh gốc đang thay đổi",
            "private/photo.jpg: unknown SECRET" to "Chưa xác định được nguyên nhân"
        )
        for ((raw, expected) in cases) {
            val message = UserErrors.backup(Exception(raw))
            assertTrue(message, message.contains(expected))
            assertFalse(message.contains("private/"))
            assertFalse(message.contains("SECRET"))
        }
    }
    @Test fun previewCategoriesDoNotGuessOrLeakUrlCapabilities() {
        assertEquals("MYNAS_PREVIEW_TOO_LARGE", UserErrors.preview(IllegalArgumentException("PDF vượt quá 32 MiB /secret")))
        assertEquals("MYNAS_PREVIEW_TIMEOUT", UserErrors.preview(java.net.SocketTimeoutException("http://token")))
        assertEquals("MYNAS_PREVIEW_LOCKED", UserErrors.preview(SecurityException("secret")))
        assertEquals("MYNAS_PREVIEW_FORMAT", UserErrors.preview(Exception("unknown secret")))
        assertTrue(UserErrors.backup(SecurityException("secret")).contains("quyền đọc ảnh/video"))
    }
}
