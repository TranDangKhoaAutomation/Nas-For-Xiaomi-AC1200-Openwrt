# My Nas 2.4.22 — thông báo nổi và xóa sau xem trước

04/12/2026 · © Trần Đăng Khoa.

Đã cài đè **2.4.22, code 2031** lên Samsung A15, giữ dữ liệu và thông tin đăng nhập cũ. Tailscale tích hợp và kết nối NAS hoạt động.

## Thông báo nổi

Bỏ dải lỗi đỏ chiếm chiều cao màn hình. Phản hồi hiện bằng SnackBar Material nổi phía trên thanh điều hướng: tối đa hai dòng, nút đóng và **Chi tiết** để đọc đầy đủ trong hộp thoại cuộn. Thông báo tự ẩn sau 5 giây; lỗi sau 10 giây. Khi bật hỗ trợ đọc màn hình, thông báo được giữ để người dùng thao tác. Bố cục thư mục không bị đẩy xuống.

Áp dụng cho lỗi ở Tệp, Kết nối, Sao lưu và phản hồi trong trình phát. Các thông báo thành công cũng dùng dạng nổi. Trạng thái tác vụ sao lưu và lỗi tải nội dung trong trình xem vẫn nằm tại vị trí nội dung tương ứng để không để trống màn hình.

Ảnh dưới được chụp từ luồng thật của app trong Flutter widget test, dùng dữ liệu và lỗi mô phỏng. Không phải ảnh chụp Samsung hay dữ liệu cá nhân.

![Thông báo nổi, có nút Chi tiết](images/delete-in-use.png)

## Vì sao ảnh hoặc thư mục sao lưu có thể không xóa được

Lỗi đã quan sát là xung đột mở tệp SMB. Trong mã cũ, yêu cầu xem trước mở tệp bằng context của HTTP; khi người dùng đóng ảnh hoặc hủy tải, context có thể bị hủy trước `File.Close`. Thư viện go-smb2 1.1.0 tiếp tục dùng context đó để gửi CLOSE, nên handle trên NAS có thể bị giữ tới khi cả phiên SMB ngắt. Đây là một điểm gây giữ tệp trong app, không phải bằng chứng loại trừ ứng dụng khác cũng đang giữ tệp.

Bản này sửa:

- `File.Close` dùng context dọn dẹp độc lập, hạn chờ 5 giây. Giữ bản nguồn go-smb2 1.1.0 đã ghim, LICENSE và [mô tả bản vá](../../software/android/native/third_party/go-smb2/MYNAS-PATCH.md) trong repo để xây dựng lại đúng thư viện được dùng.
- Xóa/đổi tên thu hồi URL và hủy các yêu cầu xem trước thuộc đúng tệp hoặc cây thư mục đó, chờ đóng handle rồi mới thao tác. Luồng của tệp khác được giữ.
- Khóa theo đường dẫn giữa sao lưu và xóa/đổi tên bảo vệ tệp đang gửi, tệp tạm và bố cục sao lưu cũ. Nếu đang ghi trúng mục đó, app hướng dẫn chờ hoặc vào **Sao lưu → Dừng**. Không đổi quyền SMB, ép ghi ổ chỉ đọc hoặc cưỡng chế đóng tệp của thiết bị khác.

Ảnh sao lưu đã hoàn tất vẫn có thể xóa bằng tài khoản có quyền. Nếu tự sao lưu đang bật, thư mục đích có thể được tạo lại khi có ảnh/video mới; muốn dừng việc đó, tắt sao lưu hoặc đổi nơi lưu. Xóa bản sao trên NAS không xóa ảnh gốc trên điện thoại.

## Kiểm thử và bằng chứng trên Samsung

- **101 kiểm tra Flutter đạt**, gồm thông báo nổi không làm thay đổi kích thước nội dung, hai dòng, đọc đầy đủ bằng Chi tiết, đóng/tự ẩn; các hồi quy tệp, sao lưu, trình xem và video.
- **20 kiểm tra Android JVM đạt**; AAR arm64/amd64 được xây dựng lại từ nguồn có bản vá.
- Bộ kiểm tra Go đạt. Có kiểm tra xóa chỉ hủy đúng yêu cầu xem trước và chờ đóng xong; khóa sao lưu/xóa chỉ chặn đường dẫn giao nhau, không chặn tệp hoặc NAS/chia sẻ khác.
- Phân tích Flutter: không có vấn đề. APK arm64 và x86_64 được đóng gói, mã SHA-256 trong validation.json/distribution/release.json.
- **Đã kiểm thử trên Samsung thật qua Tailscale**, sau khi kết nối lại ADB bằng địa chỉ gỡ lỗi mới. Không dùng giả lập.

| Thao tác trên máy thật | Kết quả |
|---|---|
| Tạo thư mục mẫu trùng tên | Thông báo nổi hai dòng, không có dải đỏ đẩy nội dung |
| Nhấn Chi tiết rồi đóng | Hộp thoại hiển thị đầy đủ nguyên nhân và hướng xử lý |
| Không tương tác với thông báo lỗi | Tự ẩn sau thời gian chờ 10 giây; kiểm tra lại sau 11 giây |
| Mở ảnh mẫu 8.457.749 byte, quay lại rồi xóa | Thành công; xác minh qua SSH ảnh đã mất trên NAS |
| Mở ảnh trong cây Legacy/2026/12, quay lại rồi xóa Legacy | Thành công; xác minh qua SSH cả cây thư mục đã mất |
| Nhật ký tiến trình hiện tại | Không phát hiện dấu hiệu crash trong crash buffer |
| Dọn dữ liệu và kết thúc | Dọn đúng fixture có marker; trở về thư mục chia sẻ gốc; trả tắt màn hình về 300.000 ms (5 phút) như trước khi thử |

Các ảnh dưới là ảnh chụp Samsung thật, chỉ chứa thư mục/tệp mẫu dùng cho lượt thử này. Không thử xóa lại thư mục sao lưu cá nhân để tái hiện lỗi. Khóa đường dẫn khi đang có lượt sao lưu ghi được kiểm tra bằng kiểm thử Go; không gây tranh chấp trên dữ liệu đang sao lưu thật.

![Thông báo nổi trên Samsung, hiển thị phía trên bàn phím khi ô tìm còn được chọn](images/samsung-floating-notice.png)

![Đọc đầy đủ bằng Chi tiết](images/samsung-notice-details.png)

![Sau khi xóa ảnh và cây thư mục mẫu, chỉ còn thư mục trống cùng tệp marker trước khi dọn](images/samsung-backup-deleted.png)

Kết quả xác minh các thao tác trên dữ liệu mẫu của 2.4.22; không khẳng định ứng dụng có thể cưỡng chế xóa tệp đang bị giữ bởi thiết bị khác, bỏ qua quyền SMB hoặc ghi vào ổ chỉ đọc.


[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) · [Hướng dẫn](../../software/android/README.md)
