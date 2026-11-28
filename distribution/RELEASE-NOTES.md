Android **Khoa NAS 2.3.2**: bấm tệp để xem trong app; tải xuống là thao tác riêng.

- Đọc TXT, Markdown, CSV/JSON, log và mã nguồn; hỗ trợ UTF-8/UTF-16 có BOM, tối đa 256 KiB đầu.
- Xem PDF, chuyển trang và phóng to bằng trình dựng PDF của Android. Giới hạn 32 MiB/2000 trang; app dùng cache riêng để dựng trang, xóa khi đóng, không mở hộp lưu Downloads.
- Phát âm thanh MP3/M4A/AAC/WAV/OGG/FLAC theo codec Android, có phát/tạm dừng/tua.
- Giữ xem ảnh/video trực tiếp, lưới/danh sách, thumbnail và thời lượng video.
- Word/Excel/ZIP và định dạng chưa có trình xem hiện thông báo cùng nút Tải xuống; không tự tải khi bấm tệp.
- Giữ giới hạn chờ/Hủy kết nối, Tailscale nhúng, sao lưu ảnh/video và cắt/xoay ảnh. Không cần cài app Tailscale riêng.

Windows **1.1.0** tiếp tục có Khởi động cùng Windows, một mục Start Menu và một phiên chạy. Cập nhật giữ cấu hình đã lưu.

**Tải KhoaNAS-Ready.zip, giải nén rồi đọc BAT-DAU.txt.** Điện thoại Samsung dùng KhoaNAS-Android.apk (ARM64); máy ảo LDPlayer dùng KhoaNAS-Android-x86_64.apk. Cài đè để giữ dữ liệu. Chứng thư APK giữ nguyên so với các bản trước.

Gói router dành cho OpenWrt **25.12.6 / ramips/mt7621 / kernel 6.12.112**; không phải firmware Sysupgrade. Cài mới vẫn cần chọn đúng ổ và đăng nhập bằng thông tin riêng. Bản cập nhật xem trước không yêu cầu chạy lại installer router.

**Trạng thái NAS thật ngày 28/11:** đã xác nhận Samsung 2.3.1 mở DANGKHOA qua Tailscale nhúng, cùng LAN router. Phân vùng BitLocker đang chỉ đọc, có NTFS dirty/lỗi I/O; cần kiểm tra ổ/cáp/nguồn và NTFS trước khi thử ghi. Chưa kiểm chứng 4G, tất cả codec hoặc sao lưu nền theo lịch. Các kết quả lịch sử tháng 10 không được coi là kiểm thử lại đầy đủ installer hiện tại.

Đã cài 2.3.2 lên Samsung, thử TXT tiếng Việt, PDF chuyển trang, WAV và tệp chưa hỗ trợ trực tiếp trong giao diện. Kiểm thử xem trước: 7 bài mới đạt; toàn bộ Flutter 20 bài đạt (19 chức năng và một bài ảnh báo cáo opt-in), analyze không có vấn đề. [Báo cáo và ảnh Samsung](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-11-28-file-preview/README.md).

SHA-256 của các tệp nằm trong SHA256SUMS.txt. Bộ công khai không chứa mật khẩu, khóa BitLocker/SSH hoặc trạng thái đăng nhập Tailscale.
