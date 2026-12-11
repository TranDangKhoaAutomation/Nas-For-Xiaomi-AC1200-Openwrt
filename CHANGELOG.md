# Changelog

## 2026.12.11.2

- Windows MyNas 1.6.10 đã dựng, kiểm tra 165 bài/22 kiểm tra gói và cài xác minh. Đồng bộ tự động có tiến độ, hủy hợp tác và cache metadata; thử QTimer/SMB xác nhận tệp mới được gửi mà không bấm thủ công, lần quét không đổi không đọc byte nội dung. Cấu hình người dùng và MyNasNetwork được giữ qua cập nhật.
- Android 2.4.32+41: Flutter 148/148, Kotlin 37/37, `flutter analyze lib test` sạch. ARM64 và x86_64 đã build, versionCode/chữ ký xác minh; APK ARM64 sạch cuối đã cài và smoke-test Samsung. Ảnh tải qua SAF giữ basename, bytes gốc, EXIF/GPS; bản nội dung khác lưu trong thư mục phiên bản có basename gốc. SAF provider không đảm bảo giữ mtime nguồn.
- Bộ cài 2026.12.11.2 gồm hai APK và Windows 1.6.10; checksum và các tên tải tương thích được đối chiếu với đúng artifact cuối.

## 2026-12-11

- Windows MyNas 1.6.9 tích hợp VPN Windows, ổ mạng, tệp, đồng bộ và sao lưu trong một EXE; giữ kết nối và thiết lập khi cập nhật. Cửa sổ tự vừa vùng hiển thị và cuộn nội dung dài.
- Cách ly hồ sơ của bộ kiểm thử sao lưu; nhận diện đúng thư mục dữ liệu cũ không còn chương trình để không chặn cập nhật.
- Android 2.4.30+39 sửa bộ sưu tập ở cỡ chữ lớn, dựng lại native AAR và hai APK có chữ ký nâng cấp khớp bản trước.
- Bộ cài chỉ chọn Samba/AES phần mềm cho thiết bị chưa có cấu hình SMB. Chuẩn bị boot và yêu cầu reboot sạch khi module cũ đang hoạt động; không tự chuyển hồ sơ đã cấu hình hay dỡ module đang dùng.
- Kiểm chứng NAS 361 mẫu trong hơn 30 giờ, hơn 57 giờ cùng boot/tiến trình chính; hai phân vùng đọc/ghi, BitLocker nguyên và 10 canary khớp SHA-256. Bổ sung báo cáo có hình và bộ tải MyNas với tên tương thích cũ.

## 2026-10-30
- Thu gọn cửa sổ Qt theo nội dung, bỏ vùng kéo giãn; thêm liên kết/form đổi mật khẩu SMB trong đoạn hướng dẫn kết nối, cập nhật tài khoản hiện có qua RPC được phân quyền.
- Chuyển cửa sổ cài tiện ích Windows sang Qt 6/PySide6, dùng logo GitHub của chủ repo cho cửa sổ và EXE; có thông báo trực tiếp và bố cục tự co giãn.
- Thêm nút mở thư mục NAS: giao thức khoanas trên Windows với tiện ích và bản EXE; Android gọi ứng dụng nhận liên kết smb. Tiện ích chỉ mở gốc share trên IP router được cho phép, không chứa mật khẩu.
- Bổ sung khoảng cách đoạn văn, nút mở/tải đặt cùng hàng có xuống dòng, tách hướng dẫn khỏi điều khiển trên trang kết nối.
- Thêm Các dịch vụ → Hướng dẫn kết nối trong LuCI, liên kết từ trang Ổ đĩa.
- Hướng dẫn Windows/Android, LAN/Tailscale; IP, share, tài khoản và trạng thái mount/chỉ đọc lấy từ router hiện tại, có làm mới và sao chép đường dẫn.
- API chỉ đọc thông tin kết nối, bản dịch Việt/Anh và installer được cập nhật cùng mã triển khai. Kiểm tra trực tiếp bằng Chrome qua Tailscale; chưa thử Android/4G thực tế.
- Sửa thứ tự tham số `join()` của ucode trong so sánh topology và bộ vá theme; kiểm tra bộ vá trên bản sao header, chạy lặp lại cho cùng kết quả.

## 2026-10-29
- Thêm LuCI Disk Manager tổng quát: quét ổ thực tế, thiết lập/mount/unlock theo UUID, xử lý mật khẩu nền và key root-only.
- Thêm Việt/Anh theo LuCI, bản dịch Tailscale/nút dịch vụ và sửa chung sidebar Material che nội dung.
- Cập nhật dm-zero cho kernel 6.12.112/OpenWrt 25.12.6, kèm nguồn, APK và hash kiểm chứng.
- Xác minh tự mở BitLocker chỉ đọc sau reboot, SMB qua LAN và IP Tailscale.
- Thêm hướng dẫn truy cập NAS **từ xa** trên Windows và Android; ghi rõ NTFS lớn chưa gắn, Android/4G chưa thử thực tế.
- Cập nhật README/trạng thái hiện tại, lưu README 12/10 vào lịch sử và giữ các tệp cục bộ ngoài phạm vi thay đổi.

## 2026-09-26
- Tổng hợp repo NAS hoàn chỉnh.
- Thêm public sanitized backup.
- Thêm source + release Windows/Android.
- PC app chuyển sang Windows WNet API.
- Thêm timeout/watchdog tránh treo UI.
- Thêm persistent mapping vào This PC.
- Thêm hướng dẫn Error 86/1219/1223.
- Xác nhận PRIVATE auto-unlock đang bật trên hệ thống tham chiếu.

## 2026-09-25
- Multi-volume manager NAS1/NAS2/PRIVATE.
- Watchdog self-heal.
- VeraCrypt lock/unlock.
- KSMBD chỉ chạy khi storage thật tồn tại.
- Fix dirty NTFS.
- Test SMB RW qua Tailscale.

## 2026-09-24
- Tạo bộ firmware/config backup OpenWrt 25.12.5.
- Thu thập build, MTD, partition, package metadata và recovery images.
