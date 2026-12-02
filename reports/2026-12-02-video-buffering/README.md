# Kiểm tra phát video NAS — 02/12/2026

## Nguyên nhân

Bản 2.4.9 đã nới thời hạn chờ ở tầng Flutter nhưng chưa thay timeout đọc HTTP của Media3. Media3 vẫn dừng đọc sau khoảng 8 giây nếu proxy video trong app còn chờ NAS trả Range qua SMB/Tailscale, dẫn tới `SocketTimeoutException` và thoát player.

## Bản sửa

Đã vendoring `video_player_android` 2.12.2 vào `software/android/packages/video_player_android` và cấu hình `DefaultHttpDataSource.Factory` chờ tối đa 60 giây cho phản hồi HTTP. Bản sửa áp dụng trong app; không cần Windows làm máy chuyển mã hay tạo nhiều bản video. Mức này là thời gian chờ tối đa cho phản hồi chậm, không làm mạng nhanh hơn.

## Kiểm tra thực tế

- Samsung A15, Khoa NAS 2.4.10 cài đè lên bản trước, giữ dữ liệu ứng dụng.
- Mở `video-background.mp4` (30 giây) từ thư mục kiểm tra trên NAS, không tải về máy.
- Ảnh ở mốc 10 giây ghi nhận đang phát tại 0:23/0:30; ở mốc 20 giây clip đã phát hết; màn hình vẫn ở player khi kiểm tra lại tại 60 giây.
- Logcat sau lượt phát không có `SocketTimeoutException`, `PlaybackException` hoặc `Source error`.
- Flutter: 47/47 bài test đạt; `flutter analyze lib test` không có lỗi; APK release arm64 và x86_64 build thành công.

## Giới hạn

Bài kiểm tra xác nhận clip 30 giây trên kết nối lúc thử. Video bitrate cao hơn tốc độ mạng vẫn có thể đệm; khi NAS/mạng không phản hồi, player giờ có thể chờ đến 60 giây trước khi báo timeout. Chưa đo clip dài nhiều phút hoặc nhiều điều kiện mạng.

## Ảnh

![Đang phát tại mốc 10 giây](screenshots/playback-10s.png)

![Đã phát hết tại mốc 20 giây](screenshots/playback-20s.png)

![Player vẫn mở tại mốc 60 giây](screenshots/playback-60s.png)
