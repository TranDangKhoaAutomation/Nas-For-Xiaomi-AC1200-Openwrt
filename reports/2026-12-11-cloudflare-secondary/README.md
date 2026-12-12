# Cloudflare làm đường phụ: đo trên NAS thật

Ngày 11/12/2026, khoảng 23:43–23:50 giờ Việt Nam/Thái Lan. Đã thử Cloudflare Quick Tunnel trực tiếp trên router Xiaomi MT7621, không dùng máy Windows làm máy chủ trung gian. Tailscale, Samba, LuCI và kernel giữ nguyên; không reboot router.

## Kết quả

Mỗi cấu hình có ba lần tải xuống và ba lần tải lên qua mỗi đường; thứ tự Tailscale/Cloudflare xen kẽ. Bảng là trung vị, đơn vị MiB/s (1 MiB = 1.048.576 byte).

| Cấu hình thử | Tailscale tải xuống | Cloudflare tải xuống | Tailscale tải lên | Cloudflare tải lên |
|---|---:|---:|---:|---:|
| HTTP/2, nhóm benchmark giới hạn 1 CPU-equivalent | 0,9507 | 0,8007 | 0,7943 | 0,5580 |
| QUIC, nhóm benchmark giới hạn 2 CPU-equivalent | 0,9378 | 0,7944 | 0,8381 | 0,6625 |

Ở cấu hình QUIC, Cloudflare tải xuống thấp hơn khoảng 15%, tải lên thấp hơn khoảng 21% so với Tailscale cùng đợt. HTTP/2 cũng thấp hơn. Chưa có bằng chứng đổi đường chính sang Cloudflare sẽ tăng tốc NAS này trong điều kiện đo. Cả hai đường đi qua Hong Kong: Tailscale DERP hkg, Cloudflare connector hkg09 và phản hồi edge HKG. Không suy ra Cloudflare luôn chậm hơn ở mọi mạng hoặc thời điểm.

## Đo cái gì

Cùng máy khách Windows, cùng HTTP origin riêng trên router, cùng tệp video tổng hợp 6.729.087 byte (khoảng 6,42 MiB). GET đọc đúng tệp mẫu; POST gửi cùng bytes và router băm SHA-256 rồi bỏ dữ liệu, không ghi dữ liệu upload lên ổ. Cả 24 phép truyền đều khớp SHA-256. Có một lượt warmup trước mỗi nhóm. Client dùng `Accept-Encoding: identity`; origin gửi `Cache-Control: no-store`; Cloudflare trả `CF-Cache-Status: DYNAMIC`, không phải CDN cache HIT.

Đây là đo đường truyền ứng dụng HTTP/HTTPS, **không phải so tốc độ SMB với Cloudflare hoặc benchmark ghi ổ NAS**. Tải lên không có fsync/ghi NTFS; tốc độ sao lưu thật có thể thấp hơn. Tailscale daemon nằm ngoài nhóm tài nguyên, còn cloudflared, server HTTP và CGI hash nằm trong nhóm; vì vậy CPU không được phân bổ hoàn toàn đối xứng. Cấu hình QUIC đổi cả giao thức lẫn trần CPU, không thể quy phần chênh lệch chỉ cho QUIC. HTTP/2 bị throttle đáng kể; QUIC bị throttle 5/1.075 kỳ, khoảng 0,10 giây tổng, nên phép thử QUIC ít bị trần CPU chi phối hơn. Đo nhỏ, một thời điểm, không phải cam kết tốc độ lâu dài.

QUIC duy trì phản hồi HEAD qua Tailscale khoảng 0,109–0,140 giây trước các phép truyền. Không thấy đường quản trị/NAS gián đoạn trong lượt thử; không có kiểm chứng riêng cho mọi thiết bị khác trên mạng.

## Cách giữ NAS ổn định

