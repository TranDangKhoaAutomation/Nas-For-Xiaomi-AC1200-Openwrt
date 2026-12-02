**Khoa NAS 2026.12.02.1 — Android 2.4.6: menu nổi trên video và Thông tin tệp.**

- Nút bánh răng mở bảng nổi ngay trên video, neo cạnh nút như cách bố trí YouTube; không còn BottomSheet/hiệu ứng trượt từ dưới lên. Menu tối, giá trị bên phải, menu con có nút quay lại; các mục ít dùng gom trong Cài đặt khác.
- Bỏ chọn Chất lượng. Thử chuyển mã 480p/360p thật trên MT7621 không tạo video kịp tốc độ xem; không đưa chế độ không đáp ứng vào app, không dùng Windows làm máy chuyển mã.
- Thêm Thông tin tệp: tên, vị trí trên NAS, loại, dung lượng, ngày sửa, thời lượng, độ phân giải; codec/fps/bitrate chỉ hiện khi đọc được. Mở thông tin không tạo lại player hoặc tải toàn bộ video, không hiện URL token/mật khẩu.
- Giữ xem trực tiếp theo Range, thumbnail/thời lượng, phát nền, tốc độ, phụ đề SRT/VTT, xoay, xem tài liệu và sao lưu một chiều điện thoại → NAS.

43 ca Flutter, analyze và 8 kiểm thử đóng gói/mapper đạt. Samsung đã cài đè 2.4.6, APK khớp SHA-256 bản phát hành; menu nổi/thông tin dọc-ngang, quay lại và đổi tốc độ đã thử trên máy thật. Phép thử router: đoạn 480p đầu 2 giây cần khoảng 31 giây; 360p cần khoảng 22 giây. H.264 phần mềm thiếu trong build chính thức, phần cứng không có thiết bị. Đã dọn môi trường RAM, giữ nguyên gói hệ thống, SMB, Tailscale và mount. [Báo cáo, số đo và ảnh](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-02-hls-transcoding/README.md).

Phát bản gốc vẫn có thể đệm khi mạng không đủ bitrate. Không có chuyển mã HLS theo yêu cầu trong app đang dùng. Không phụ thuộc vào máy tính đang bật. Bộ thử nghiệm thủ công được giữ riêng trong mã nguồn, không được installer cài.

**Tải KhoaNAS-Ready.zip, giải nén và đọc BAT-DAU.txt.** Samsung dùng KhoaNAS-Android.apk; LDPlayer x86_64 dùng KhoaNAS-Android-x86_64.apk. Cài đè giữ dữ liệu, cùng chữ ký cũ. Windows giữ bản tiện ích mở NAS 1.1.0; không phải dịch vụ chuyển mã. Router giữ các bản sửa đã có; chỉ cập nhật Android thì không cần chạy lại installer router. Gói router dành riêng OpenWrt 25.12.6 / ramips/mt7621 / kernel 6.12.112, không dùng làm firmware Sysupgrade. Cài mới vẫn cần thông tin riêng; không đóng gói mật khẩu, khóa hoặc trạng thái Tailscale.
