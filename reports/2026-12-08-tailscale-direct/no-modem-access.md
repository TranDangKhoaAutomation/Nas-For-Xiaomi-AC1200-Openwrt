# Tăng tốc khi không có quyền quản trị modem

**Sáng 08/12/2026, GMT+7:** người dùng xác nhận **không có quyền đăng nhập quản trị modem** phía trước TP-Link. Không tiếp tục thử đăng nhập hoặc thay đổi modem. Hai đầu hiện vẫn báo UDP hoạt động, `MappingVariesByDestIP=True`, chưa dùng được IPv6; chưa có đường direct.

## Điều có thể làm mà không cần quản trị modem

[Tailscale phân loại kết nối](https://tailscale.com/docs/reference/connection-types) theo điều kiện NAT và khả năng truyền UDP. Không có nút trong My Nas có thể làm cổng phía ngoài trở nên truy cập được khi cả hai mạng hiện tại đều cản kết nối trực tiếp.

Các hướng còn lại:

1. **Thử một mạng khác ở đầu máy tính/điện thoại**, chẳng hạn Wi-Fi khác hoặc hotspot 4G/5G. Cần đo lại NAT rồi thử direct; mạng di động cũng có thể dùng CGNAT/hard NAT nên chưa bảo đảm kết quả. Không cần đổi mạng của NAS để thực hiện phép thử này.
2. **Nhờ người quản trị modem** xem WAN và cấu hình chuyển tiếp UDP nếu họ cho phép. [Chuỗi chuyển tiếp dự kiến](README.md) đã được chuẩn bị; chưa áp dụng trên modem.
3. **Dùng Tailscale Peer Relay trên một máy chủ có cổng UDP truy cập được từ cả hai đầu**, nếu có máy chủ phù hợp. Đây vẫn là relay, không phải direct. [Tài liệu Peer Relay](https://tailscale.com/docs/features/peer-relay) yêu cầu thiết bị hỗ trợ, Tailscale từ 1.86, băng thông phù hợp, cổng UDP truy cập được và quyền Owner/Admin/Network admin để đặt chính sách. Chưa có peer relay được cấu hình trong tailnet hiện tại; không tạo hoặc mua máy chủ trong lượt này. Chưa có benchmark peer relay nên không cam kết mức tăng tốc.

Đã hỏi người dùng có mạng khác để thử ở đầu máy tính hay không. Đây là thông tin đang cần để tiếp tục thử direct mà không sửa modem.

## So sánh relay công cộng Hong Kong và Singapore

Đã thử một phương án miễn phí khác: tạm chọn relay Singapore trên **cả Windows và NAS**, xác nhận home relay là `sin` trước/sau phép đo. Có bộ tự hoàn tác độc lập ở hai đầu, thời hạn 180 giây; lệnh thử chỉ có hiệu lực trong runtime.

Mỗi khu vực truyền tệp mẫu **4 MiB** bằng Windows `CopyFileW` tới từng share rồi đọc về, đối chiếu SHA-256. Cùng máy, đường SMB `\\openwrt`, giới hạn KSMBD 256 KiB và cách đo; chỉ một cặp cho mỗi share/khu vực nên chưa phải phép đo thống kê dài hạn.

| Phép đo | Hong Kong, 06:53–06:54 | Singapore, 07:03–07:04 |
|---|---:|---:|
| DANGKHOA — gửi lên | 4,5812 giây | 7,9852 giây |
| DANGKHOA — đọc về | 4,5075 giây | 7,1025 giây |
| BITLOCKER — gửi lên | 4,8997 giây | 7,8527 giây |
| BITLOCKER — đọc về | 5,1772 giây | 5,5513 giây |
| Liệt kê đầu lượt, 421 mục | 0,4994 giây | 0,9477 giây |
| SHA-256 | 2/2 cặp khớp | 2/2 cặp khớp |
| Kiểm tra TCP 445 | 10/10 đạt | 15/15 đạt |

**Singapore chậm hơn trong lượt thử.** Không giữ lựa chọn này. Đã xóa lựa chọn cưỡng bức trên cả hai đầu, yêu cầu dò lại và xác nhận chế độ tự chọn quay về `hkg`; direct vẫn chưa có. Dữ liệu mẫu đã dọn, không có lỗi truyền trong các cặp đo.

Không suy diễn kết quả thành mọi relay khác đều chậm, hoặc relay là giới hạn duy nhất của router. Chưa có dữ liệu direct/peer relay để tách tác động mạng và khả năng xử lý của NAS.

## Trạng thái sau thử

- Cùng boot ID sau phép thử AES phần mềm; uptime ghi nhận khoảng **23 giờ 20 phút**.
- DANGKHOA và BITLOCKER đều RW; KSMBD vẫn đọc/ghi 256 KiB, transaction 1 MiB.
- Không có marker tự hoàn tác DERP còn hoạt động trên NAS. Hai đầu đã trả về tự chọn, không cài cơ chế ép Singapore lúc khởi động.
- `wan.accept_local=0`; không thấy lỗi storage trong phần log kiểm tra. Không restart router, SMB hoặc Tailscale trong lượt so sánh này.

Bằng chứng: [Hong Kong](hong-kong.json), [Singapore](singapore.json), [chọn khu vực và hoàn tác](relay-comparison.json). Các tệp không chứa mật khẩu, IP công cộng hoặc khóa VPN/BitLocker.
