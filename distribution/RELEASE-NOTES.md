**Khoa NAS 2026.11.30.3 — thumbnail video và mở/phát một chạm, Android 2.4.2.**

Router: sửa mapper BitLocker còn trỏ USB cũ khi thiết bị đổi từ sda sang sdb. Kiểm tra UUID, dependency thực tế và diskseq cả khi mount vẫn tồn tại; giữ nguyên mapper khỏe, từ chối mount bận/nguồn khác, khôi phục mapper cũ ở chế độ chỉ đọc. Chỉ restart SMB khi quyền chia sẻ thay đổi.

Đã triển khai manager trên router thật. Lượt sửa từ xa bổ sung, sau khi người dùng xác nhận có bản sao dữ liệu, đã xử lý MFT/MFTMirr bằng ntfsfix trên volume tháo mount. Hai lượt kiểm tra chỉ đọc và thử tạo/đọc/xóa đạt; flags về 0x0000, mount và SMB cho phép đọc/ghi. BitLocker vẫn mã hóa, khóa tự mở giữ nguyên. ntfsfix không thay thế CHKDSK đầy đủ hoặc kiểm tra phần cứng khi có I/O.

Android **2.4.2**:

- Phiên Tailscale đã lưu có màn hình khôi phục trước khi vào app; đã đăng xuất/máy mới/LAN vào giao diện ngay. Sau 20 giây có Thử lại/Vào ứng dụng. Gộp yêu cầu đang chờ, cập nhật thông tin mạng khi IP thay đổi hoặc trở lại app.
- Lưới và danh sách hiện thumbnail/thời lượng video. Ảnh chưa có được tạo bằng các đoạn HTTP Range giới hạn 4 MiB payload, khoảng 8 giây đọc mạng; cache tối đa 80 mục, một worker, queue có giới hạn. Codec/mạng không đáp ứng thì hiện biểu tượng dự phòng. Mục lướt qua nhanh chưa gửi yêu cầu.
- Chạm video là mở và phát ngay, bỏ bước bấm Phát lần hai. Ảnh cache/poster có thể hiện khi chờ khởi tạo; ảnh chậm không chặn phát. Đổi share/kết nối hủy generation thumbnail cũ.
- Toàn màn hình theo chiều video; có nút xoay ngang/dọc. Tốc độ, chất lượng, phụ đề, âm thanh và lặp được gom trong ☰.
- Giữ tốc độ 0.25–2x, tua ±10 giây, chọn rãnh âm thanh/hình và bản cùng thư mục như Phim.720p.mp4. SRT/VTT có chỉnh cỡ chữ và sớm/trễ. Chất lượng chỉ chọn các nguồn thực sự có.
- Giữ xem TXT/PDF/ảnh, nghe âm thanh, sao lưu ảnh/video, cắt/xoay và lưu bản sao. Định dạng chưa hỗ trợ có nút Tải xuống riêng.

Build release hai ABI đạt, cùng chữ ký cũ; 37 bài Flutter, 6 bài JVM HTTP và 2 bài Go Range đạt. LDPlayer dựng thumbnail 320×180 và đọc thời lượng bằng decoder Android thực, dùng 192 KiB payload cho video mẫu 2,43 MB. Samsung Galaxy A15 đang ở **2.4.1**; chưa nhận qua ADB để cài/thử 2.4.2, chưa kiểm thử 4G trên bản mới. Chi tiết trong báo cáo. CI Linux chạy 8 bài đóng gói/hồi quy trước khi phát hành.

**Giới hạn chuyển mã:** chưa có HLS/chuyển mã theo yêu cầu. Thử FFmpeg cô lập trên RAM của router MT7621: H.264 không có thiết bị encoder, raw 1080p → MPEG-4 360p một luồng/nice 19 khoảng 1,2 fps. Đã dọn cây thử; bản gốc giữ nguyên. HTTP Range hỗ trợ phát dần/tua nhưng không tự giảm bitrate.

Windows **1.1.0** giữ Khởi động cùng Windows, một mục Start Menu và một phiên chạy. Cập nhật giữ cấu hình.

**Tải KhoaNAS-Ready.zip, giải nén và đọc BAT-DAU.txt.** Samsung dùng KhoaNAS-Android.apk (ARM64), LDPlayer dùng KhoaNAS-Android-x86_64.apk. Cài đè để giữ dữ liệu; chữ ký APK giữ nguyên. Gói router dành riêng OpenWrt **25.12.6 / ramips/mt7621 / kernel 6.12.112**, không phải firmware Sysupgrade. Cài mới vẫn cần chọn ổ và nhập thông tin riêng. Router hiện tại đã cập nhật riêng manager, không cần chạy lại toàn bộ installer từ xa.

[Báo cáo BitLocker](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-30-bitlocker-recovery/README.md) · [Video/phụ đề](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/docs/ANDROID-VIDEO.md) · [Kiểm thử thumbnail và mở một chạm](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-30-video-thumbnails/README.md).

SHA-256 nằm trong SHA256SUMS.txt. Bộ công khai không chứa mật khẩu, khóa BitLocker/SSH hoặc trạng thái Tailscale.
