# My Nas 2.4.23 — dọn phiên SMB sau sao lưu

Ngày kiểm tra: 04/12/2026. © Trần Đăng Khoa.

## Sự cố và bằng chứng

Samsung không xóa hết thư mục sao lưu; thông báo gốc cho biết tệp đang được sử dụng. Hai phân vùng NAS vẫn được gắn **đọc/ghi**, tài khoản `nas` sở hữu tệp/thư mục. Đây không phải trường hợp BitLocker bị khóa hoặc thiếu quyền ghi.

Trên NAS ghi nhận **16 kết nối SMB ESTABLISHED từ nút Tailscale của Samsung**, dù lần kiểm tra giao diện khi đó cho thấy sao lưu đã dừng. Sau khi ngắt app và khởi động lại riêng dịch vụ SMB để giải phóng phiên cũ, người dùng xác nhận đã xóa được đúng mục từng bị lỗi. Không khởi động lại router hoặc tháo gắn ổ; người dùng tự thực hiện thao tác xóa dữ liệu cá nhân.

Việc giải phóng phiên khôi phục được thao tác xóa là bằng chứng cho vấn đề phiên/handle còn giữ trên máy chủ. Không có bản ghi trước sự cố để gán chắc chắn từng handle cũ cho một lần truyền cụ thể. Rà soát mã tìm thấy lỗi vòng đời phiên sao lưu: đường dừng và hết hạn chỉ hủy ngữ cảnh/đóng TCP, chưa gửi lệnh kết thúc phiên SMB; đường hết hạn còn giữ mục trong danh sách phiên.

## Thay đổi

- Dừng sao lưu và hết hạn phiên đều hủy I/O đang chạy, gửi **TREE_DISCONNECT**, thử **LOGOFF**, rồi mới đóng TCP.
- Dùng ngữ cảnh dọn dẹp mới, giới hạn chung **3 giây**, để ngữ cảnh truyền đã bị hủy không hủy luôn lệnh giải phóng phiên. Vẫn thử LOGOFF nếu TREE_DISCONNECT báo lỗi.
- Xóa phiên hết hạn khỏi danh sách; dọn đúng một lần khi nhiều lệnh dừng hoặc bộ theo dõi hết hạn chạy đồng thời.
- Giữ cách bảo vệ đường dẫn đang nhận sao lưu và đóng yêu cầu xem trước của 2.4.22. Không nới quyền SMB hay đổi chế độ đọc/ghi của ổ.

Mã chính: [backup.go](../../software/android/native/nasnet/backup.go), [session_cleanup.go](../../software/android/native/nasnet/session_cleanup.go).

## Kiểm thử tự động

| Kiểm tra | Kết quả |
|---|---|
| Bộ kiểm thử Go native | 29 bài đạt; kiểm tra tích hợp cần NAS riêng được bỏ qua khi không có fixture tương ứng |
| SMB thật dùng một lần, chỉ lắng nghe loopback | 20 lượt: 10 dừng chủ động, 10 hủy qua bộ theo dõi hết hạn; tất cả nhận phản hồi TREE_DISCONNECT và LOGOFF thành công, socket đóng, không giữ phiên trong danh sách |
| Ngữ cảnh truyền đã hủy | Lệnh dọn vẫn dùng ngữ cảnh còn hiệu lực, có hạn chờ |
| TREE_DISCONNECT lỗi | Vẫn thử LOGOFF trước khi đóng TCP |
| Dừng đồng thời 20 lần | Chỉ dọn một lần |
| `flutter analyze --no-pub lib test` | Không có vấn đề |
| APK release ARM64/x86-64 | Đóng gói thành công từ AAR mới |
| Kiểm tra gói phát hành trên Windows | 5 bài đạt, 4 bài dành cho Linux bỏ qua; migration chỉ mục sao lưu 2 bài đạt |

Máy chủ loopback và tài khoản ngẫu nhiên chỉ dùng cho kiểm thử giao thức; không phải thành phần cần chạy trên Windows để sử dụng My Nas. Thông tin đăng nhập thử không đưa vào Git.

