package com.trandangkhoa.nas_client

import java.util.Locale

/** Background notifications have no Flutter boundary. Never return raw errors. */
internal object UserErrors {
    private fun text(error: Throwable): String = generateSequence(error) { it.cause }
        .take(8).joinToString(" ") {
            val lower = it.message.orEmpty().lowercase(Locale.ROOT)
            lower.substringAfterLast("response error:", lower)
        }

    fun backup(error: Throwable): String {
        val text = text(error)
        fun has(vararg values: String) = values.any { text.contains(it) }
        val reason = when {
            has("thư mục sao lưu đang được đổi tên hoặc xóa") ->
                "Thư mục đích đang được đổi tên hoặc xóa. Sao lưu sẽ thử lại sau khi thao tác hoàn tất."
            error is SecurityException || has("mất quyền đọc", "cấp quyền ảnh", "cấp quyền video") ->
                "Chưa có quyền đọc ảnh/video. Mở Sao lưu để cấp lại quyền."
            has("logon_failure", "logon failure", "không đăng nhập được smb", "authentication failed", "attempted logon is invalid") ->
                "Chưa đăng nhập được NAS. Kiểm tra tài khoản và mật khẩu SMB trong Sao lưu."
            has("share access flags", "sharing violation", "sharing_violation", "resource busy") ->
                "Tệp đang được sử dụng. Đóng ứng dụng đang mở tệp và thử lại."
            has("read-only", "read only", "write protected", "write-protected", "media_write_protected") ->
                "Ổ NAS đang chỉ đọc. Mở Ổ đĩa để kiểm tra trước khi bật ghi."
            has("no space left", "disk full", "disk_full", "disk was full", "quota exceeded", "enospc") ->
                "Nơi sao lưu đã đầy hoặc hết hạn mức. Dọn chỗ trống trên NAS rồi thử lại."
            has("access denied", "access_denied", "permission denied") ->
                "Tài khoản SMB chưa có quyền ghi. Kiểm tra quyền chia sẻ trên router."
            has("đăng nhập tailscale", "tailscale trong ứng dụng chưa") ->
                "Mở Kết nối để đăng nhập Tailscale trong My Nas."
            has("connection", "timeout", "timed out", "deadline", "nas không phản hồi", "mất kết nối", "no route", "unreachable") ->
                "Kết nối NAS bị gián đoạn. Kiểm tra mạng, router và Tailscale."
            has("ảnh nguồn đang được sửa", "ảnh nguồn đã thay đổi") ->
                "Ảnh gốc đang thay đổi. Lưu xong ảnh rồi sao lưu lại."
            has("đã tồn tại với kích thước khác") ->
                "Có tệp trùng tên khác dữ liệu. Giữ tệp cũ; chọn thư mục sao lưu khác."
            has("input/output error", "i/o error") ->
                "Ổ NAS báo lỗi đọc/ghi. Tạm dừng ghi và kiểm tra cáp, nguồn cùng trạng thái ổ."
            has("corrupt disk", "corrupt file") ->
                "Hệ thống tệp trên NAS báo lỗi dữ liệu. Tạm dừng sao lưu và kiểm tra ổ đĩa."
            else -> "Chưa xác định được nguyên nhân. Mở Sao lưu, kiểm tra nguồn và nơi lưu rồi thử lại."
        }
        return "Sao lưu chưa hoàn tất. $reason"
    }

    /** Stable categories retain the known cause without leaking URL tokens. */
    fun preview(error: Throwable): String {
        val text = text(error)
        return when {
            error is java.net.SocketTimeoutException || text.contains("quá thời gian") -> "MYNAS_PREVIEW_TIMEOUT"
            error is java.net.ConnectException || error is java.net.UnknownHostException -> "MYNAS_PREVIEW_UNAVAILABLE"
            text.contains("vượt quá 32 mib") -> "MYNAS_PREVIEW_TOO_LARGE"
            text.contains("quá nhiều trang") || text.contains("mynas_preview_complex") -> "MYNAS_PREVIEW_COMPLEX"
            error is SecurityException -> "MYNAS_PREVIEW_LOCKED"
            text.contains("mynas_preview_unavailable") || text.contains("không đọc được pdf từ nas") -> "MYNAS_PREVIEW_UNAVAILABLE"
            else -> "MYNAS_PREVIEW_FORMAT"
        }
    }
}
