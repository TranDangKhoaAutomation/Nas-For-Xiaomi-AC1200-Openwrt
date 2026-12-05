# My Nas 2.4.28 — Android

**2.4.28:** tự kết nối NAS đã nhớ; sao lưu lại bản thiếu; thông báo chỉ khi xử lý tệp; chọn 1–4 tệp truyền song song. [Hướng dẫn và kiểm thử](../../reports/2026-12-05-auto-backup-parallel/README.md).

**2.4.26:** trạng thái sao lưu trên từng ảnh điện thoại, tự nhận ảnh mới và giữ chỉ mục chống gửi lại. [Cách dùng và kiểm thử](../../reports/2026-12-05-backup-badges/README.md).

© Trần Đăng Khoa.

**2.4.25:** thiết kế lại sau khi dùng trực tiếp Google Photos trên Samsung: Ảnh · Bộ sưu tập · Tạo, điều hướng nổi, tìm kiếm riêng, chọn nhiều và trình xem ảnh mới. Kết nối/ổ đĩa/sao lưu nằm trong menu tài khoản. [Hướng dẫn và ảnh kiểm thử](../../reports/2026-12-04-google-photos-design/README.md).

**2.4.24:** thêm Thư viện ảnh, yêu thích, vuốt/phóng to ảnh, sắp xếp và tìm ngày trong thư mục; xóa qua Thùng rác có hoàn tác/khôi phục; tìm toàn bộ lịch sử sao lưu. Sửa chọn mục bị ẩn bởi bộ lọc và phục hồi phiên đọc hết hạn. [Hướng dẫn, so sánh và kiểm thử Samsung](../../reports/2026-12-04-photos-exploration/README.md).

**2.4.23:** sửa dọn phiên SMB khi dừng hoặc hết lượt sao lưu: gửi lệnh đóng thư mục chia sẻ và kết thúc phiên trước khi đóng kết nối. Không để phiên hết hạn tích tụ trong bộ nhớ. [Nguyên nhân, kiểm thử và ảnh Samsung](../../reports/2026-12-04-smb-session-cleanup/README.md).

**2.4.22:** thông báo nổi Material gọn hai dòng, tự ẩn, có **Chi tiết** để đọc đầy đủ. Xóa/đổi tên giải phóng yêu cầu xem trước của đúng mục được chọn; sửa đóng tệp SMB khi yêu cầu đọc bị hủy. Mục đang nhận sao lưu được bảo vệ để tránh xóa dở dữ liệu đang gửi. [Ảnh và kiểm thử](../../reports/2026-12-04-floating-notices-delete/README.md).

Tìm theo tên trong thư mục hiện tại (không phân biệt dấu/chữ hoa), lọc loại tệp, chọn nhiều để tải về một thư mục Android hoặc xóa có xác nhận. Thư mục có dữ liệu có thể xóa sau khi xác nhận cả nội dung. Kết nối SMB tự thử lại một lần khi lỗi mạng tạm thời; thông báo lỗi bằng tiếng Việt.

**Thông báo lỗi 2.4.21:** nói rõ thao tác chưa xong, nguyên nhân đã biết và cách xử lý. Lỗi chưa xác định dùng thông báo an toàn; không hiện nguyên văn lỗi hệ thống. Xóa/tải dở báo số mục đã hoàn tất. [Ví dụ và kiểm thử](../../reports/2026-12-04-friendly-errors/README.md).

[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) · [Hướng dẫn](../../software/android/README.md) · [Ảnh và kiểm thử Samsung](../../reports/2026-12-04-file-tools/README.md).

Android tối thiểu 8.0/API 26. Samsung dùng **arm64-v8a**. Cài đè cùng chữ ký giữ dữ liệu và thiết lập. Tên tệp phát hành cũ được giữ để các liên kết cập nhật hoạt động.

| APK | Bytes | SHA-256 |
|---|---:|---|
| [KhoaNAS-v2.4.28-arm64-v8a.apk](KhoaNAS-v2.4.28-arm64-v8a.apk) | 44607145 | `20b63414300a0f38b0e4cb552f38828f3b6510c59f4ec5692ef81f64c0a97aef` |
| [KhoaNAS-v2.4.28-x86_64.apk](KhoaNAS-v2.4.28-x86_64.apk) | 47808061 | `75aa79de593be2c2ad468663cca9147d9bdb9dbe2a26e9ea6ada94ecedc0d96b` |
