# Kiểm thử router ngày 28/11/2026

**Đã truy cập lại được router qua LAN và Tailscale.** Kiểm tra bằng khóa SSH đã ghim xác nhận đúng Xiaomi Mi Router 3G, OpenWrt 25.12.6, kernel 6.12.112. Máy Windows có IP LAN 192.168.1.179, gateway 192.168.1.1.

Router đã hoạt động như vậy khi bắt đầu lượt kiểm tra, uptime khoảng 14 ngày. Không chạy công cụ repair, không restart Tailscale hoặc reboot router. Chưa xác định được thao tác nào trước lượt kiểm tra này đã khôi phục kết nối; không suy ra nguyên nhân sự cố tháng 10 đã được chứng minh hoàn toàn.

## Kết quả kết nối

| Kiểm tra | LAN 192.168.1.1 | Tailscale 100.114.53.95 |
|---|---|---|
| SSH bằng khóa host đã lưu | Đạt, đọc được thông tin hệ thống | Đạt, thực thi được lệnh uptime |
| TCP 22 / 80 / 445 | Cả ba mở | Cả ba mở |
| Web LuCI | Nhận trang đăng nhập tiếng Việt | Nhận trang đăng nhập; trang gốc HTTP 200 |
| Liệt kê SMB DANGKHOA từ Windows | Thành công | Thành công |
| Liệt kê SMB BITLOCKER từ Windows | Thành công, mẫu danh sách trống | Thành công, mẫu danh sách trống |

LuCI trả HTTP 403 với header `x-luci-login-required: yes` khi chưa đăng nhập, kèm biểu mẫu đăng nhập hợp lệ. Đây là yêu cầu xác thực, không phải firewall chặn hoặc dịch vụ web chết. Không kiểm tra màn hình quản trị sau đăng nhập trong lượt này.

Ping Tailscale trả khoảng 4 ms, kết nối trực tiếp qua endpoint LAN 192.168.1.1:41641. SSH tới IP Tailscale kiểm tra được ngăn xếp IP/dịch vụ, không chỉ ping daemon. Tuy nhiên, máy thử đang ở cùng LAN: **chưa kiểm chứng đường Internet từ 4G/5G hoặc mạng ngoài**, relay DERP, hay app Samsung trong lượt này.

Giao diện tailscale0 có đủ IPv4 100.114.53.95/32 và IPv6; bảng route 52 có đường tới các peer. uHTTPd, Dropbear và KSMBD đều running. `fw4 check` đạt.

## Ổ đĩa

| Phân vùng | Trạng thái thực tế |
|---|---|
| NTFS DANGKHOA, khoảng 831.5 GiB | /dev/sdb2 tại /mnt/dangkhoa, mount rw, SMB cấu hình đọc/ghi |
| BitLocker, khoảng 100 GiB | /dev/sdb3 vẫn được nhận dạng BitLocker; mapper đang mở, NTFS3 tại /mnt/bitlocker mount ro; SMB chỉ đọc |

Cấu hình auto mount của hai UUID đều enabled. BitLocker đã được mở sẵn khi kiểm tra; không yêu cầu/đọc mật khẩu hoặc khóa. Chưa reboot để xác minh lại luồng tự mở trong lượt này.

Nhật ký kernel có `volume is dirty and "force" flag is not set!` cho NTFS bên trong BitLocker, các lỗi Buffer I/O trên dm-0 và lỗi READ trên sdb sector 34 gần thời điểm kiểm tra. Vì vậy chỉ thực hiện đọc trạng thái/liệt kê SMB, **không kiểm thử tạo/xóa tệp, tốc độ ghi hoặc ép mount rw**. Danh sách SMB trống không chứng minh phân vùng không còn dữ liệu. Chưa kiểm tra toàn bộ nội dung hoặc khả năng đọc mọi tệp.

SMART mặc định chưa đọc được vì USB bridge không được smartctl tự nhận dạng; chưa có kết luận sức khỏe ổ. Cần kiểm tra cáp/nguồn/USB, sao lưu dữ liệu đọc được và kiểm tra NTFS bằng Windows trước khi cho phép ghi BitLocker. Không format hoặc gỡ mã hóa để xử lý lỗi này.

## Kiểm thử mã nguồn hiện có

- 4 kiểm thử gói cài đạt, bao gồm bỏ qua start khi tiến trình Tailscale đang chạy.
- 6 kiểm thử công cụ repair đạt, bao gồm chặn chạy qua SSH Tailscale và chờ tiến trình cũ thoát trước start.
- Không chạy lại installer hay đổi cấu hình dịch vụ đang hoạt động. Init script Tailscale trên router vẫn là script OpenWrt có cleanup trong start; bản chặn trong bộ cài không thay thế init script hệ thống.

Kết nối quản trị/SMB hiện đã dùng được trên mạng thử. Phần còn lại là xử lý NTFS dirty và lỗi I/O, kiểm thử ghi sau sửa ổ, rồi kiểm tra truy cập từ một mạng ngoài LAN.
