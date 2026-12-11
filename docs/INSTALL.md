# Cài đặt và cập nhật

Hướng dẫn cập nhật **11/12/2026**. Các gói router, Windows và Android được phát hành riêng; không giải nén hoặc chạy một bộ cài cho sản phẩm khác.

Release **2026.12.11.2** gồm Windows 1.6.10 và Android 2.4.32+41. Các tệp cài và tên tải tương thích đã được đối chiếu SHA-256; gói Ready chỉ chứa một EXE và APK ARM64.

## My Nas cho Windows

My Nas **1.6.10** đã được cài và kiểm tra qua release 2026.12.11.2. EXE có SHA-256:

```text
ccb35fb47c14f411d02b44e1864b5219a73fc1110f289a9b58f91c2e0d351cd2
```

Build đạt 165/165 kiểm thử Windows, kiểm tra gói 22/22 đạt; sau cài đặt API ứng dụng báo đã kết nối và mount. Auto-sync vẫn bật và các hồ sơ người dùng giữ nguyên SHA-256. Tác vụ đang chạy có thể bị gián đoạn khi cập nhật; hãy chờ tác vụ xong trước khi đóng My Nas. Bản EXE 1.6.10 đã kiểm chứng riêng ([manifest](../releases/windows-open-nas/1.6.10/verification-1.6.10.json)); hai APK Android 2.4.32+41 cũng đã dựng, ký và kiểm thử. Bản GitHub công khai 2026.12.11.1 vẫn cung cấp `MyNas-Ready.zip`, `MyNas.exe` và APK Android 2.4.30 cho tới khi gói .2 được xuất bản.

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
