# SMB chạy ngoài kernel trên NAS MT7621

Hồ sơ ngày 08/12/2026 thay KSMBD bằng Samba 4.22.7, giữ OpenWrt 25.12.6 / kernel 6.12.112. Đây là biện pháp loại bỏ đường xử lý SMB trong kernel sau sự cố RCU stall; chưa xác định KSMBD là nguyên nhân duy nhất. [Báo cáo và giới hạn kiểm thử](../reports/2026-12-08-userspace-smb/README.md).

## Nâng cấp router đã dùng hồ sơ này

Bộ cài nhận `nas_disks.smb.backend=samba4`, giữ tài khoản, danh sách share, UUID, khóa BitLocker và chủ sở hữu dữ liệu. `nas_disks.smb.data_user` chỉ định tài khoản Unix không đặc quyền sở hữu tệp. Không cần nhập lại mật khẩu để chuyển hash đang lưu sang cơ sở dữ liệu Samba riêng, quyền 0600.

Bộ cài dừng nếu KSMBD vẫn được nạp hoặc mountd vẫn chạy. Không dỡ module KSMBD trực tiếp trên router đang phục vụ dữ liệu. Nâng cấp gói bổ sung và chuyển backend là hai thao tác khác nhau: máy mới hoặc máy còn dùng KSMBD không được tự di chuyển danh tính hay reboot bởi bộ cài này. Cần kiểm tra cấu hình, bản sao riêng và một lần khởi động có phương án hoàn tác trước khi chuyển.

`nas-smb-prepare-users.uc` chỉ tạo bản `/etc/passwd` dự kiến, không ghi đè bản đang dùng. Mỗi tài khoản SMB phải có UID riêng để Samba phân biệt quyền share; `force user` không đặc quyền giữ quyền trên dữ liệu hiện có. Không cần chown toàn bộ ổ. Công cụ từ chối di chuyển tài khoản root hoặc tài khoản tương tác. Tệp dự kiến và backup danh tính phải giữ riêng trên router, không đưa lên Git.

## Vận hành

Dịch vụ vẫn tên `ksmbd` để các trang **Ổ đĩa**, **Chia sẻ**, **Tài khoản SMB** và công việc tự mở khóa dùng chung vòng đời. Khi chọn backend Samba, tiến trình thực là `/usr/sbin/smbd`; module KSMBD không được tự nạp. Dịch vụ Samba độc lập của gói phải tắt để tránh hai máy chủ tranh cổng.

SMB chỉ lắng nghe LAN, loopback và địa chỉ hiện có của `tailscale0`, cổng 445; không mở WAN. Samba bỏ qua TUN khi chỉ nhận tên interface, nên helper lấy địa chỉ hiện tại và dùng mô tả interface tổng hợp. Các mask này chỉ dùng cho Samba; không thêm địa chỉ hay sửa route của kernel. [Mã Samba 4.22.7 giải thích bộ lọc interface](https://github.com/samba-team/samba/blob/samba-4.22.7/source3/lib/interface.c).

Nếu Tailscale xuất hiện muộn, guard kiểm tra socket cục bộ còn thiếu trên cùng PID/địa chỉ hai lần cách nhau 5 giây. Nó nhường thao tác quản lý tài khoản/ổ đĩa, Stop, disable và native procd respawn. Việc cập nhật binding có ngân sách riêng: ít nhất 5 phút giữa các lần, tối đa 3 lần mỗi giờ. Không dùng ping Internet hoặc độ trễ DERP để restart.

Ghi dùng `strict sync=yes` và `sync always=yes`: mỗi lệnh ghi chờ fsync trước khi xác nhận. Điều này giảm phần dữ liệu mới chỉ nằm trong cache hệ điều hành; không thay thế UPS hoặc bảo đảm phần cứng USB có bộ đệm mất điện an toàn. Có thể giảm tốc độ, ưu tiên độ đúng. [Tài liệu đúng phiên bản Samba](https://github.com/samba-team/samba/blob/samba-4.22.7/docs-xml/smbdotconf/tuning/syncalways.xml).

Hồ sơ hiện giới hạn cửa sổ SMB2 ở 32 credits để tránh tải dồn trên router ít RAM; không bật multichannel. Thử tải tiền reboot 20 phút với 4 luồng Windows trên cả hai share đạt 32/32 lượt truyền 8 MiB, SHA-256 tệp gốc và tệp đọc lại khớp, đổi tên/xóa thành công và 342/342 probe TCP 22/80/445 đạt. Lượt quan sát có cài bộ cập nhật và kiểm tra SMB local xen giữa, vì vậy không phải soak hoàn toàn nhàn rỗi. Reboot sạch sau đó đạt: hai phân vùng tự mở khóa/mount RW và tệp kiểm chứng 1 MiB trên mỗi share đọc lại đúng hash sau reboot; lượt 20 phút sau reboot cũng đạt 32/32 cặp tệp và 342/342 probe; xác minh dài hạn 30 giờ còn chờ. Giới hạn 32 có thể giảm thông lượng tối đa; cần đo lại trên mạng LAN trước khi nới. [Tài liệu SMB2 credits của Samba](https://github.com/samba-team/samba/blob/samba-4.22.7/docs-xml/smbdotconf/protocol/smb2maxcredits.xml). Kết quả và giới hạn đầy đủ nằm trong [báo cáo](../reports/2026-12-08-userspace-smb/README.md).

## Kiểm tra không đổi cấu hình

Chạy qua SSH trên đúng router:

```sh
uci -q get nas_disks.smb.backend
/etc/init.d/ksmbd status
[ ! -d /sys/module/ksmbd ] && echo KSMBD_MODULE_ABSENT
[ ! -d /sys/module/crypto_hw_eip93 ] && echo EIP93_MODULE_ABSENT
awk '$2=="/mnt/dangkhoa" || $2=="/mnt/bitlocker" {print $2,$3,$4}' /proc/mounts
```

Kết quả mong đợi trên hồ sơ này là `samba4`, `running`, hai dòng module absent và hai phân vùng `rw`. Từ Windows tạo thư mục/tệp mẫu riêng, đọc lại đối chiếu SHA-256 rồi xóa mẫu trên cả hai share. Đọc được thư mục không chứng minh quyền ghi hoặc tính toàn vẹn tệp.

NTFS dirty vẫn phải được giữ chỉ đọc nếu mount ghi thất bại. Không thêm `force`, không tự chạy `ntfsfix` trong cron. Sửa metadata cần đánh giá lỗi cụ thể, xác nhận bản sao, tháo gắn bình thường và kiểm tra sau sửa. BitLocker mở khóa là tạo mapper tạm trên router; phân vùng ngoài vẫn được mã hóa khi tháo ổ.
