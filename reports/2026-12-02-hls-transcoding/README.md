# Thử chuyển mã trực tiếp và cập nhật menu video 2.4.6

Ngày 02/12/2026, GMT+7. Yêu cầu: NAS tự xử lý chất lượng theo yêu cầu, gửi từng đoạn, giữ một video gốc và hoạt động khi máy tính tắt. Phép thử chuyển mã trên Xiaomi MT7621 **không đạt điều kiện triển khai**. Không cài dịch vụ phụ thuộc Windows; app giữ phát bản gốc qua Range, bỏ mục Chất lượng và thêm Thông tin tệp.

## Thử thực tế trên router

Đã viết [bộ tạo luồng HLS thử nghiệm có giới hạn](../../scripts/experimental/nas-hls-480p). Job chạy khi được gọi, giải mã/scale/mã hóa rồi xuất fMP4 thành các đoạn mục tiêu 2 giây. Playlist giữ 3 đoạn và dọn đoạn cũ; không tạo các bản 480p/720p đầy đủ trên ổ NAS. Bộ tạo luồng và mẫu chỉ nằm trong thư mục RAM riêng, không thêm boot hook hay thay cơ sở dữ liệu gói hệ thống.

Dùng FFmpeg 6.1.4-r1 và libffmpeg-full từ feed OpenWrt 25.12.6 chính thức, xác minh chữ ký bằng khóa hệ thống. Cài vào root riêng dưới /tmp, tắt scripts và commit hooks. Mẫu gốc Butterfly từ SDK video_player: H.264/AAC, 1280×720, 30000/1001 fps, 7,54 giây, 2.429.896 byte. Loop mẫu tối đa 24 giây nội dung để quan sát nhiều đoạn. Không đọc video cá nhân.

| Lượt thử | Kết quả |
|---|---|
| H.264 gốc → 480p | Không mở được decoder. Build chính thức tắt decoder H.264/HEVC bằng phần mềm; v4l2m2m không có thiết bị khả dụng. Encoder H.264 phần cứng cũng chưa có đường hoạt động |
| Đối chứng MPEG-4 720p → 480p | Router thật tạo 854×480 MPEG-4/AAC; nhận đoạn 2,002 giây đầu sau 30,672 giây. Tổng 3,337 giây video sau 48,015 giây, khoảng 0,070×; RSS đỉnh 22.136 KiB |
| Đối chứng MPEG-4 720p → 360p | Router thật tạo 640×360 MPEG-4/AAC; nhận đoạn 2,002 giây đầu sau 22,156 giây. Tổng 3,637 giây video sau 37,594 giây, khoảng 0,097×; RSS đỉnh 19.968 KiB |
| Truyền/giải mã đầu ra | Client tải playlist và từng đoạn qua uhttpd loopback + SSH tunnel; ghép init/fragment rồi ffprobe xác minh kích thước, FFmpeg giải mã không lỗi |
| Giới hạn và tự dừng | Một luồng, nice 19, CPU tối đa 60 giây, deadline tối đa 90 giây, dừng nếu MemAvailable dưới 32 MiB. Hai phép đo dừng do deadline 45/35 giây, có thêm thời gian thoát/thu đoạn cuối |
| Kiểm thử bảo vệ | Từ chối 4 yêu cầu sai đường dẫn/độ phân giải/deadline/trùng phiên. Encoder giả treo được watchdog dừng sau 16,25 giây với deadline 15 giây; khóa phiên được giải phóng |

Đối chứng MPEG-4 được tạo trước từ cùng nội dung để tách lỗi codec khỏi tốc độ xử lý. **Đây không phải chứng minh chuyển mã H.264 gốc đã hoạt động**, cũng chưa xác minh Android phát HLS/MPEG-4. RSS chỉ tính tiến trình encoder, không phải toàn bộ RAM hệ thống. Đây là cấu hình thử giới hạn nhằm giữ quản trị router; không phải benchmark mọi cấu hình/codec hoặc hiệu năng tối đa.

![Tốc độ đoạn video đã nhận so với thời gian thực](generation-speed.png)

Mỗi giây xem cần ít nhất một giây nội dung mới, cộng dự phòng mạng. Với số đo này, đoạn đầu xem hết trong 2 giây còn đoạn tiếp theo mất hàng chục giây mới tạo xong. Vì vậy thêm HLS không khắc phục được gián đoạn trên cấu hình đã thử. **Không đưa chế độ chuyển mã này vào app đang sử dụng.**

![Khung hình lấy từ luồng 480p do chính router tạo](router-generated-480p.png)

