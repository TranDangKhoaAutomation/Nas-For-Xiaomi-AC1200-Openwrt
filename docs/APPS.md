# Ứng dụng My Nas

Release 2026.12.11.2:  **Windows 1.6.10 · Android 2.4.32+41**. [SHA và ghi chú](../distribution/RELEASE-NOTES.md) · [Cài đặt](INSTALL.md).

**2.4.29:** chia một tệp thành các đoạn truyền song song, dùng chung giới hạn 1–4 luồng cho sao lưu, tải lên và tải xuống. [Cách dùng và kiểm thử](../reports/2026-12-05-single-file-ranges/README.md).

**2.4.26:** trạng thái sao lưu trên từng ảnh điện thoại, tự nhận ảnh mới và giữ chỉ mục chống gửi lại. [Cách dùng và kiểm thử](../reports/2026-12-05-backup-badges/README.md).

## Android hiện hành

**Giao diện ảnh từ 2.4.25:** Ảnh · Bộ sưu tập · Tạo. Chạm ảnh đại diện để mở Kết nối, Sao lưu và Ổ đĩa. [Hướng dẫn có ảnh](../reports/2026-12-04-google-photos-design/README.md).

[Tải APK mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas-Android.apk) · [Hướng dẫn](../software/android/README.md) · [Sao lưu ảnh/video](ANDROID-BACKUP.md).

My Nas **2.4.32** tích hợp Tailscale trong app, không cần cài Tailscale riêng cho kết nối của app. Chọn nhiều nguồn NAS cho thư viện và sao lưu; tải ảnh giữ basename, nội dung gốc và EXIF/GPS. Nội dung khác trùng tên được giữ riêng dưới thư mục phiên bản và vẫn mang basename gốc. Flutter 148/148, Kotlin 37/37, phân tích Flutter sạch; APK ARM64 sạch cuối đã cài và smoke-test trên Samsung. Android SAF provider có thể đặt mtime tải xuống theo lúc lưu.

Sao lưu tự quét toàn bộ thư viện ảnh/video được Android cấp quyền hoặc thư mục tự chọn. Chọn Liên tục để theo dõi tệp mới, tự nối lại và gửi tiếp; một công tắc bật/tắt sau khi thiết lập NAS. Android vẫn điều phối và giới hạn chạy nền như mô tả trong hướng dẫn.

Mã nguồn: [`software/android`](../software/android). APK arm64 dành cho Samsung và đa số điện thoại; APK x86_64 dùng cho LDPlayer. Bộ cài và checksum được khai báo tại [`distribution/release.json`](../distribution/release.json).

## Windows hiện hành

[Tải MyNas.exe](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas.exe) · [Hướng dẫn Qt 6](../software/windows-open-nas/README.md).

My Nas Windows **1.6.10** gộp duyệt tệp, xem trước, sao lưu, đồng bộ, ổ mạng và VPN trong một ứng dụng Qt 6. Thành phần mạng đi kèm tạo route cho File Explorer; không cần cài Tailscale riêng. Có tùy chọn khởi động cùng Windows. Đồng bộ có tiến độ theo giai đoạn/tệp/byte và hủy hợp tác; cache metadata giúp lần quét định kỳ bỏ qua đọc nội dung tệp không đổi. 165 kiểm thử và 22 kiểm tra gói đạt; bản đã cài báo kết nối/mount và giữ nguyên cấu hình người dùng. [Manifest kiểm chứng](../releases/windows-open-nas/1.6.10/verification-1.6.10.json).

## Bản lịch sử

`apps/android`, `apps/windows` và APK/EXE v1 giữ để tham khảo. Với cài mới hoặc cập nhật, dùng liên kết bản hiện hành ở trên. Các hướng dẫn v1 yêu cầu Tailscale riêng trên Android không áp dụng cho app hiện hành.
