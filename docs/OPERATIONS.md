# Vận hành hàng ngày

Trong LuCI, mở **Các dịch vụ → NAS**. Các tab **Ổ đĩa, Chia sẻ, Tài khoản SMB, Hướng dẫn kết nối** dùng cấu hình và UUID hiện tại của router.

- Xem ổ đã gắn, đã mở BitLocker và đang đọc/ghi hay chỉ đọc trong **Ổ đĩa**.
- Quản lý thư mục chia sẻ trong **Chia sẻ**; thêm tài khoản hoặc đổi mật khẩu trong **Tài khoản SMB**. Xem [hướng dẫn mật khẩu](SMB-PASSWORD.md).
- Muốn tháo ổ, dừng gửi dữ liệu/sao lưu và đóng tệp trên các thiết bị, dùng **Hủy gắn kết** rồi mới rút USB. Nếu báo đang bận, đóng ứng dụng đang dùng ổ trước.
- Khởi động lại router bằng mục **Hệ thống → Khởi động lại** để dịch vụ có cơ hội đóng tệp và tháo ổ an toàn.

## Sau khởi động hoặc có điện trở lại

1. Chờ mạng và Tailscale lên; máy tham chiếu đã được quan sát sẵn sàng đầy đủ sau khoảng hai phút trong lần kiểm thử reboot. Thời gian thực tế phụ thuộc mạng/ổ.
2. Trong **NAS → Ổ đĩa**, kiểm tra đúng phân vùng, trạng thái tự mở khóa/gắn và chế độ truy cập. Nhánh USB hotplug và cron mỗi phút sẽ thử lại khi ổ xuất hiện muộn.
3. Trong **Hướng dẫn kết nối**, chọn địa chỉ mạng nhà hoặc Tailscale phù hợp. Thử mở một tệp; nếu cần kiểm tra ghi, dùng tệp mẫu riêng rồi xóa sau khi kiểm tra.
4. Nếu ổ chỉ đọc hoặc báo I/O, kiểm tra nguồn/cáp/ổ và filesystem trước khi bật ghi. Mất điện giữa lúc ghi có thể để lại cờ lỗi NTFS; không ép bỏ cờ hoặc format để xử lý thông báo.

[Trình tự khởi động, bản sửa nhánh tắt máy và kiểm thử trên router thật](../reports/2026-12-04-nas-boot/README.md).

## Kiểm tra bằng SSH cho quản trị viên

Các lệnh chỉ đọc trạng thái:

```sh
cat /proc/uptime
/etc/init.d/tailscale status
/etc/init.d/ksmbd status
/etc/init.d/nas-disks enabled
mount | grep ' /mnt/'
logread -e nas-disks | grep -v 'cmd /usr/sbin'
dmesg | grep -Ei 'I/O error|ntfs3.*(dirty|failed|error|corrupt)'
```

Thử lại tự gắn theo UUID đã bật trong giao diện:

```sh
/usr/sbin/nas-disks-manager reconcile
/usr/sbin/nas-disks-scan
```

Nếu quản trị viên đã chủ động dừng dịch vụ ổ đĩa, cron/hotplug sẽ giữ nguyên trạng thái dừng. Chạy `/etc/init.d/nas-disks start` để cho phép tự gắn trở lại. Không khởi động lại SMB hoặc Tailscale định kỳ khi các dịch vụ vẫn hoạt động; thao tác đó sẽ ngắt các thiết bị đang dùng NAS.

Khóa BitLocker, cơ sở dữ liệu mật khẩu SMB và trạng thái đăng nhập Tailscale chỉ giữ trên thiết bị. Không đưa nội dung các tệp đó vào nhật ký hoặc Git.
