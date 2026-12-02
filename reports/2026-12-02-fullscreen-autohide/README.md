# Tự ẩn điều khiển toàn màn hình — Android 2.4.12

## Lỗi được quan sát

Màn hình người dùng đang ở cuối video. Bản 2.4.11 đã cho phép ẩn khi tạm dừng, nhưng vẫn loại `isCompleted` khỏi bộ đếm và luôn ép điều khiển hiện khi video kết thúc. Vì vậy trường hợp phát hết không bao giờ tự ẩn dù không chạm.

## Thay đổi

Bỏ điều kiện giữ điều khiển hiện khi `isCompleted`. Sau 3 giây không thao tác, thanh điều khiển và nút xoay ẩn khi đang phát, tạm dừng và đã kết thúc. Chạm video để hiện lại; hành vi chạm phát/tạm dừng và chạm đúp tua vẫn được giữ. Mở menu hoặc kéo thanh tua giữ nút hiện; trạng thái đang đệm cũng giữ nút hiện để người dùng xử lý.

## Xác minh trên Samsung A15

Cài đè APK ARM64 2.4.12 (versionCode 2020), giữ dữ liệu. Dùng clip mẫu Butterfly ghép dài 30 giây trong thư mục thử riêng trên NAS.

| Trường hợp | Trước khi chờ | Sau khi không chạm 4 giây | Kết quả |
|---|---|---|---|
| Tạm dừng rồi vào toàn màn hình | 0:17 / 0:30, nút Phát và xoay đang hiện | Cùng khung hình, tất cả điều khiển và nút xoay ẩn | Đạt |
| Clip phát đến hết trong toàn màn hình | 0:30 / 0:30, nút Phát đang hiện | Cùng khung hình cuối, điều khiển và nút xoay ẩn | Đạt |
| Vào toàn màn hình sau khi clip đã hết | 0:30 / 0:30, điều khiển đang hiện | Điều khiển và nút xoay ẩn | Đạt |

Cả ba lượt đều được quan sát bằng ảnh chụp thiết bị; cây UI sau thời gian chờ không còn các nút Phát/Thoát toàn màn hình. 21 bài kiểm thử trình phát đạt, gồm cả hai đường dẫn hoàn tất video. Analyzer cho hai tệp thay đổi không có lỗi. Không mở rộng phép thử này thành xác nhận về tốc độ mạng hay mọi video.

## Ảnh thực tế

### Tạm dừng

![Tạm dừng, điều khiển còn hiện](screenshots/paused-full-visible.png)

![Tạm dừng, sau khi chờ 4 giây](screenshots/paused-full-hidden.png)

### Phát đến hết

![Đã phát hết, điều khiển vừa hiện](screenshots/completed-visible.png)

![Đã phát hết, sau khi chờ 4 giây](screenshots/completed-hidden.png)

### Vào toàn màn hình khi clip đã hết

![Vừa vào toàn màn hình khi clip đã hết](screenshots/ended-enter-full-visible.png)

![Sau khi chờ 4 giây](screenshots/ended-enter-full-hidden.png)