[Toàn bộ số đo đã lọc](measurements.json). Cách chia đoạn/dọn đoạn theo [FFmpeg HLS muxer](https://ffmpeg.org/ffmpeg-formats.html#hls-2). Feed dùng trong thử nghiệm: [OpenWrt 25.12.6 mipsel_24kc](https://downloads.openwrt.org/releases/25.12.6/packages/mipsel_24kc/packages/).

## Hoàn nguyên router

Đã dừng listener thử chỉ bind 127.0.0.1, đóng SSH tunnel và xóa đúng cây RAM của phiên thử. /tmp trở lại 548 KiB đã dùng. Hash video mẫu đầu vào giữ nguyên; hash /etc/apk/world, /lib/apk/db/installed và cấu hình SMB khớp trước thử; PID Tailscale/SMB và mount không đổi. Không ghi metadata BitLocker/NTFS, không chạy lại installer hoặc khởi động lại router.

## Menu cài đặt nổi 2.4.6

- Nút **⚙** mở bảng nổi tối ngay trên video, chữ trắng, biểu tượng trái và giá trị phải; bỏ tiêu đề lớn và đoạn mô tả phát nền. Menu con có mũi tên quay lại. Không dùng BottomSheet hoặc hiệu ứng trượt từ dưới; chạm ngoài bảng để đóng. Các mục ít dùng nằm trong Cài đặt khác. Tham khảo cách nhóm chức năng trong [trình phát YouTube](https://support.google.com/youtube/answer/7509567?co=GENIE.Platform%3DAndroid).
- Bỏ mục **Chất lượng**, bỏ chọn luồng hình/bản 480p/720p trong menu. Không gắn nhãn 480p khi dữ liệu vẫn là bản gốc.
- **Thông tin tệp**: tên, vị trí tương đối trên NAS, loại tệp, dung lượng, ngày sửa, thời lượng và độ phân giải. Codec/fps/bitrate hình chỉ hiện nếu player cung cấp. Không đọc lại toàn bộ tệp, không hiện URL có token hay thông tin đăng nhập.
- Mở thông tin không tạo lại player, giữ vị trí, tốc độ và trạng thái đang phát. Bản gốc vẫn đọc theo phần; không có phụ thuộc vào máy tính.

Kiểm tra mã sạch; 43 ca Flutter đạt, gồm menu/thông tin không làm khởi động lại video, metadata thiếu không bịa giá trị, phát nền, đệm, tua, phụ đề và kết nối. Ảnh widget là minh họa với dữ liệu giả, tách khỏi ảnh Samsung thật. Samsung Galaxy A15 đã cài đè 2.4.6/2014, cùng chữ ký và đối chiếu SHA-256 APK đã cài khớp byte với release. Đã thử menu nổi, bỏ Chất lượng, thông tin tệp đúng (dung lượng, đường dẫn, 0:30, 1280×720, codec/fps/bitrate), nút quay lại, đổi tốc độ 1.5× và menu/thông tin ở màn hình ngang. Không ghi nhận lỗi Flutter/RenderFlex trong lượt máy thật. [Kết quả máy thật](samsung-checks.json).

## Giới hạn còn lại

Giữ phát gốc không bảo đảm hết đệm khi tốc độ mạng thấp hơn bitrate. Chia đoạn không tự giảm bitrate; menu mới không hứa khả năng phần cứng chưa có. Không triển khai chuyển mã trên Windows vì yêu cầu NAS phải dùng được khi máy tính tắt. Sao lưu điện thoại → NAS vẫn giữ bản gốc và mặc định tắt cho tới khi người dùng chọn nguồn/đích và bật lịch.

## Minh họa bố cục từ widget test

Hai ảnh dưới dùng player và dữ liệu giả, không phải ảnh chụp Samsung.

![Menu tối, bỏ mục Chất lượng](menu-widget-illustration.png)

![Thông tin tệp trong bảng tối](info-widget-illustration.png)

## Ảnh Samsung thật — bản cài cuối 2.4.6

Các ảnh chỉ dùng clip mẫu và thư mục riêng do lượt kiểm thử tạo; không dùng ảnh/tài liệu cá nhân. Đã dừng player và dọn tệp mẫu sau thử, trả thời gian tự tắt màn hình về giá trị trước lượt thử. APK ARM64: `f7ff8082d54660e85811db44a3819f8dfcf254e69ca6c09fbc491573ed8a311f`; x86_64: `304b039a839e5fee21d05cbbdcfc3090ce8a655b3d25a497c6296bc20d99f2da`. 8 kiểm thử đóng gói/mapper đạt trên POSIX shell; lớp Kotlin/AAR không đổi, đối chiếu với 14 ca JVM đã đạt ở 2.4.5. Runtime 2.4.6 thử trên Samsung; không suy ra đã thử LDPlayer/4G độc lập ở lượt này.

![Samsung: bảng cài đặt nổi trên video](samsung-menu.png)

![Samsung: thông tin tệp và metadata thực tế](samsung-file-info.png)

![Samsung: bảng nổi khi xoay ngang](samsung-menu-landscape.png)

![Samsung: thông tin tệp trong màn hình ngang](samsung-info-landscape.png)
