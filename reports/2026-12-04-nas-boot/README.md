# Kiểm tra NAS khởi động lại — 04/12/2026

© Trần Đăng Khoa. Router Xiaomi MT7621, OpenWrt 25.12.6/kernel 6.12.112.

**Đã kiểm thử reboot an toàn trên router thật, sau khi người dùng xác nhận.** BitLocker tự mở, hai phân vùng tự gắn đúng và ghi được; SSH, LuCI và SMB truy cập lại được qua Tailscale. Đây không phải thử rút điện trong khi ổ đang ghi.

## Trình tự và cấu hình đã kiểm tra

| Thành phần | Kết quả trên router |
|---|---|
| Mạng/Tailscale | Tailscale có autostart `S80tailscale`; trạng thái đăng nhập được giữ qua reboot |
| Driver BitLocker | `dm-zero` có mục nạp sớm `/etc/modules-boot.d/31-dm-zero`; target `zero` hoạt động sau reboot |
| Nhận ổ | Theo UUID, không cố định `/dev/sda` hoặc `/dev/sdb` |
| Tự gắn/mở khóa | `S96nas-disks`, dùng khóa đã lưu root-only; không nhập lại mật khẩu |
| USB/ổ xuất hiện chậm | Hotplug thử sau 2 giây, cron `reconcile` thử lại mỗi phút |
| Chia sẻ SMB | `S98ksmbd`; cấu hình có `br-lan` và `tailscale0`, chỉ bind các interface cho phép |
| Cấu hình gắn cũ | Các mục fstab cũ cho phân vùng NAS đã tắt, tránh hai bộ tự gắn cùng một ổ |
| Tắt máy | Dừng SMB ở `K05`, tháo gắn NAS ở `K06`, hệ thống sync/umount chung ở `K90` |

Số thứ tự khởi động biểu thị việc gọi dịch vụ; mạng/USB có thể sẵn sàng muộn hơn. Vì vậy vẫn cần nhánh hotplug/cron. Mã kernel upstream có bộ theo dõi `NETDEV_UP` để mở lại listener cho interface được cấu hình khi interface lên; việc khởi động sớm Tailscale không được xem là bảo đảm nó đã kết nối ngay. [Mã KSMBD Linux v6.12](https://github.com/torvalds/linux/blob/v6.12/fs/smb/server/transport_tcp.c).

## Điểm đã sửa

Trước sửa, `stop-all` tháo ổ nhưng chưa chặn cron/hotplug đang còn chạy. Một lần `reconcile` trùng thời điểm tắt máy có thể gắn lại ổ vừa tháo. Nếu thao tác gắn đang giữ khóa, lệnh tháo trả lỗi nhưng đường dừng cũ bỏ qua lỗi đó.

Bản sửa tạo cờ `/tmp/nas-disks/stopping` **trước** khi bắt đầu tháo gắn. Gắn trực tiếp, hotplug và cron đều bỏ qua gắn mới khi có cờ. Nếu thao tác gắn đang giữ khóa, đường dừng chờ tối đa 15 lần, mỗi lần một giây, rồi báo lỗi nếu vẫn bận. Không tháo cưỡng bức. Khởi động dịch vụ xóa cờ để tiếp tục tự gắn; reboot cũng xóa trạng thái `/tmp`.

Đã áp dụng hai tệp mới lên router, sao lưu bản cũ trong `/root/mynas-boot-audit-20261204/`. Trước reboot, đã chạy lại `start` và `reconcile` trên ổ đang gắn để kiểm tra tính lặp an toàn: nguồn gắn, boot ID và PID SMB/Tailscale giữ nguyên. Không dùng trường cuối của `ksmbd-control/stats` để suy ra PID hoặc số phiên vì đó là giá trị thay đổi theo hoạt động.

## Kiểm thử

| Phép thử | Kết quả |
|---|---|
| 5 tình huống dừng/khởi động bằng hàm shell thật, I/O giả lập trên OpenWrt ash | Đạt: chặn gắn mới; chờ khóa thao tác đang chạy; không che lỗi ổ bận; thời gian chờ có giới hạn; start mở lại reconcile trước scan |
| 3 chương trình hồi phục mapper hiện có trên OpenWrt ash | Đạt: UUID, đổi số thiết bị/diskseq, mapper cũ, ổ bận, giữ nguyên mapper khỏe và chế độ ghi cấu hình |
| Kiểm tra cú pháp hai tệp triển khai | Đạt |
| Bộ kiểm thử distribution trên Windows | 5 đạt, 9 bài POSIX được bỏ qua tại Windows; các tình huống shell đã được chạy riêng trên router với I/O giả lập |
| Reboot thật | Boot ID thay đổi, uptime về thấp; trước thử máy đã chạy khoảng 20,25 ngày |
| SSH qua Tailscale | Quan sát kết nối lại sau 86,9 giây kể từ lúc gửi lệnh reboot |
| NAS sẵn sàng đầy đủ | Quan sát tại 115,5 giây: cả hai mount đọc/ghi, BitLocker đã mở, SMB và Tailscale chạy |
| Đổi tên thiết bị sau reboot | `/dev/sdb2` thành `/dev/sda2`; phân vùng vẫn gắn đúng `/mnt/dangkhoa` theo UUID |
| Nội dung trên hai phân vùng | Hai tệp mẫu riêng đã `sync` trước reboot giữ nguyên SHA-256; ghi nối tiếp sau reboot thành công |
| Cổng qua Tailscale | TCP 22, 80 và 445 đều kết nối được |
| Quyền chia sẻ và tự thử lại | Hai share `read_only=no`, khách tắt; Tailscale `Running`; lượt reconcile sau boot giữ hai phân vùng đọc/ghi |
| Lỗi lưu trữ ở boot mới | Không thấy `I/O error`, lỗi/dirty/corrupt NTFS3 trong phạm vi lọc dmesg đã kiểm tra |
| Dọn dữ liệu thử | Đã xóa hai tệp/thư mục mẫu có tên riêng; không xóa dữ liệu cá nhân |

86,9 và 115,5 giây là **thời điểm quan sát được**, không phải số đo chính xác thời điểm sớm nhất từng dịch vụ lên. Xem [validation.json](validation.json) để biết dữ liệu kiểm thử.

## Khi mất điện đột ngột

Mất nguồn thật không cho hệ thống chạy nhánh tắt an toàn hoặc hoàn tất các lần ghi đang dở. Sau khi có điện, NAS vẫn dùng trình tự trên; nếu filesystem từ chối ghi, manager thử gắn chỉ đọc và cập nhật quyền chia sẻ tương ứng. Không tự chạy sửa NTFS hoặc ép tùy chọn `force` để bỏ cờ lỗi. [Tài liệu NTFS3 của kernel](https://www.kernel.org/doc/html/latest/filesystems/ntfs3.html) không khuyến nghị ép gắn phân vùng dirty.

Nếu sau mất điện ổ chỉ đọc hoặc xuất hiện lỗi I/O mới, cần kiểm tra ổ/cáp/nguồn và tình trạng filesystem trước khi bật ghi. Kết quả reboot đạt không bảo đảm ổ sẽ không bị dirty khi nguồn bị cắt giữa lúc ghi.
