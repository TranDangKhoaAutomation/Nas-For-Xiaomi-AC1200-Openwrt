# My Nas 2.4.21 — thông báo lỗi dễ hiểu

04/12/2026 · © Trần Đăng Khoa.

Đã cài đè My Nas 2.4.21 (code 2030) lên Samsung A15, giữ dữ liệu và thiết lập.

## Những gì đã sửa

Thông báo nói rõ **việc gì chưa xong, nguyên nhân đã biết và bước xử lý tiếp theo**. Lỗi chưa được nhận diện ghi rõ chưa xác định nguyên nhân, không đoán đó là sai mật khẩu, tệp hỏng hay mạng yếu. Chuỗi lỗi hệ thống, đường dẫn kỹ thuật và nội dung lỗi chưa biết không được hiện nguyên văn.

| Trường hợp | Người dùng được hướng dẫn |
|---|---|
| Tệp đang được dùng, xung đột truy cập SMB | Đóng phần xem trước/ứng dụng đang mở tệp, chờ một lát rồi thử lại |
| Xóa dở thư mục | Báo số mục đã xóa hoàn tất; nói rõ một số tệp con có thể đã bị xóa và cần làm mới để kiểm tra |
| Tải nhiều dở | Giữ số tệp đã lưu, thông báo các tệp còn lại chưa xong và nguyên nhân |
| Tạo thư mục/đổi tên/tải lên đã xong nhưng làm mới thất bại | Báo thao tác đã thành công; yêu cầu làm mới để kiểm tra trước khi thực hiện lại |
| Sai thông tin đăng nhập SMB | Kiểm tra tài khoản/mật khẩu chia sẻ tệp trên router |
| Mất kết nối hoặc hết thời gian chờ | Kiểm tra mạng/router/Tailscale rồi kết nối lại |
| Thiếu quyền SMB hoặc quyền Android | Hướng dẫn đúng nơi kiểm tra quyền; không gộp mọi lỗi thành sai mật khẩu |
| Ổ chỉ đọc, đầy dung lượng hoặc lỗi đọc/ghi | Kiểm tra đúng trạng thái/dung lượng/cáp/nguồn trước khi ghi tiếp |
| Tệp mất hoặc trùng tên | Làm mới danh sách, đổi tên/chọn nơi lưu khác; dữ liệu có sẵn không bị ghi đè |
| PDF/Office | Giữ nguyên nhân đã xác định như giới hạn 32 MiB, tài liệu khóa hoặc vượt giới hạn xử lý; hướng dẫn tải về mở bằng app khác |
| Ổ đĩa trên router | Hiển thị lỗi của tác vụ gắn/mở khóa/tháo gắn và hướng xử lý thay cho mã lỗi |
| Sao lưu nền | Thông báo và trạng thái nền phân biệt lỗi tài khoản, mạng, quyền, đầy/khóa ghi thay cho một câu chung |

## Hình minh họa và phạm vi kiểm thử

Ảnh dưới được dựng từ **luồng thật của app trong Flutter widget test**, dùng thư mục mẫu và lỗi SMB mô phỏng. Đây không phải ảnh dữ liệu cá nhân hay ảnh chụp Samsung.

![Xóa thư mục chưa hoàn tất do tệp đang được dùng](images/delete-in-use.png)

Đã thử trên Samsung bằng thư mục mẫu riêng: tạo thư mục trùng tên bị NAS từ chối và app hiện thông báo tiếng Việt, giải thích dữ liệu cũ được giữ cùng cách đổi tên/chọn nơi lưu khác. Thư mục mẫu đã được dọn, thời gian tắt màn hình trả về thiết lập trước khi thử.

![Thông báo trùng tên thực tế trên Samsung](images/samsung-duplicate.png)

Không thử xóa lại thư mục sao lưu cá nhân để tái hiện lỗi. Chưa gây đầy ổ, hỏng hệ thống tệp hoặc ngắt mạng trên Samsung; các trường hợp đó được kiểm tra bằng lỗi đầu vào và luồng giả lập trong bộ kiểm thử, không bằng thay đổi nguy hiểm trên NAS.

## Kết quả xác minh

- **100 kiểm tra Flutter đạt**, gồm kết nối, điều hướng, tìm/lọc/chọn, video/phụ đề, sao lưu và trình xem tài liệu. Có kiểm tra luồng xóa thư mục nhận lỗi xung đột rồi hiển thị nguyên nhân cùng cảnh báo xóa dở.
- **20 kiểm tra Android JVM đạt**, gồm phân loại thông báo nền, các giới hạn trình xem và chống lộ URL/đường dẫn qua thông báo.
- `flutter analyze --no-pub lib test`: không có vấn đề.
- Kiểm tra lỗi chưa biết không hiện mật khẩu giả, token hoặc đường dẫn đầu vào. Tên tệp như `timeout.jpg` không khiến lỗi SMB chưa biết bị hiểu nhầm là lỗi mạng.
- APK arm64 và x86_64 được đóng gói; mã kiểm tra từng bản nằm trong `distribution/release.json` và trang tải Android.

Lượt này sửa **cách báo lỗi**. Không khẳng định đã loại bỏ nguyên nhân tệp bị giữ bởi ứng dụng khác hoặc mọi sự cố mạng/ổ đĩa.

[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) · [Hướng dẫn app](../../software/android/README.md)