- Chạy cloudflared 2026.12.0 từ kho OpenWrt chính thức, xác thực qua chỉ mục có chữ ký và khóa OpenWrt 25.12 đã có trên router. APK riêng không có chữ ký độc lập nên giải nén trực tiếp bị từ chối; thay bằng `apk add` từ kho đã xác thực vào root sandbox riêng, không bỏ kiểm tra tin cậy. Không cài vào cơ sở gói hệ thống, không chạy hook hay service install.
- Dịch vụ thử nghe riêng trên loopback và IP Tailscale cổng 18089, không nghe wildcard/WAN. Mật khẩu ngẫu nhiên áp dụng toàn bộ origin; xác nhận thiếu mật khẩu trả 401 ở cả hai đường. Chỉ có hai CGI cố định với dữ liệu mẫu, POST chỉ chấp nhận đúng kích thước. Không đưa SMB, LuCI, thông tin tài khoản hoặc thư mục người dùng ra Internet.
- Rule firewall tạm chỉ cho IP Tailscale của máy đo vào cổng 18089. Không sửa UCI/firewall config và không reload firewall. Rule được xóa đúng handle sau thử.
- Nhóm tiến trình thử có `memory.max=28 MiB`, `memory.high=24 MiB`, không swap, GOMEMLIMIT 16 MiB, một HA connection, priority 19. QUIC giới hạn 2 CPU-equivalent trên 4 logical CPU, cpu.weight 20. Supervisor nằm ngoài nhóm, kiểm tra mỗi giây, dừng nếu MemAvailable dưới 48 MiB; TTL 15 phút, không tự chạy lại nếu OOM.
- Peak RAM nhóm HTTP/2 20,07 MiB; QUIC 20,76 MiB. MemAvailable thấp nhất 70,59 MiB và 73,77 MiB tương ứng. Không chạm memory.high/max, không OOM.

Các lượt chuẩn bị đầu dừng an toàn vì thiếu tiện ích, cú pháp shell hoặc DNS/cổng đo chưa sẵn sàng; chưa truyền dữ liệu benchmark. Chỉ hai nhóm hoàn tất trong bảng được dùng để so tốc độ.

## Trạng thái sau thử

Đã dừng cloudflared và server đo, đóng cổng 18089/18090, xóa rule tạm, cgroup, bind mount, sandbox và helper mới tạo. Không cài daemon tự khởi động. Tailscaled PID 2779 và uhttpd gốc PID 2139 giữ nguyên; uptime tăng liên tục. Cả DANGKHOA và BITLOCKER vẫn rw, thử ghi 4 KiB vào thư mục mẫu riêng, fsync và băm khớp; các mẫu kiểm tra đó đã dọn. Bộ lọc dmesg không có lỗi I/O, BUG/Oops hoặc OOM. RAM khả dụng sau kiểm tra 86.336 KiB.

Lịch đồng bộ IOT trên Windows đã được bật lại chu kỳ hai phút sau khi từng tạm tắt ở bước chuẩn bị cập nhật trước đó; đã thấy tác vụ tự quét lại. Tại lúc hoàn tất phép đo, Windows vẫn chạy 1.6.10; việc cài 1.6.11 tiếp tục riêng ngày 12/12/2026.

Quick Tunnel là địa chỉ thử tạm; hiện đã đóng. Người dùng xác nhận có tên miền trên Cloudflare. Đường phụ với hostname cố định chưa được cấu hình. Ngày 12/12/2026 người dùng quyết định giữ Tailscale và không triển khai Cloudflare. Tên miền cố định giúp truy cập, không tự làm tăng tốc.

## Bằng chứng

- [12 lượt HTTP/2](results-http2.json)
- [12 lượt QUIC](results-quic.json)
- [Kiểm tra sau thử và dọn tài nguyên](postflight-and-cleanup.txt)
- [Khóa nguồn OpenWrt đã đối chiếu](key-verification.json)
- [Cài xác thực vào sandbox riêng](verified-sandbox.txt)

[Tài liệu Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) · [Cách kết nối Tailscale](https://tailscale.com/docs/reference/connection-types).