Phân tích toàn cây bằng `flutter analyze --no-pub` còn báo 7 lỗi ở đầu vào sinh mã `packages/video_player_android/pigeons/messages.dart` do môi trường gói đó chưa có công cụ `pigeon`. Phạm vi mã ứng dụng `lib test` không có lỗi. Bản sửa không thay đổi mã giao diện hoặc đầu vào sinh mã này.

## Kiểm thử Samsung và NAS thật

Kết quả đo và ảnh được ghi sau khi cài My Nas **2.4.23**, versionCode **2032**, trên Samsung A15 SM-A155F. Xem [validation.json](validation.json) để biết số phiên từng lượt, thao tác xóa và trạng thái dọn dữ liệu thử.

| Thao tác trên máy thật | Kết quả |
|---|---|
| Tắt/bật sao lưu đang được người dùng bật sẵn | 3 lượt, mỗi lượt tắt còn 1 kết nối nền đã tồn tại trước chuỗi thử; bật trở lại 2. Không tăng dần. Kết thúc giữ bật, chờ ảnh mới |
| Kết nối/ngắt phiên duyệt tệp khi sao lưu vẫn bật | 6 lượt, cả sáu đều từ 3 về 2 kết nối; không tích tụ thêm |
| Mở ảnh mẫu 8.457.749 byte, quay lại rồi xóa | Đạt; kiểm tra SSH xác nhận tệp không còn |
| Xóa thư mục mẫu có ảnh trong ba cấp năm/tháng | Đạt; kiểm tra SSH xác nhận cả cây mẫu không còn |
| Dọn dữ liệu thử, trả thời gian tắt màn hình | Hoàn tất; về 300.000 ms như ban đầu |
| Nhật ký tiến trình Samsung đang chạy | Không có dấu hiệu crash trong phạm vi kiểm tra |

Số đo là kết nối TCP tới SMB, không phải số handle mở. Có một kết nối tồn tại trước chuỗi thử khi sao lưu đã tắt; kết luận dựa trên việc kết nối mới được giải phóng và không tăng qua các lượt, không khẳng định NAS hoàn toàn không còn kết nối cũ. Không khởi động lại dịch vụ SMB trong các lượt kiểm thử 2.4.23.

![Dữ liệu thử riêng trên Samsung](images/samsung-own-fixture.png)

![Kết quả xóa dữ liệu thử](images/samsung-delete-confirmed.png)

Các ảnh chỉ hiển thị dữ liệu thử riêng. Không công bố ảnh cá nhân, mật khẩu hoặc nhật ký xác thực. Chỉ xóa dữ liệu mẫu có tên và dấu sở hữu riêng trong quá trình kiểm thử tự động.

## Cập nhật và sử dụng

1. Cài đè [APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk). Dữ liệu và thiết lập được giữ lại.
2. Muốn xóa mục đang nhận dữ liệu, chờ gửi xong hoặc tắt **Sao lưu → Tự động sao lưu** trước; bật lại sau nếu cần tiếp tục sao lưu. Ngắt kết nối ở tab Kết nối chỉ ngắt phiên duyệt tệp, không tắt sao lưu nền.
3. Nếu mục đang mở trên máy khác, đóng ứng dụng đang dùng mục đó rồi thử lại. Xem **Chi tiết** nếu thao tác chưa hoàn tất.

Bản sửa giải quyết đường đóng phiên bị thiếu trong app. Khi điện thoại bị tắt cưỡng bức hoặc mất mạng hoàn toàn, app không thể bảo đảm lệnh LOGOFF tới được NAS; khóa do thiết bị khác giữ cũng cần được giải phóng từ thiết bị đó. Không tự khởi động lại SMB giữa các lượt sao lưu để tránh ngắt thao tác của người dùng khác.

## Xác minh phát hành

[Quy trình GitHub Actions](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/actions/runs/47320793103) hoàn tất thành công. [Bản phát hành 2026.12.04.5](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.04.5) có đủ 7 tệp; đã đối chiếu checksum công bố với APK/gói cài đã kiểm tra. Xem [publication.json](publication.json) để biết hash, dung lượng và phạm vi xác minh ZIP.
