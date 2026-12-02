# Khoa NAS 2.4.13 — hướng màn hình, thao tác chạm và nút kết nối

## Kết quả trên Samsung A15

Đã cài đè bản ARM64 2.4.13 (versionCode 2021), giữ dữ liệu ứng dụng. Dùng các clip mẫu Butterfly 7 và 30 giây trong thư mục thử riêng trên NAS.

| Kiểm tra | Kết quả |
|---|---|
| Trang duyệt tệp ban đầu dọc, xoay video qua dọc/ngang, thoát toàn màn hình rồi đóng video | Trở lại trang dọc, đạt |
| Trang duyệt tệp ban đầu ngang, xoay video dọc, thoát toàn màn hình rồi đóng video | Trở lại trang ngang và giữ ổn định sau 4 giây, đạt |
| Bật lại tự xoay Android sau lượt khôi phục ngang | Khóa tạm trong Activity được bỏ; đổi thiết lập khóa dọc cho trang về dọc, đạt |
| Video tạm dừng, điều khiển đã ẩn: chạm lần đầu | Hiện nút Phát, video vẫn ở 0:01/0:30, đạt |
| Chạm lần tiếp theo khi điều khiển đang hiện | Video phát tiếp đến 0:03/0:30, nút Tạm dừng hiện, đạt |
| Tab Kết nối khi đã kết nối | Chỉ một nút Ngắt kết nối; không còn nút Kết nối NAS đặt cạnh, đạt |
| Nhấn Ngắt kết nối rồi Kết nối NAS | Nút đổi theo trạng thái và kết nối lại thành công; Tailscale vẫn đăng nhập, đạt |

27 kiểm thử Flutter về trình phát và kết nối đạt. `flutter analyze --no-pub lib test` không có lỗi. APK release ARM64/x86_64 và gói cài sẵn build thành công. Đây là kiểm tra hành vi giao diện và chính sách xoay, không phải phép đo truyền video dài hạn.

## Cách sửa

- Lưu hướng duyệt tệp trước khi vào toàn màn hình; nút xoay trong player không ghi đè bản lưu. Thoát toàn màn hình khôi phục hướng đã lưu.
- Samsung có thể đổi hướng khóa của hệ thống trong lúc video bị ép dọc/ngang. Khi đóng video, Android Activity khôi phục hướng duyệt tệp nếu máy đang khóa xoay; nếu tự xoay bật thì theo hệ thống. Một observer bỏ khóa tạm khi người dùng thay đổi thiết lập xoay. App không ghi thiết lập xoay hệ thống; các thay đổi dùng để mô phỏng lúc kiểm thử đã được hoàn nguyên.
- Lần chạm khi nút đang ẩn chỉ hiện nút; lần chạm kế tiếp mới đổi phát/tạm dừng. Nhánh chạm đúp trái/phải tua 10 giây giữ nguyên và có kiểm thử.
- Nút Kết nối NAS dùng cùng vị trí và đổi thành Ngắt kết nối dựa trên phiên SMB. Nút ngắt cũ bị bỏ. Trạng thái bận vẫn vô hiệu hóa thao tác.

Sau thử nghiệm đã dọn đúng thư mục/tệp mẫu riêng và để app kết nối NAS.

## Ảnh kiểm chứng

### Chạm khi điều khiển đang ẩn

![Chạm lần đầu: vẫn tạm dừng tại 0:01](screenshots/first-tap-paused.png)

![Chạm lần sau: phát tiếp tại 0:03](screenshots/second-tap-playing.png)

### Hướng khi trở lại duyệt tệp

![Khôi phục ngang](screenshots/restored-landscape.png)

![Khôi phục dọc](screenshots/restored-portrait.png)

![Đã trả quyền xoay khi thay đổi thiết lập Android](screenshots/system-rotation-released.png)

### Một nút kết nối/ngắt kết nối

![Đang kết nối NAS](screenshots/connected-button.png)

![Sau khi ngắt NAS](screenshots/disconnected-button.png)
