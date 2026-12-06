# Ứng dụng My Nas

**2.4.29:** chia một tệp thành các đoạn truyền song song, dùng chung giới hạn 1–4 luồng cho sao lưu, tải lên và tải xuống. [Cách dùng và kiểm thử](../reports/2026-12-05-single-file-ranges/README.md).

**2.4.26:** trạng thái sao lưu trên từng ảnh điện thoại, tự nhận ảnh mới và giữ chỉ mục chống gửi lại. [Cách dùng và kiểm thử](../reports/2026-12-05-backup-badges/README.md).

## Android hiện hành

**2.4.25:** giao diện Ảnh · Bộ sưu tập · Tạo. Chạm ảnh đại diện để mở Kết nối, Sao lưu và Ổ đĩa. [Hướng dẫn có ảnh](../reports/2026-12-04-google-photos-design/README.md).

[Tải APK mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) · [Hướng dẫn](../software/android/README.md) · [Sao lưu ảnh/video](ANDROID-BACKUP.md).

My Nas **2.4.29** tích hợp Tailscale trong app, không cần cài Tailscale riêng cho kết nối của app. Đăng nhập Tailscale và SMB một lần, chọn NAS rồi duyệt tệp, xem trước nội dung và quản lý ổ đĩa. Giao diện Material 3 có sáng/tối theo hệ thống. Nút Quay lại lùi thư mục trước khi thoát.

Sao lưu tự quét toàn bộ thư viện ảnh/video được Android cấp quyền hoặc thư mục tự chọn. Chọn Liên tục để theo dõi tệp mới, tự nối lại và gửi tiếp; một công tắc bật/tắt sau khi thiết lập NAS. Android vẫn điều phối và giới hạn chạy nền như mô tả trong hướng dẫn.

Mã nguồn: [`software/android`](../software/android). APK arm64 dành cho Samsung và đa số điện thoại; APK x86_64 dùng cho LDPlayer. Bộ cài và checksum được khai báo tại [`distribution/release.json`](../distribution/release.json).

## Windows hiện hành

[Tải KhoaNAS-Open.exe](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Open.exe) · [Hướng dẫn Qt 6](../software/windows-open-nas/README.md).

Tiện ích Windows **1.2.0** mở thư mục NAS bằng File Explorer từ nút trên router. Có một bản cài cố định, giao diện Qt chuẩn Windows và tùy chọn Khởi động cùng Windows. [Ảnh và kiểm thử](../reports/2026-12-06-windows-native/README.md). Windows dùng phiên SMB và Tailscale của máy tính khi truy cập từ xa.

## Bản lịch sử

`apps/android`, `apps/windows` và APK/EXE v1 giữ để tham khảo. Với cài mới hoặc cập nhật, dùng liên kết bản hiện hành ở trên. Các hướng dẫn v1 yêu cầu Tailscale riêng trên Android không áp dụng cho app hiện hành.
