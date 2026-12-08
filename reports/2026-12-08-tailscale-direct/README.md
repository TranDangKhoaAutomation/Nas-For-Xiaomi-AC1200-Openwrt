# Thử kết nối Tailscale trực tiếp

Ngày **08/12/2026, từ khoảng 00:18 GMT+7**. **Chưa thiết lập được kết nối trực tiếp**. Đã thử ánh xạ UDP 41641 trên TP-Link phía trước NAS và yêu cầu Tailscale dò lại; 15 ping vẫn qua DERP Hong Kong. Phần cần tiếp tục là modem/router nằm trước TP-Link, hiện yêu cầu đăng nhập quản trị.

**Cập nhật sáng 08/12:** người dùng không có quyền quản trị modem. [Đã kiểm tra hướng không cần quyền modem và so sánh Hong Kong/Singapore](no-modem-access.md); Singapore chậm hơn, cả hai đầu đã trả về tự chọn Hong Kong. Cần mạng khác ở đầu khách để thử direct, hoặc một phương án hạ tầng khác được người dùng lựa chọn.

## Kết quả kiểm tra hai đầu

| Thành phần | Windows | NAS OpenWrt |
|---|---|---|
| Tailscale | 1.106.3 | 1.104.1 |
| UDP qua netcheck | Có | Có |
| MappingVariesByDestIP | True | True |
| IPv6 sử dụng được | Không | Không |
| Port mapping được netcheck phát hiện | Không | UPnP |

NAS đang nghe UDP 41641; firewall WAN có luật cho phép cổng này. Windows có các luật Tailscale inbound đang bật và cho phép. Đây không phải phép xác nhận mọi loại UDP đều được mạng phía trước cho qua.

