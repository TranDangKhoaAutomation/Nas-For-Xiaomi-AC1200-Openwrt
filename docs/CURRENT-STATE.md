# Trạng thái hệ thống — 30/11/2026

Android **2.4.0** bổ sung tốc độ, phụ đề SRT/VTT, chất lượng/rãnh khả dụng, tua/lặp và toàn màn hình. Đã kiểm thử tự động; chưa cài hoặc thử bản mới trên Samsung trong lượt 30/11 do USB chưa kết nối. [Hướng dẫn](ANDROID-VIDEO.md) · [Báo cáo](../reports/2026-11-30-video-player/README.md).

App Samsung được xác nhận lần cuối là **2.3.2**, đã kiểm chứng đọc TXT, xem/chuyển trang PDF và phát WAV trực tiếp, không tự tải tệp chưa hỗ trợ. Xem [báo cáo xem trước](../reports/2026-11-28-file-preview/README.md).

**Kiểm tra mới nhất:** đã xác nhận SSH, web đăng nhập LuCI và liệt kê hai share SMB qua cả LAN lẫn IP Tailscale. Router đang hoạt động khi bắt đầu kiểm tra; không cần chạy repair/restart. Phân vùng BitLocker đang **chỉ đọc**, có nhật ký NTFS dirty và lỗi I/O; chưa kiểm thử ghi. Máy thử ở cùng LAN nên chưa xác minh truy cập từ mạng Internet khác. Xem [báo cáo 28/11](../reports/2026-11-28-router-retest/README.md).

## Lịch sử sự cố và trạng thái trước đó

Kiểm tra bổ sung **31/10/2026, khoảng 10:08 GMT+7**: TSMP và PeerAPI vẫn trả lời, nhưng SSH/HTTP qua IPv4 vẫn timeout. Đã thử cấp IP tạm qua trang quản trị và hoàn nguyên về **100.114.53.95**, chưa khôi phục dịch vụ. Xem [kết quả thử khôi phục](../reports/2026-10-31-router-recovery/README.md), [công cụ dành cho khi có LAN](RECOVER-TAILSCALE.md) và [bản sửa chờ kết nối Android](../reports/2026-10-31-android-connection/README.md).

**Trạng thái cuối phiên:** router trả lời ping Tailscale qua DERP Hong Kong nhưng SSH 22/HTTP 80 không truy cập được sau chạy thử installer. Chưa thể phục hồi vì router ở xa. Bảng bên dưới là quan sát trước sự cố, không phải xác nhận dịch vụ đang hoạt động. Xem [báo cáo bổ sung](../reports/2026-10-30-android-2.3/README.md).

| Thành phần | Trạng thái |
|---|---|
| Router | Xiaomi Mi Router 3G, MT7621, OpenWrt 25.12.6, kernel 6.12.112 |
| Địa chỉ | LAN 192.168.1.1; Tailscale 100.114.53.95, tên openwrt |
| Quản lý storage | Các dịch vụ → NAS → Ổ đĩa; mã generic theo UUID trong router/luci-disk-manager |
| Ổ USB | Khoảng 1 TB; bridge nhận dạng Generic External |
| Vùng 16 MiB | Chưa nhận dạng filesystem/UUID; không mount |
| DangKhoa 831.5 GiB | NTFS, UUID A8E46416E463E4D2, đã gắn đọc/ghi sau CHKDSK trên Windows |
| Data-DangKhoa 100 GiB | BitLocker UUID 1a518101-853b-45d0-ae99-beac1d47c63a, đã kiểm chứng tự mở sau reboot ngày 29/10; hiện NTFS3 đọc/ghi tại /mnt/bitlocker sau kiểm tra Windows ngày 30/10 |
| SMB | BITLOCKER và DANGKHOA đọc/ghi, user nas, không guest; thử tạo/đọc/xóa tệp từ Windows thành công trên cả hai share |
| Khóa tự mở | Root-only tại /etc/nas-disks/keys; không xuất khóa vào repo |
| Dịch vụ | nas-disks S96, hotplug, cron mỗi phút; KSMBD, Tailscale, RPC và uHTTPd hoạt động |
| Remote SMB | Windows TCP 445 qua interface Tailscale và Test-Path tới BITLOCKER=True |
| Firewall | Tailnet cho quản trị/SMB; WAN không mở 22/80/445; fw4 check đạt |
| Giao diện | Việt/Anh theo LuCI; Material sidebar không còn che nội dung |

Reboot tự mở đã kiểm chứng ngày 29/10. Ngày 30/10 đã tháo ổ an toàn sang Windows, CHKDSK /f E: và F: đều exit 0 và NOT Dirty, rồi cắm lại router. Cả hai mount RW và SMB ghi được; chưa reboot lại sau khi chuyển RW. Android 2.0 đã thử SMB nội bộ trên LDPlayer; các tính năng 2.3 có kiểm thử tự động nhưng chưa kiểm chứng trọn luồng với NAS thật. Chưa thử 4G/5G độc lập hoặc thay bằng ổ khác. Lỗi I/O từng xuất hiện trước lần tháo/cắm; giữ bản sao lưu và theo dõi nếu lỗi lặp lại.

Truy cập: [Windows/Android từ xa](REMOTE-ACCESS.md). Chi tiết: [báo cáo triển khai](../reports/2026-10-29-disk-manager/README.md).

Các báo cáo ngày 25–26/09 và 12/10, snapshot router/current hoặc UUID NAS1/NAS2/PRIVATE là lịch sử. Không restore trực tiếp chúng cho cấu hình hiện tại.
