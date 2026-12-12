# Cài đặt và cập nhật

Hướng dẫn cập nhật **12/12/2026**. Các gói router, Windows và Android được phát hành riêng; không giải nén hoặc chạy một bộ cài cho sản phẩm khác.

Release **2026.12.12.1** gồm Windows 1.6.11 và Android 2.4.32+41. Các tệp cài và tên tải tương thích đã được đối chiếu SHA-256; gói Ready chỉ chứa một EXE và APK ARM64.

## My Nas cho Windows

My Nas **1.6.11** đã được cài và kiểm tra qua release 2026.12.12.1. EXE có SHA-256:

```text
e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f
```

Build đạt 216/216 kiểm thử Windows, 27 kiểm tra runtime trong gói và đối chiếu hash native engine. Đồng bộ lấy metadata theo lô khi kiểm chứng được, giảm đọc nguồn lặp; ảnh/video có cache RAM và đọc trước giới hạn. Đã sửa timeout phản hồi video dài và cảnh báo NoError bị hiện nhầm. [Báo cáo đo/QA](../reports/2026-12-11-windows-sync-cache/README.md) · [Manifest](../releases/windows-open-nas/1.6.11/verification-1.6.11.json).

Cập nhật giữ tài khoản, hồ sơ và tác vụ. Chờ tác vụ xong hoặc dùng Dừng đồng bộ trước khi thoát để cập nhật; không cắt tiến trình đang ghi tệp. VPN MyNas dùng engine Tailscale; không cần đổi sang Cloudflare. Khi Tailscale ngoài cùng chạy sau khởi động Windows, MyNas yêu cầu chuyển VPN và xác nhận UAC; không tự chạy hai VPN đồng thời.

1. Tải gói `MyNas-Ready.zip` từ bản phát hành đã công bố rồi giải nén. Gói chứa một `MyNas.exe`, APK ARM64 `MyNas-Android.apk` và tệp cài router. APK x86_64 được tải riêng ở trang phát hành. Tên `KhoaNAS-Open.exe` cũ là tệp tải tương thích có cùng nội dung với `MyNas.exe`.
2. Nếu My Nas đang mở, lưu biểu mẫu rồi thoát ứng dụng hoàn toàn, kể cả biểu tượng khay hệ thống.
3. Chạy `MyNas.exe`. Ở lần cài đầu, Windows có thể hiện hộp thoại UAC để bạn tự chấp thuận cài thành phần mạng Windows đi kèm; không cần cài ứng dụng Tailscale riêng. Nếu ứng dụng cũ đang giữ tệp, trình cập nhật có thể không thay được bản cài cho tới khi thoát hẳn.
4. Mở My Nas từ Start Menu. Kết nối đã lưu có thể tự kết nối lại; lần đầu dùng kết nối Tailscale tích hợp trong My Nas sẽ yêu cầu đăng nhập qua trình duyệt.
5. Trong **Kết nối**, chọn **Từ xa · VPN MyNas** (khuyên dùng) hoặc LAN, rồi kết nối NAS. Trong **Sao lưu**, chọn thư mục nguồn, thư mục đích trong share đang mở, số luồng và lịch nếu cần.

Thành phần mạng Windows mà My Nas tự cài cung cấp route hệ điều hành cho Explorer; không cần cài Tailscale Windows riêng. Mở `\\mynas\DANGKHOA` hoặc `\\mynas\BITLOCKER`. Engine riêng nhúng trong My Nas chỉ là fallback cho kết nối của app; engine này tự nó không cung cấp route Explorer. Bản nâng cấp được kiểm tra giữ nguyên tiến trình MyNasNetwork hiện có và payload của nó.

Không đưa mật khẩu SMB, khóa BitLocker hay thông tin đăng nhập Tailscale vào lệnh, tài liệu hoặc hồ sơ công khai. Dùng thông tin đã được cấp cho thiết bị của bạn.

## Android

Android **2.4.32+41**: Flutter 148/148, Kotlin 37/37, `flutter analyze lib test` sạch; chữ ký nâng cấp giữ nguyên. ARM64 `MyNas-v2.4.32-arm64-v8a.apk`, 44.876.137 byte, SHA-256 `e002867df00115001065ddf2176ee7aa1b720b42db09d6c31c9535daeff50ab7`. x86_64 `MyNas-v2.4.32-x86_64.apk`, 48.087.517 byte, SHA-256 `5e6b5920b6a802444f3485a637068d71b5813a37a33b29aa7b147babe9fb7bd3`. APK ARM64 sạch đã cài và smoke-test trên Samsung. [Báo cáo QA](../reports/2026-12-11-samsung-metadata/README.md) · [release manifest](../distribution/release.json).

## Router

Bộ cài router là gói riêng. Dùng hướng dẫn trong gói phát hành router tương ứng với model/firmware của bạn; không dùng hướng dẫn Windows/Android thay cho cài router. Bản nâng cấp NAS đang chạy giữ nguyên hồ sơ Samba hiện có. Chính sách cài mới đã được triển khai: chỉ thiết bị pristine (không có cấu hình NAS, SMB users/shares hoặc SMB listener khác) mới chọn Samba 4, `AES phần mềm` và `mynas_data` (khóa đăng nhập); backend legacy chưa đặt trên cấu hình cũ không kích hoạt tự migrate. Nếu KSMBD/EIP93 hoạt động, giai đoạn đầu chuẩn bị autoload/blacklist, gỡ các liên kết khởi động KSMBD đã xác minh rồi thoát mã 3; cần reboot sạch và chạy lại trước khi cài package/plugin/account. Cài mới giữ SMB ở `setup_pending` cho đến khi người dùng tạo share riêng và SMB account. Guard mới ngăn mở BitLocker mới khi EIP93 còn hoạt động. Kiểm thử helper phân loại, crypto và guard đạt; bảy fixture toàn luồng đạt, chưa xác minh trên router cài mới thật. Trạng thái hiện đã kiểm chứng trên NAS đang vận hành được ghi trong [báo cáo QA cuối](../reports/2026-12-10-final-qa/README.md) và [hồ sơ Samba](../reports/2026-12-08-userspace-smb/README.md). Không áp dụng tệp firmware hoặc recovery image nếu chưa xác minh model và bố cục phân vùng.
