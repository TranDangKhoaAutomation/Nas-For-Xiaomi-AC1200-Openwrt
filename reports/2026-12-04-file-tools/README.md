# My Nas 2.4.19 — tìm, lọc, chọn nhiều và sửa lỗi kết nối

04/12/2026 · Samsung A15 SM-A155F · © Trần Đăng Khoa.

## Lỗi đã kiểm tra

- Lần kết nối trước báo hết thời gian chờ đọc TCP/SMB. Router vẫn online, dịch vụ SMB chạy và hai phân vùng được gắn đọc/ghi; thử phiên mới trên Samsung mở được DANGKHOA. Chưa có bằng chứng xác định vị trí mất gói. App nay thử lại đúng một lần với phiên mới khi lỗi mạng tạm thời, vẫn có giới hạn chờ tổng và Hủy kết nối. Lỗi tài khoản/mật khẩu không tự thử lại.
- `go-smb2.TransportError` không có `Unwrap`, khiến lỗi timeout bên trong lọt qua phân loại. Đã đọc nguyên nhân bên trong, phân biệt lỗi mạng với lỗi đăng nhập và hiển thị thông báo tiếng Việt.
- Lỗi xóa trước đây xảy ra vì thư mục còn nội dung, còn thao tác cũ chỉ xóa thư mục trống. Bản mới xóa cả nội dung sau xác nhận rõ tên mục và tính không thể hoàn tác. Chặn gốc chia sẻ và đường dẫn vượt thư mục.

## Dùng các chức năng mới

1. Trong **Tệp**, gõ vào **Tìm trong thư mục**. Tìm theo tên ở thư mục đang mở, không phân biệt hoa/thường hoặc dấu tiếng Việt; ví dụ `huong` tìm được `01-hướng-dẫn.txt`. Đây là tìm trong danh sách đã tải, không quét toàn bộ NAS.
2. Nhấn nút lọc cạnh ô tìm: **Tất cả, Ảnh, Video, Âm thanh, Tài liệu, Thư mục**. Có thể kết hợp với từ tìm kiếm. Số mục phù hợp được hiển thị.
3. Nhấn giữ một mục hoặc chọn **⋮ → Chọn nhiều**. Tích các ô; **Chọn tất cả** chỉ chọn các mục đang hiển thị. Quay lại hoặc nút X bỏ chế độ chọn trước khi lùi thư mục. Bàn phím tự ẩn khi bắt đầu chọn/mở mục.
4. Với các tệp đã chọn, nhấn tải, chọn **một thư mục Android** rồi cho phép truy cập thư mục đó. App truyền lần lượt trực tiếp vào nơi lưu, không tạo đầy đủ bản đệm trong cache. Tên trùng được thêm `(1)`, `(2)`; tệp đã có được giữ. Có nút **Hủy truyền tệp**. Để lấy các tệp trong một thư mục, mở thư mục rồi chọn các tệp đó.
5. Nhấn xóa để xem danh sách và xác nhận. Nếu có thư mục, xác nhận bao gồm dữ liệu bên trong. Xóa qua mạng có thể dừng giữa chừng; app báo số mục hoàn tất và làm mới danh sách.

| Tìm không dấu | Xác nhận xóa thư mục có dữ liệu |
|---|---|
| ![Tìm theo tên trên Samsung](images/search.png) | ![Xóa thư mục mẫu](images/delete-folder.png) |

## Kiểm thử trên Samsung thật

Chỉ dùng thư mục/tệp mẫu riêng trên NAS và trong Download của Samsung. Không mở giả lập trong đợt này.

Samsung đã cài 2.4.19 và hoàn tất các lượt thử bên dưới. Gói đóng gói cuối có thêm chặn trường hợp nơi lưu trả lại URI thư mục cha; chưa cài đè gói này vì ADB không dây đã ngắt khi máy khóa. Hash của bản đã thử, bản đã cài và gói phát hành được ghi riêng trong validation.json.

| Kiểm tra | Kết quả |
|---|---|
| Cài đè | My Nas 2.4.19, code 2028, giữ thiết lập và thông tin đăng nhập |
| Kết nối | Mở được DANGKHOA qua Tailscale tích hợp |
| Tìm và lọc | `huong` chỉ hiện tệp tên có dấu phù hợp; lọc Tài liệu ẩn thư mục và tệp không thuộc loại |
| Chọn nhiều | Chọn đúng hai tệp đang được lọc |
| Tải nhiều | Một lần chọn thư mục; SHA-256 của hai tệp tải về khớp nguồn |
| Trùng tên | Tệp có sẵn 42 byte giữ nguyên; bản tải mới nhận tên có `(1)` |
| Xóa thư mục | Xác nhận xóa thư mục chứa `mau.txt`; kiểm tra qua SSH cả thư mục và tệp con đã mất |
| Xóa nhiều | Chọn hai tệp mẫu, xác nhận, cả hai được xóa |
| Quyền SMB | Fixture ban đầu thuộc root nên bị từ chối đúng và báo tiếng Việt; chỉ đổi chủ của thư mục mẫu sang nas rồi thử lại |
| Dọn dữ liệu | Đã dọn đúng dữ liệu mẫu trên NAS/điện thoại; trả tắt màn hình về 5 phút theo thiết lập trước lượt thử |

![Xác nhận xóa nhiều tệp mẫu](images/delete-multiple.png)

Các ảnh chỉ chứa dữ liệu mẫu. Các lượt truyền/xóa được thử trước phần chỉnh tự ẩn bàn phím cuối cùng; phần chỉnh đó chạy lại 14 kiểm tra giao diện/điều hướng. Hash APK chốt nằm trong validation.json.

## Kiểm tra mã và gói phát hành

- 67 kiểm tra Flutter đạt; sau chỉnh bàn phím, 14 kiểm tra liên quan đạt lại. Bao gồm tìm/lọc, chọn đúng các mục đang hiện, retry đúng một lần, không retry sai mật khẩu, hủy, hạn chờ, Quay lại và giữ vị trí cuộn.
- Toàn bộ kiểm tra Go đạt, gồm nhận lỗi SMB bị bọc, ưu tiên hủy, chặn xóa gốc/vượt thư mục và các hồi quy truyền dữ liệu.
- 18 kiểm tra Android JVM đạt, gồm tên đích trùng không phân biệt hoa/thường, đuôi tệp, Unicode và từ chối tên dạng đường dẫn.
- `flutter analyze --no-pub lib test`: không vấn đề. Hai APK arm64-v8a và x86_64 được dựng từ mã nguồn; Samsung dùng arm64-v8a.

[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) · [Hướng dẫn Android](../../software/android/README.md).
