Android **Khoa NAS 2.4.0**: nâng cấp trình phát video với tốc độ, chất lượng khả dụng và phụ đề.

- Tốc độ 0.25–2x, lùi/tiến 10 giây, lặp toàn bộ và bật/tắt tiếng.
- Chọn luồng hình/âm thanh thực sự có trong video hoặc bản cùng thư mục như Phim.720p.mp4. Đổi bản giữ vị trí và thiết lập; nếu bản mới lỗi thì giữ bản cũ. Không tự chuyển mã trên router.
- Phụ đề SRT/VTT cạnh video hoặc chọn trên điện thoại; cỡ chữ, chỉnh sớm/trễ và tắt phụ đề. Tối đa 1 MiB; UTF-8/UTF-16 có BOM. Phụ đề nhúng/ASS chưa hỗ trợ.
- Toàn màn hình ngang, nút Quay lại thoát toàn màn hình; vừa/lấp đầy và chọn rãnh âm thanh trong nút ⋯.

- Đọc TXT, Markdown, CSV/JSON, log và mã nguồn; hỗ trợ UTF-8/UTF-16 có BOM, tối đa 256 KiB đầu.
- Xem PDF, chuyển trang và phóng to bằng trình dựng PDF của Android. Giới hạn 32 MiB/2000 trang; app dùng cache riêng để dựng trang, xóa khi đóng, không mở hộp lưu Downloads.
- Phát âm thanh MP3/M4A/AAC/WAV/OGG/FLAC theo codec Android, có phát/tạm dừng/tua.
- Giữ xem ảnh/video trực tiếp, lưới/danh sách, thumbnail và thời lượng video.
- Word/Excel/ZIP và định dạng chưa có trình xem hiện thông báo cùng nút Tải xuống; không tự tải khi bấm tệp.
- Giữ giới hạn chờ/Hủy kết nối, Tailscale nhúng, sao lưu ảnh/video và cắt/xoay ảnh. Không cần cài app Tailscale riêng.

Windows **1.1.0** tiếp tục có Khởi động cùng Windows, một mục Start Menu và một phiên chạy. Cập nhật giữ cấu hình đã lưu.

**Tải KhoaNAS-Ready.zip, giải nén rồi đọc BAT-DAU.txt.** Điện thoại Samsung dùng KhoaNAS-Android.apk (ARM64); máy ảo LDPlayer dùng KhoaNAS-Android-x86_64.apk. Cài đè để giữ dữ liệu. Chứng thư APK giữ nguyên so với các bản trước.

Gói router dành cho OpenWrt **25.12.6 / ramips/mt7621 / kernel 6.12.112**; không phải firmware Sysupgrade. Cài mới vẫn cần chọn đúng ổ và đăng nhập bằng thông tin riêng. Bản cập nhật trình phát không yêu cầu chạy lại installer router.

**Trạng thái NAS thật ngày 28/11:** đã xác nhận Samsung 2.3.1 mở DANGKHOA qua Tailscale nhúng, cùng LAN router. Phân vùng BitLocker đang chỉ đọc, có NTFS dirty/lỗi I/O; cần kiểm tra ổ/cáp/nguồn và NTFS trước khi thử ghi. Chưa kiểm chứng 4G, tất cả codec hoặc sao lưu nền theo lịch. Các kết quả lịch sử tháng 10 không được coi là kiểm thử lại đầy đủ installer hiện tại.

**Kiểm thử 2.4.0:** analyze sạch; 28 bài Flutter đạt (27 chức năng và một bài ảnh cũ opt-in), gồm 8 bài trình phát. Đã kiểm tra ảnh dựng widget trên màn hình hẹp/ngang. Các bài video dùng giao diện nền tảng giả lập, chưa thay thế thử codec/NAS thật. Samsung chưa kết nối USB trong lượt này nên chưa cài hoặc kiểm thử 2.4.0 trên điện thoại/4G. Kết quả Samsung 2.3.2 ngày 28/11 vẫn nằm trong báo cáo lịch sử.

[Hướng dẫn video/phụ đề](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/docs/ANDROID-VIDEO.md) · [Báo cáo và ảnh minh họa](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-30-video-player/README.md).

SHA-256 của các tệp nằm trong SHA256SUMS.txt. Bộ công khai không chứa mật khẩu, khóa BitLocker/SSH hoặc trạng thái đăng nhập Tailscale.