Hai đầu có biểu hiện hard NAT. Theo [Tailscale về loại kết nối](https://tailscale.com/docs/reference/connection-types), cả hai đầu ở sau hard NAT không thể thiết lập direct bằng cơ chế xuyên NAT thông thường; cần làm cho ít nhất một đầu có cổng UDP dự đoán được và truy cập được từ Internet. [Tài liệu xử lý hard NAT](https://tailscale.com/docs/reference/troubleshooting/network-configuration/hard-nat-issues) cũng ưu tiên loại bỏ lớp hard NAT thay vì chỉnh bộ đệm để xử lý relay.

## Chuỗi NAT đã xác minh ở phía NAS

- NAS: WAN `192.168.0.100`, gateway `192.168.0.1`.
- TP-Link TL-WR840N: UPnP trả WAN **`192.168.1.3`**, vẫn là địa chỉ riêng. Còn lớp NAT phía trước TP-Link.
- Đã tiếp cận giao diện phía trước tại **`192.168.1.1` qua WAN**, nhận HTTP **401** với trang có tiêu đề **Login**. Chưa xác định được WAN của thiết bị này là IP công cộng hay CGNAT.

NAS cũng có LAN `192.168.1.1/24`, trùng dải với phía trước TP-Link. Để chẩn đoán giao diện upstream, đã dùng một công cụ HTTP/SSDP chạy một lần, bind socket vào WAN; tạm cho phép nhận nguồn IP trùng local trên riêng WAN rồi khôi phục. Không đổi địa chỉ LAN, WAN hoặc tuyến mặc định.

Truy vấn SSDP tới TP-Link nhận được mô tả thiết bị. Phía thiết bị `192.168.1.1` không trả lời các truy vấn SSDP/NAT-PMP đã thử; các URL mô tả IGD thường gặp ở cổng 1900, 49152 và 5000 timeout. Điều này **không chứng minh thiết bị hoàn toàn không hỗ trợ UPnP**; có thể tính năng bị tắt, dùng địa chỉ/cổng khác hoặc bị chặn.

## Phép thử ánh xạ UDP

1. `GetSpecificPortMappingEntry` trên TP-Link xác nhận chưa có UDP 41641, lỗi UPnP 714.
2. Tạo ánh xạ có lease **600 giây**: `41641/UDP → 192.168.0.100:41641`, mô tả riêng `MyNas-Tailscale-20261208-test`.
3. Đọc lại xác nhận đúng client, cổng, trạng thái và lease. Không ghi đè ánh xạ của thiết bị khác.
4. Chạy `tailscale debug restun` trên NAS và 15 lần `tailscale ping` từ Windows.
5. Cả 15 ping vẫn **DERP(hkg), 55–60 ms**, không có endpoint direct trong trạng thái peer.
6. Gỡ đúng ánh xạ thử; đọc lại xác nhận UPnP 714, trở về trạng thái không có ánh xạ này.

Do đường truyền chưa đổi sang direct, không chạy lại benchmark tệp để tuyên bố tăng tốc. [Kết quả SMB trước đó](../2026-12-07-explorer-performance/repeat-verification.md) vẫn là phép đo tốc độ gần nhất.

## Cấu hình cần hoàn thiện sau khi đăng nhập modem

Trước hết cần đọc **WAN IPv4 của modem** và đối chiếu đường ra Internet. Không được kết luận hiện có CGNAT chỉ từ WAN riêng của TP-Link.

Nếu modem có WAN IPv4 công cộng và cho phép nhận UDP, cấu hình dự kiến là:

```mermaid
flowchart LR
    I[Internet] --> M[Modem phía trước]
    M -->|"UDP 41641 tới 192.168.1.3"| T[TP-Link]
    T -->|"UDP 41641 tới 192.168.0.100"| N[NAS / Tailscale]
```

Đây là **cấu hình dự kiến**, chưa có rule modem được áp dụng:

| Thiết bị | Cổng ngoài | Đích bên trong |
|---|---|---|
| Modem phía trước | UDP 41641 | `192.168.1.3:41641` — WAN của TP-Link |
| TP-Link | UDP 41641 | `192.168.0.100:41641` — WAN của NAS |

Cần cố định/đặt DHCP reservation cho các IP đích để ánh xạ không trỏ nhầm sau khi cấp địa chỉ lại. Sau đó dò lại Tailscale, xác nhận `direct` bằng ping/trạng thái peer, rồi mới đo SMB và kiểm tra hash. Chỉ chuyển tiếp cổng Tailscale; kế hoạch này không chuyển tiếp SMB 445 ra Internet.

Nếu WAN modem vẫn nằm sau NAT của nhà mạng, một rule trên modem có thể chưa đủ. Khi đó cần xử lý phía nhà mạng để có đường nhận kết nối phù hợp, hoặc xem khả năng IPv6 ở cả hai đầu. Không tự mua dịch vụ, đổi bridge/AP hoặc thay cấu hình WAN khi chưa kiểm tra trạng thái modem.

Trong lượt chẩn đoán đầu ngày đã hỏi quyền quản trị modem; **người dùng sau đó xác nhận không có quyền**. Chưa đăng nhập hoặc thay cấu hình modem. Các lựa chọn và phép thử tiếp theo được ghi trong [báo cáo cập nhật](no-modem-access.md).

## Trạng thái và hoàn tác cuối lượt

- Ánh xạ UPnP thử đã gỡ, xác nhận lại không còn entry UDP 41641 đó.
- `wan.accept_local` và `all.accept_local` đều bằng **0** như trước thử; các thiết lập chẩn đoán tạm đã khôi phục.
- Công cụ chẩn đoán riêng trong `/tmp` đã xóa sau khi kiểm tra hash đúng tệp đã tải lên.
- NAS vẫn cùng phiên khởi động từ ngày 07/12; cả DANGKHOA và BITLOCKER RW. Cấu hình KSMBD 256 KiB đọc/ghi, transaction 1 MiB giữ nguyên. Không thấy lỗi storage mới trong phần log kiểm tra.
- Tailscale còn online qua relay; không restart router, Tailscale hoặc SMB trong lượt này.

[Bằng chứng đã loại bỏ thông tin nhạy cảm](verification.json). Không xuất IP công cộng, mật khẩu, khóa VPN/BitLocker, cookie hoặc mô tả thiết bị đầy đủ vào repo.
