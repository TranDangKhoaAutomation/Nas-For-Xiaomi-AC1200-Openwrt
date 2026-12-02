**Khoa NAS 2026.12.01.1 — Android 2.4.5: video, phát nền và đọc tài liệu.**

- SMB bắt đầu 64 KiB, tăng dần tới 256 KiB; HEAD cho định dạng đã biết không đọc payload để dò MIME. Đệm thích ứng, ngừng tạo thumbnail mới trong lúc xem. Chạm video một lần để tự phát sau khi đủ đệm.
- Sửa vòng xoay sau khi đã phát hết/tạm dừng, giữ đúng nút điều khiển khi đang đệm và khi tua sau lúc kết thúc.
- **☰ → Phát nền**, mặc định tắt, có thông báo Phát/Tạm dừng/Dừng. Kết thúc lượt xem/đóng task dọn service và wakelock.
- Xem nội dung DOCX/XLSX/PPTX và ODT/ODS/ODP trong app, bố cục giản lược. PDF giữ phóng to/chuyển trang. DOC/XLS/PPT cũ chưa có trình xem.
- Giữ thumbnail/thời lượng, xoay dọc/ngang, tốc độ 0.25–2x, phụ đề SRT/VTT, chọn chất lượng thực có, sao lưu điện thoại → NAS và cắt/xoay ảnh lưu bản sao.

42 ca Flutter, analyze, 14 JVM, toàn bộ lõi Go và 8 kiểm thử đóng gói đạt. Samsung cài đè 2.4.5; ba lượt clip mẫu 7,54 giây đều đến cuối, không thấy rebuffer giữa lượt; khoảng 4 giây chờ mở trong các lượt ghi. Sáu định dạng Office đã thử trên Samsung, DOCX/PDF thử lại ở 2.4.5. Đạt: Home, Phát/Tạm dừng/Dừng, giữ vị trí khi pause, service/wakelock được dọn. Tắt màn hình: Đạt ngày 02/12: màn hình vật lý OFF ở cả hai lần đo; video tiến thêm 7 giây. Kiểm thử backup qua phiên SMB riêng trên NAS thật đạt và fixture đã dọn, cấu hình gốc giữ nguyên. Chưa xác minh 4G độc lập hoặc lịch sao lưu ảnh cá nhân. [Báo cáo và ảnh](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-01-samsung-buffering/README.md).

**Giới hạn:** router MT7621 chưa có HLS/chuyển mã theo yêu cầu; chất lượng chỉ chọn các nguồn có sẵn. Range không tự giảm bitrate. Office đọc chữ/bảng cơ bản, không giữ toàn bộ hình ảnh/bố cục phức tạp. [Video](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/docs/ANDROID-VIDEO.md) · [Tài liệu](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/docs/ANDROID-FILES.md).

Router giữ bản sửa mapper BitLocker khi USB đổi tên/dependency/diskseq. Lượt phục hồi NTFS từ xa trước đó đã đối chiếu MFT/mirror và thử ghi thành công, BitLocker vẫn mã hóa. Không chạy lại toàn bộ installer từ xa trong lượt cập nhật Android này. Windows 1.1.0 giữ Khởi động cùng Windows, một mục Start Menu và một phiên chạy.

**Tải KhoaNAS-Ready.zip, giải nén và đọc BAT-DAU.txt.** Samsung dùng KhoaNAS-Android.apk, LDPlayer x86_64 dùng KhoaNAS-Android-x86_64.apk. Cài đè giữ dữ liệu, cùng chữ ký cũ. Gói router dành riêng OpenWrt **25.12.6 / ramips/mt7621 / kernel 6.12.112**, không phải firmware Sysupgrade. Cài mới vẫn cần chọn ổ và nhập thông tin riêng; bộ công khai không chứa mật khẩu/khóa hoặc trạng thái Tailscale. SHA-256 có trong SHA256SUMS.txt.
