# Truy cập NAS trên Windows và Android

Cập nhật **11/12/2026**. Tên NAS dùng cho Explorer là **`mynas`**. My Nas cho Windows tự cài thành phần mạng Windows riêng đi kèm; thành phần này tạo route hệ điều hành để My Nas và File Explorer truy cập SMB. Không cần cài ứng dụng Tailscale riêng. Engine Tailscale nhúng trong My Nas là fallback cho kết nối bên trong app, nhưng engine riêng không tạo route Explorer. Bản nâng cấp đã kiểm tra giữ nguyên tiến trình MyNasNetwork hiện có và payload của nó. Ở lần cài đầu có thể cần tự chấp thuận hộp thoại UAC để cài thành phần mạng này. Router và ổ NAS phải đang chạy.

## Windows: My Nas

My Nas 1.6.9 đã được kiểm thử trên hai share thật; xem [báo cáo QA](../reports/2026-12-10-final-qa/README.md). Mở ứng dụng từ Start Menu, vào **Kết nối**, chọn **VPN My Nas** hoặc LAN và kết nối NAS. Lần đầu đăng nhập qua trình duyệt nếu ứng dụng yêu cầu. App cài và khởi chạy thành phần mạng Windows đi kèm để route tới NAS dùng được trong Explorer.

Trong **Tệp tin**, chọn share và duyệt nội dung. Trong **Sao lưu**, chọn thư mục nguồn trên Windows và thư mục đích trong share đang mở. Có thể chọn số luồng, chạy thủ công hoặc đặt lịch khi My Nas còn hoạt động. Kết nối đã lưu có thể tự kết nối lại khi ứng dụng mở.

## Windows: File Explorer và ánh xạ ổ

Explorer cần route hệ điều hành tới NAS. My Nas 1.6.9 cài thành phần mạng Windows đi kèm; thành phần này là luồng được khuyến nghị và không yêu cầu ứng dụng Tailscale riêng. Engine nhúng trong app là fallback cho kết nối nội bộ của My Nas, không tự định tuyến Explorer. Bản nâng cấp giữ nguyên thành phần MyNasNetwork đang chạy và payload hiện có theo kiểm tra QA.

Nhập một trong các đường dẫn vào thanh địa chỉ Explorer:

```text
\\mynas\DANGKHOA
\\mynas\BITLOCKER
```

Khi được hỏi, nhập tài khoản SMB được cấp và mật khẩu tương ứng. Không dùng mật khẩu quản trị router hoặc mật khẩu BitLocker thay cho thông tin SMB.

Để ánh xạ ổ bền vững, chọn **This PC → Map network drive**, chọn ký tự còn trống, rồi nhập một UNC ở trên. Bật **Reconnect at sign-in** nếu muốn Windows thử kết nối lại khi đăng nhập. Thành phần mạng My Nas cần đang hoạt động để route từ xa sẵn sàng.

## Android

My Nas **2.4.30+39** đạt 133/133 bài Flutter; hai APK nằm trong bản phát hành này. [Tải APK cho Samsung](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas-Android.apk). APK ARM64 SHA-256 `b6aa7cae329197f004f3b38255d978ca3fd038cb64ebdf46f85a6e0b97fd361e`; x86_64 SHA-256 `cb8542332cf54947a8ff893460060cb4ebb7f382ad970df911452ff65726cc65`. Chưa cài hoặc kiểm thử bản mới trên Samsung/emulator trong đợt này. Trong ứng dụng, chọn **Từ xa → Đăng nhập Tailscale**, nhập thông tin SMB được cấp, rồi chọn share. [Manifest kiểm chứng](../releases/android/verification-2.4.30.json). Để quản lý tệp bằng ứng dụng Android khác, ứng dụng đó cần hỗ trợ SMB2/SMB3 và điện thoại cần VPN Tailscale riêng.

## Phạm vi kiểm chứng

Truy cập tệp, sao lưu, đồng bộ hai chiều và ánh xạ ổ tạm đã đạt trên hai share thật trong kiểm thử Qt/SMB cô lập. Thao tác foreground trực tiếp không được tự động hóa sau Escape. Gate NAS 30 giờ đạt; xem số mẫu và giới hạn trong [báo cáo QA](../reports/2026-12-10-final-qa/README.md). Tên thiết bị cũ `openwrt` đã được thay bằng alias `mynas` trong hướng dẫn hiện hành.
