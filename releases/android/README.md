# My Nas 2.4.33 — Android

## Bản hiện tại

Release 2026.12.12.2 gồm **My Nas 2.4.33+42**: thumbnail EXIF khi có sẵn, cache 2.048 mục/64 MiB, hai lượt đọc thumbnail có giới hạn và ưu tiên tải tệp lên. Ảnh gốc, tên và metadata được giữ nguyên. **157/157 Flutter**, **50/50 Kotlin/JVM**, `flutter analyze lib test` sạch; sáu kiểm thử migration chỉ mục đạt. AAR/engine Tailscale và các thư viện native trong APK giữ nguyên.

APK ARM64 đã cài đè lên Samsung SM-A155F Android 16, hash bản cài khớp, chữ ký nâng cấp khớp 2.4.32, thời điểm cài gốc được giữ và lệnh khởi chạy thành công. Chưa đo tốc độ Album trên Samsung vì một tác vụ điều khiển khác đang sử dụng điện thoại; APK x86_64 chưa thử trên thiết bị x86_64.

| APK | Version code | Bytes | SHA-256 |
|---|---:|---:|---|
| [MyNas-v2.4.33-arm64-v8a.apk](MyNas-v2.4.33-arm64-v8a.apk) | 2042 | 44,876,137 | `1828f1945336cded928839be7155a5051b3a9bcff72717442eebe921ac4ce342` |
| [MyNas-v2.4.33-x86_64.apk](MyNas-v2.4.33-x86_64.apk) | 4042 | 48,087,517 | `f4c4ad5ae696ffcf5912c2a6099cdb4a0b9dcbb86af2b7357f56eed784801046` |

[Ghi chú release](../../distribution/RELEASE-NOTES.md) · [Báo cáo Album và phạm vi số đo](../../reports/2026-12-12-android-albums/README.md) · [Manifest kiểm chứng](verification-2.4.33.json).

### Bản trước 2.4.32+41

Giữ tải ảnh từ nhiều nguồn NAS qua DocumentsUI/SAF với basename, bytes và EXIF/GPS gốc; va chạm nội dung khác trùng tên lưu phiên bản riêng. [QA trước](../../reports/2026-12-11-samsung-metadata/README.md) · [Manifest trước](verification-2.4.32.json).

## Lịch sử phiên bản Android

### 2.4.29

**2.4.29:** chia một tệp thành các đoạn truyền song song, dùng chung giới hạn 1–4 luồng cho sao lưu, tải lên và tải xuống. [Cách dùng và kiểm thử](../../reports/2026-12-05-single-file-ranges/README.md).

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
| [KhoaNAS-v2.4.29-arm64-v8a.apk](KhoaNAS-v2.4.29-arm64-v8a.apk) | 44659561 | `99bb46074a10ac3a6723b0be1db43c96b17d97789c4cdcf217ab8fddaa95451f` |
| [KhoaNAS-v2.4.29-x86_64.apk](KhoaNAS-v2.4.29-x86_64.apk) | 47864189 | `a5ffe4b5d3b2d513ff556d243c25cbba5a9163dcfe686ce0dba12b51fe25f4a9` |
