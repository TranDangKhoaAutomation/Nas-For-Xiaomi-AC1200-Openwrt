# Android 2.4.0 — nâng cấp trình phát

Ngày 30/11/2026. Thay trình phát chỉ có phát/tạm dừng/tua bằng các điều khiển sau:

- Tốc độ 0.25–2x; lùi/tiến 10 giây; lặp toàn bộ; bật/tắt tiếng.
- Chọn luồng hình/âm thanh thực sự được Android cung cấp. Nếu có nhiều luồng hình, hỗ trợ lựa chọn Tự động hoặc một luồng cụ thể.
- Phát hiện các bản cùng thư mục như Phim.mp4, Phim.720p.mp4, Phim.1080p.mp4. Đổi bản giữ vị trí, tốc độ, lặp, âm lượng và phụ đề; bản mới lỗi thì giữ bản cũ.
- Phụ đề SRT/VTT từ NAS hoặc chọn trên điện thoại; UTF-8/UTF-16 có BOM, tối đa 1 MiB. Chọn/tắt, cỡ chữ 14–32, chỉnh sớm/trễ từng 0,5 giây trong khoảng ±30 giây.
- Vừa/lấp đầy màn hình, toàn màn hình ngang và nút Quay lại thoát toàn màn hình trước khi đóng. Tạm dừng khi app mất hoạt động; hủy tài nguyên khi đóng trình phát.
- Tách trình phát khỏi thumbnail, giữ xem ảnh, chỉnh ảnh, văn bản/PDF và tải xuống riêng.

[Hướng dẫn sử dụng](../../docs/ANDROID-VIDEO.md).

## Phạm vi chất lượng và phụ đề

Không có máy chủ chuyển mã trong thay đổi này. MP4 một luồng vẫn phát bản gốc; đổi chất lượng cần luồng hoặc bản đã mã hóa sẵn. Phụ đề nhúng trong video và ASS/SSA chưa được hỗ trợ. Không coi việc chọn tốc độ hoặc lấp đầy màn hình là giảm bitrate mạng. Không sửa dữ liệu video trên NAS.

Phụ đề NAS đọc qua HTTP loopback đã có token, không gửi tới dịch vụ bên ngoài. Giới hạn 1 MiB được kiểm tra cả header, Content-Range và dữ liệu thực đọc; không theo redirect, có giới hạn chờ. Chỉ liệt kê các tệp con cùng thư mục có tên gốc tương ứng, tối đa 20 bản hình và 30 phụ đề; URL chỉ được tạo khi cần.

## Kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| Flutter analyze | Sạch |
| Toàn bộ Flutter | 28 bài đạt: 27 chức năng và một bài ảnh báo cáo cũ opt-in không render trong lượt toàn bộ |
| Trình phát mới | 8 bài đạt, gồm các kiểm tra bên dưới |
| Ghép tên tệp | Chỉ nhận đúng video/phụ đề cùng bộ; bỏ thư mục và phim tên gần giống; chưa tạo URL khi chỉ duyệt tùy chọn |
| Phụ đề | SRT/VTT tiếng Việt, UTF-16, từ chối rỗng/quá lớn; đọc có giới hạn; từ chối URL ngoài loopback và phản hồi redirect |
| Điều khiển | Tốc độ/tua/lặp/mute được truyền tới giao diện nền tảng của VideoPlayerController |
| Chuyển chất lượng | Giữ vị trí 10 giây, 2x, lặp và phụ đề; lỗi khởi tạo bản mới giữ trình phát cũ |
| Luồng hình/âm thanh | Lựa chọn đúng ID luồng, lấy lại trạng thái âm thanh sau chọn |
| Bố cục và toàn màn hình | Màn hình hẹp và ngang 640×360 không tràn; Quay lại trả AppBar |
| Ảnh giao diện | Dựng từ widget thật với dữ liệu/nền tảng phát giả lập; đã mở ảnh kiểm tra bố cục |
| APK release | ARM64 / x86_64 build thành công; versionName 2.4.0, versionCode 2008 / 4008; nguồn Dart khớp repo |
| Cài đè và lõi mạng | apksigner xác minh cùng chứng thư 2.3.2; libgojni.so trong cả hai APK khớp byte với bản 2.3.2 |

Các bài trình phát dùng nền tảng video giả lập để xác minh luồng điều khiển; không thay cho kiểm tra codec/hardware decoder hoặc phát video thật qua NAS. Samsung không kết nối USB trong lượt này; chưa cài/thử bản 2.4.0 trên điện thoại hoặc 4G, chưa xác minh nút chọn phụ đề trên bộ chọn tệp Android thật. Không thay đổi router, tài khoản, khóa hoặc dữ liệu NAS trong lượt này. Kết quả Samsung 2.3.2 ngày 28/11 được giữ trong báo cáo riêng.

Quá trình kiểm thử phát hiện tràn hàng nút đồng bộ phụ đề; đã đổi sang bố cục tự xuống dòng. Kiểm tra chuyển chất lượng cũng đảm bảo không giữ trạng thái đang đổi trong lúc chờ giải phóng trình phát cũ.

Lượt build tăng dần gặp AccessDeniedException tại thư mục merged_native_libs trên Windows. Đã dừng daemon và build từ thư mục mới với mã nguồn cuối cùng; cả hai ABI thành công. Không dùng APK của lượt build trung gian. Mục Giới thiệu cũng đã đổi từ nhãn 2.3.1 cũ sang 2.4.0.

## APK

Cài đè để giữ dữ liệu và đăng nhập. Không cần chạy lại bộ cài router.

| Thiết bị | Tệp | SHA-256 |
|---|---|---|
| Samsung/ARM64 | [KhoaNAS-v2.4.0-arm64-v8a.apk](../../releases/android/KhoaNAS-v2.4.0-arm64-v8a.apk) | a03fc9508e0d868548f0d2e9b2d15960cae3964ca7cf401cf6ceee369486488c |
| LDPlayer x86_64 | [KhoaNAS-v2.4.0-x86_64.apk](../../releases/android/KhoaNAS-v2.4.0-x86_64.apk) | 82aad122101e4b0deadde5c54c6954624076af8b477aaf57225a69c1b22e550f |

## Ảnh minh họa từ widget test

Đây là ảnh dựng của giao diện thật với player giả lập và dữ liệu thử, **không phải ảnh chụp Samsung hoặc bằng chứng phát NAS thật**.

![Phụ đề và điều khiển mới](screenshots/01-player-subtitles-illustration.png)

![Cỡ chữ và đồng bộ phụ đề](screenshots/02-subtitle-settings-illustration.png)

![Chọn luồng hoặc bản video](screenshots/03-quality-illustration.png)
