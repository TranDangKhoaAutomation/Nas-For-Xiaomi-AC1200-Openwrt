# Cài đặt và cập nhật

Hướng dẫn cập nhật **11/12/2026**. Các gói router, Windows và Android được phát hành riêng; không giải nén hoặc chạy một bộ cài cho sản phẩm khác.

## My Nas cho Windows

My Nas **1.6.9** là bản Windows đã được kiểm tra trong QA 10/12. EXE cài và kiểm tra có SHA-256:

```text
406ed9ce90630e89b41f964b3d9c525033db74c186707dfad8dc0a94a0f79ad1
```

Build đạt 156/156 kiểm thử Windows, kiểm tra gói đạt, trạng thái ứng dụng qua API báo đã kết nối và mount; kiểm thử SMB thật đạt trên `DANGKHOA` và `BITLOCKER`. Xem [báo cáo QA](../reports/2026-12-10-final-qa/README.md). Bộ nguồn tương ứng tag `khoanas-2026.12.11.1`. Gói `MyNas-Ready.zip` dùng `MyNas.exe` và `MyNas-Android.apk`; `MyNas-Android-x86_64.apk` được cung cấp riêng cho thiết bị phù hợp. Các APK 2.4.30 đã dựng và kiểm tra chữ ký.

1. Tải gói `MyNas-Ready.zip` từ bản phát hành đã công bố rồi giải nén. Gói chứa một `MyNas.exe`, APK ARM64 `MyNas-Android.apk` và tệp cài router. APK x86_64 được tải riêng ở trang phát hành. Tên `KhoaNAS-Open.exe` cũ là tệp tải tương thích có cùng nội dung với `MyNas.exe`.
2. Nếu My Nas đang mở, lưu biểu mẫu rồi thoát ứng dụng hoàn toàn, kể cả biểu tượng khay hệ thống.
3. Chạy `MyNas.exe`. Ở lần cài đầu, Windows có thể hiện hộp thoại UAC để bạn tự chấp thuận cài thành phần mạng Windows đi kèm; không cần cài ứng dụng Tailscale riêng. Nếu ứng dụng cũ đang giữ tệp, trình cập nhật có thể không thay được bản cài cho tới khi thoát hẳn.
4. Mở My Nas từ Start Menu. Kết nối đã lưu có thể tự kết nối lại; lần đầu dùng kết nối Tailscale tích hợp trong My Nas sẽ yêu cầu đăng nhập qua trình duyệt.
5. Trong **Kết nối**, chọn **Từ xa · VPN MyNas** (khuyên dùng) hoặc LAN, rồi kết nối NAS. Trong **Sao lưu**, chọn thư mục nguồn, thư mục đích trong share đang mở, số luồng và lịch nếu cần.

Thành phần mạng Windows mà My Nas tự cài cung cấp route hệ điều hành cho Explorer; không cần cài Tailscale Windows riêng. Mở `\\mynas\DANGKHOA` hoặc `\\mynas\BITLOCKER`. Engine riêng nhúng trong My Nas chỉ là fallback cho kết nối của app; engine này tự nó không cung cấp route Explorer. Bản nâng cấp được kiểm tra giữ nguyên tiến trình MyNasNetwork hiện có và payload của nó.

Không đưa mật khẩu SMB, khóa BitLocker hay thông tin đăng nhập Tailscale vào lệnh, tài liệu hoặc hồ sơ công khai. Dùng thông tin đã được cấp cho thiết bị của bạn.

## Android

Android **2.4.30+39** đã build: 133/133 bài Flutter đạt, native AAR build lại và danh tính ký tương thích bản trước. ARM64: `MyNas-v2.4.30-arm64-v8a.apk`, 44.655.685 byte, SHA-256 `b6aa7cae329197f004f3b38255d978ca3fd038cb64ebdf46f85a6e0b97fd361e`. x86_64: `MyNas-v2.4.30-x86_64.apk`, 47.860.249 byte, SHA-256 `cb8542332cf54947a8ff893460060cb4ebb7f382ad970df911452ff65726cc65`. Chưa cài hoặc thử trên Samsung/emulator. Xem [manifest kiểm chứng](../releases/android/verification-2.4.30.json); tag của bộ nguồn là `khoanas-2026.12.11.1`.

## Router

Bộ cài router là gói riêng. Dùng hướng dẫn trong gói phát hành router tương ứng với model/firmware của bạn; không dùng hướng dẫn Windows/Android thay cho cài router. Bản nâng cấp NAS đang chạy giữ nguyên hồ sơ Samba hiện có. Chính sách cài mới đã được triển khai: chỉ thiết bị pristine (không có cấu hình NAS, SMB users/shares hoặc SMB listener khác) mới chọn Samba 4, `AES phần mềm` và `mynas_data` (khóa đăng nhập); backend legacy chưa đặt trên cấu hình cũ không kích hoạt tự migrate. Nếu KSMBD/EIP93 hoạt động, giai đoạn đầu chuẩn bị autoload/blacklist, gỡ các liên kết khởi động KSMBD đã xác minh rồi thoát mã 3; cần reboot sạch và chạy lại trước khi cài package/plugin/account. Cài mới giữ SMB ở `setup_pending` cho đến khi người dùng tạo share riêng và SMB account. Guard mới ngăn mở BitLocker mới khi EIP93 còn hoạt động. Kiểm thử helper phân loại, crypto và guard đạt; bảy fixture toàn luồng đạt, chưa xác minh trên router cài mới thật. Trạng thái hiện đã kiểm chứng trên NAS đang vận hành được ghi trong [báo cáo QA cuối](../reports/2026-12-10-final-qa/README.md) và [hồ sơ Samba](../reports/2026-12-08-userspace-smb/README.md). Không áp dụng tệp firmware hoặc recovery image nếu chưa xác minh model và bố cục phân vùng.
