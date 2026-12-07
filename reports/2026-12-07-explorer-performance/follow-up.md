# Kiểm tra lại sau gần 12 giờ

Ngày **07/12/2026, khoảng 19:40–19:43 GMT+7**, kiểm tra lại theo yêu cầu tốc độ khi dùng lần sau.

**Cập nhật sau đó:** đã xác minh Windows đăng nhập qua `openwrt`, trỏ đúng NAS; thử lại, phát hiện lỗi gửi SMB và điều chỉnh kích thước I/O. [Kết quả các lượt kiểm thử tiếp theo](repeat-verification.md) thay thế trạng thái chờ đăng nhập dưới đây đối với đường truy cập qua tên máy. Địa chỉ IP vẫn có kết quả xác thực khác.

## Cấu hình Windows

Các giá trị tối ưu vẫn được giữ: bandwidth throttling tắt, cache file 4096 mục, cache thư mục 128 mục và tối đa 262144 byte/mục. DirectoryCacheLifetime vẫn 10 giây; Large MTU và multichannel vẫn bật. Bản sao cấu hình gốc còn trong `%LOCALAPPDATA%\MyNas\ExplorerSMB\before.json`.

## Kết nối và ổ đĩa NAS

- Router vẫn cùng boot ID với phép thử buổi sáng, uptime khoảng **11 giờ 53 phút**; không có reboot xen giữa hai thời điểm quan sát.
- DANGKHOA và BITLOCKER đều `ntfs3 rw`. Không thấy lỗi I/O, NTFS dirty hoặc USB reset/disconnect trong phần dmesg kiểm tra. EIP93 vẫn không nạp; RAM khả dụng khoảng 116 MiB.
- Ba ping Tailscale về NAS qua DERP Hong Kong là **76 / 67 / 56 ms**, chưa thiết lập đường trực tiếp. PC netcheck báo UDP hoạt động, mapping thay đổi theo đích; NAS WAN vẫn 100 Mbps.
- Hai share cho phép ghi, không guest; tài khoản `nas` vẫn có trong cơ sở dữ liệu người dùng SMB và danh sách được phép của hai share.

## Đăng nhập lại SMB

Windows hiện không có phiên SMB tới NAS đang mở. Windows Credential Manager có lưu tài khoản `nas` cho NAS, nhưng thử mở thư mục mẫu bằng API tệp nhận **WinError 1326**. Một lần thử kết nối IPC$ bằng chính thông tin đăng nhập đã lưu cũng trả mã 1326. Mật khẩu chỉ được dùng trong bộ nhớ, không xuất ra màn hình hoặc ghi vào báo cáo.

Đây là lỗi xác thực SMB; cổng mạng vẫn trả lời và filesystem đang đọc/ghi. Chưa đủ bằng chứng xác định mật khẩu đã thay đổi, thông tin đã lưu lỗi thời hoặc nguyên nhân xác thực khác. Không tự đặt lại mật khẩu NAS, xóa thông tin đã lưu hoặc đổi chính sách bảo mật.

Đã yêu cầu người dùng mở `\\100.114.53.95\DANGKHOA` trong File Explorer, đăng nhập bằng tài khoản `nas` và mật khẩu SMB hiện tại, chọn nhớ thông tin đăng nhập. Không yêu cầu gửi mật khẩu vào chat.

## Phạm vi chưa xác minh

Phép thử ba vòng truyền 4 MiB trên từng share, so hash và liệt kê lại thư mục sau khi chờ hết thời gian cache **chưa chạy được qua bước đăng nhập**. Lần thử dừng trước khi tạo thư mục hoặc ghi dữ liệu trên NAS; dữ liệu mẫu cục bộ đã dọn. Không được coi kết quả này là phép thử tốc độ đạt hoặc xác nhận tự đăng nhập lại thành công.

Kết quả [buổi sáng](README.md) vẫn là dữ liệu tốc độ gần nhất đã xác minh. Cấu hình cache có thể giữ qua các lần dùng, nhưng không bảo đảm băng thông luôn cố định khi đường Tailscale còn relay. Cần hoàn tất đăng nhập lại rồi đo nhiều lượt; chưa khởi động lại hoặc ngắt kết nối SMB đang được sử dụng để ép thử.
