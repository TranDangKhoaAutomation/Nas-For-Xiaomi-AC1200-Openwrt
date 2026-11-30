**Khoa NAS 2026.11.30.2 — sửa khôi phục BitLocker, Android 2.4.1.**

Router: sửa mapper BitLocker còn trỏ USB cũ khi thiết bị đổi từ sda sang sdb. Kiểm tra UUID, dependency thực tế và diskseq cả khi mount vẫn tồn tại; giữ nguyên mapper khỏe, từ chối mount bận/nguồn khác, khôi phục mapper cũ ở chế độ chỉ đọc. Chỉ restart SMB khi quyền chia sẻ thay đổi.

Đã triển khai manager trên router thật: mapper trỏ đúng thiết bị, thư mục đọc được, SMB và cron hoạt động. **NTFS vẫn dirty (flags 0x81), còn giữ chỉ đọc.** Router ở xa nên chưa thể CHKDSK trên Windows hoặc kiểm thử ghi. BitLocker vẫn mã hóa; khóa tự mở không thay đổi. Không ép ghi hoặc xóa cờ dirty. Bản vá phần mềm không thay thế việc sửa filesystem và kiểm tra cáp/nguồn khi có lỗi I/O.

Android **2.4.1**:

- Phiên Tailscale đã lưu có màn hình khôi phục trước khi vào app; đã đăng xuất/máy mới/LAN vào giao diện ngay. Sau 20 giây có Thử lại/Vào ứng dụng. Gộp yêu cầu đang chờ, cập nhật thông tin mạng khi IP thay đổi hoặc trở lại app.
- Video mở màn hình ảnh trước, bấm Phát mới stream. Dùng ảnh cache hoặc poster cùng tên trên NAS tối đa 2 MiB; thiếu ảnh thì hiện nút Phát. Lưới chỉ lấy cache video, không tự đọc video từ xa để dựng thumbnail. Metadata chưa có có thể chưa hiện thời lượng.
- Toàn màn hình theo chiều video; có nút xoay ngang/dọc. Tốc độ, chất lượng, phụ đề, âm thanh và lặp được gom trong ☰.
- Giữ tốc độ 0.25–2x, tua ±10 giây, chọn rãnh âm thanh/hình và bản cùng thư mục như Phim.720p.mp4. SRT/VTT có chỉnh cỡ chữ và sớm/trễ. Chất lượng chỉ chọn các nguồn thực sự có.
- Giữ xem TXT/PDF/ảnh, nghe âm thanh, sao lưu ảnh/video, cắt/xoay và lưu bản sao. Định dạng chưa hỗ trợ có nút Tải xuống riêng.

Đã cài đè **2.4.1 lên Samsung Galaxy A15**, giữ dữ liệu và khởi chạy thành công. Chưa xác minh reconnect 4G hoặc phát video thật trên bản này vì ADB sau đó ngắt. Analyze sạch; 36 bài Flutter và 2 bài Go Range/bảo vệ URL đạt. Ảnh báo cáo là widget render với player giả lập. Kiểm thử mapper bằng fixture trên OpenWrt ash đạt; CI Linux chạy 8 bài đóng gói/hồi quy.

**Giới hạn chuyển mã:** chưa có HLS/chuyển mã theo yêu cầu. Thử FFmpeg cô lập trên RAM của router MT7621: H.264 không có thiết bị encoder, raw 1080p → MPEG-4 360p một luồng/nice 19 khoảng 1,2 fps. Đã dọn cây thử; bản gốc giữ nguyên. HTTP Range hỗ trợ phát dần/tua nhưng không tự giảm bitrate.

Windows **1.1.0** giữ Khởi động cùng Windows, một mục Start Menu và một phiên chạy. Cập nhật giữ cấu hình.

**Tải KhoaNAS-Ready.zip, giải nén và đọc BAT-DAU.txt.** Samsung dùng KhoaNAS-Android.apk (ARM64), LDPlayer dùng KhoaNAS-Android-x86_64.apk. Cài đè để giữ dữ liệu; chữ ký APK giữ nguyên. Gói router dành riêng OpenWrt **25.12.6 / ramips/mt7621 / kernel 6.12.112**, không phải firmware Sysupgrade. Cài mới vẫn cần chọn ổ và nhập thông tin riêng. Router hiện tại đã cập nhật riêng manager, không cần chạy lại toàn bộ installer từ xa.

[Báo cáo BitLocker và bước hoàn tất trên Windows](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-30-bitlocker-recovery/README.md) · [Video/phụ đề](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/docs/ANDROID-VIDEO.md) · [Kiểm thử app và ảnh minh họa](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-30-startup-and-streaming/README.md).

SHA-256 nằm trong SHA256SUMS.txt. Bộ công khai không chứa mật khẩu, khóa BitLocker/SSH hoặc trạng thái Tailscale.
