# MyNas — NAS trên Xiaomi/OpenWrt

**© Trần Đăng Khoa** · Bộ nguồn 2026.12.11.1 · Windows 1.6.9 · Android 2.4.30+39.

**10/12/2026 — kiểm chứng NAS:** gate theo dõi 30 giờ đạt: 361 mẫu trong 108.230 giây; hai phân vùng đọc/ghi ở snapshot cuối, BitLocker vẫn mã hóa. Mười canary Windows↔NAS khớp SHA-256 và đã dọn mẫu. [Báo cáo QA](reports/2026-12-10-final-qa/README.md) · [Vận hành Samba](docs/SMB-USERSPACE.md).

**Windows MyNas 1.6.9:** 156 kiểm thử đạt, gồm khung cửa sổ, gói EXE và SMB thật trên hai chia sẻ. Một EXE tích hợp quản lý tệp, sao lưu, đồng bộ, ổ mạng và thành phần VPN cho cả app lẫn Explorer. Không cần cài ứng dụng Tailscale riêng. Lần đầu Windows có thể yêu cầu bạn tự chấp thuận UAC. [Cài đặt](docs/INSTALL.md) · [Truy cập từ xa](docs/REMOTE-ACCESS.md) · [Kiểm chứng EXE](releases/windows-open-nas/1.6.9/verification-1.6.9.json).

**Android My Nas 2.4.30+39:** 133 kiểm thử đạt; native AAR dựng lại, hai APK đã ký tương thích bản trước. Sửa bố cục bộ sưu tập khi tăng cỡ chữ. Chưa cài/thử bản mới trên Samsung trong đợt này. [Manifest và SHA-256](releases/android/verification-2.4.30.json) · [Báo cáo QA](reports/2026-12-10-final-qa/README.md).

Thư viện có lưới/danh sách, tìm kiếm/lọc, nhấn giữ chọn nhiều, yêu thích, thùng rác và trạng thái sao lưu trên từng ảnh. Sao lưu tự nhận ảnh/video mới được cấp quyền và bỏ qua bản hoàn tất; mặc định tắt cho tới khi bạn chọn nguồn/đích. Xem trước ảnh, video, âm thanh, PDF và nội dung Office được hỗ trợ; tải xuống là lựa chọn riêng. [Sao lưu Android](docs/ANDROID-BACKUP.md) · [Định dạng tệp](docs/ANDROID-FILES.md) · [Video](docs/ANDROID-VIDEO.md).

Cập nhật **01/12/2026**: OpenWrt 25.12.6, kernel 6.12.112. Router có trang **NAS → Ổ đĩa** để nhận ổ/phân vùng đang cắm, chỉnh thiết lập theo UUID và nhập mật khẩu BitLocker ngay trong LuCI. **Các dịch vụ → NAS → Hướng dẫn kết nối** có hướng dẫn Windows/Android với IP và share lấy trực tiếp từ router.

## Tải và cài

| Cần dùng | Tệp tải từ bản phát hành |
|---|---|
| Một ứng dụng Windows | [MyNas.exe](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas.exe) |
| Android ARM64 | [MyNas-Android.apk](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas-Android.apk) |
| Android x86_64 | [MyNas-Android-x86_64.apk](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas-Android-x86_64.apk) |
| Gói chung | [MyNas-Ready.zip](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas-Ready.zip) |
| Router | [Cai-NAS.cmd](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/Cai-NAS.cmd) + [KhoaNAS-Router.tar.gz](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Router.tar.gz) |
| Checksum | [SHA256SUMS.txt](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/SHA256SUMS.txt) |

ZIP chứa một EXE Windows, APK ARM64, bộ cài router và giấy phép; x86_64 tải riêng. Các tên KhoaNAS cũ ở trang phát hành là tên tương thích có cùng nội dung. Đặt CMD và TAR cạnh nhau để cài router. Chỉ cập nhật app thì không cần chạy lại bộ cài router.

Bộ cài router chỉ dùng với **OpenWrt 25.12.6 / ramips/mt7621 / kernel 6.12.112**; không phải firmware hay tệp Sysupgrade. Cấu hình đang dùng được giữ, kể cả backend legacy chưa đặt rõ. Chỉ thiết bị chưa có cấu hình/tài khoản/chia sẻ SMB mới chọn Samba và AES phần mềm. Nếu module cũ đang hoạt động, bộ cài chuẩn bị chính sách boot rồi yêu cầu reboot sạch và chạy lại; không tự dỡ module hay reboot. Sau cài mới, tạo chia sẻ riêng rồi thêm tài khoản SMB được phép. [Hướng dẫn đầy đủ](docs/INSTALL.md).

**Trạng thái 30/11 sau sửa từ xa:** SSH qua Tailscale truy cập được. Đã sửa mapper BitLocker giữ USB cũ khi tên thiết bị đổi, rồi sửa lỗi NTFS giới hạn bằng ntfsfix sau khi người dùng xác nhận có bản sao dữ liệu. MFT/mirror khớp, không còn dirty; mount và SMB cho phép đọc/ghi, thử tạo/đọc/xóa tệp riêng đạt. BitLocker vẫn mã hóa. [Nguyên nhân, phạm vi và kiểm thử](reports/2026-11-30-bitlocker-recovery/README.md) · [Trạng thái đầy đủ và lịch sử](docs/CURRENT-STATE.md).

## Bắt đầu sử dụng

Android **2.4.30** dùng bảng cài đặt nổi trên video, mở từ nút bánh răng, không trượt từ đáy màn hình. Tốc độ, phụ đề, phát nền và Thông tin tệp nằm trong bảng này; mục ít dùng gom ở Cài đặt khác. Giữ thumbnail/thời lượng, mở một chạm và bộ đệm SMB thích ứng và timeout Range Media3 60 giây để chờ phản hồi NAS chậm; điều khiển tự ẩn sau 3 giây khi video đang phát, tạm dừng hoặc đã kết thúc. Khi nút đang ẩn, chạm lần đầu chỉ hiện nút; thoát trình phát trả lại chế độ xoay bình thường. [Hướng dẫn](docs/ANDROID-VIDEO.md) · [Kiểm thử Samsung và router](reports/2026-12-02-hls-transcoding/README.md). Windows có My Nas với thành phần mạng Windows đi kèm để duyệt, xem trước, sao lưu và cung cấp route hệ điều hành cho Explorer; không cần cài ứng dụng Tailscale riêng. Engine mạng nhúng là phương án dự phòng cho kết nối bên trong My Nas, không tự tạo route Explorer. NAS không cần Windows để phục vụ tệp.

Giao diện NAS đã gộp thành một mục **Các dịch vụ → NAS** với bốn tab **Ổ đĩa · Chia sẻ · Tài khoản SMB · Hướng dẫn kết nối**. Tab tài khoản có nút thêm user, chọn thư mục được phép và đổi mật khẩu. Đường dẫn cũ vẫn hoạt động qua alias. Xem [kiểm thử bổ sung và ảnh giao diện](reports/2026-10-30-nas-consolidation/README.md).

- **[Truy cập NAS từ xa trên Windows và Android](docs/REMOTE-ACCESS.md)**: dùng VPN My Nas và thành phần mạng Windows đi kèm, truy cập Explorer qua `mynas`, map ổ vào This PC, thêm SMB trên Android và xử lý lỗi kết nối.
- **[My Nas 2.4.30 cho Android](software/android/README.md)**: quản lý tệp và ổ đĩa, tích hợp Tailscale ngay trong app.
- **[Báo cáo kiểm thử cuối và hướng dẫn có hình](reports/2026-10-30-final-verification/README.md)**: PDF 11 trang, ảnh thực tế, ma trận kết quả và phạm vi chưa xác minh.
- **[Hướng dẫn quản lý ổ đĩa trong LuCI](router/luci-disk-manager/README.md)**: quét ổ, tùy chỉnh mount, mở khóa/tự mở và cài lại giao diện.
- [Trạng thái đã kiểm chứng](docs/CURRENT-STATE.md) và [báo cáo triển khai 29/10](reports/2026-10-29-disk-manager/README.md).

Kiểm thử bộ cài gồm 77 bài đạt và sandbox UCI/Ucode thật trên OpenWrt; không reset/cài mới trên phần cứng trắng hoặc cắt điện ổ đĩa. Các báo cáo cũ được giữ để đối chiếu lịch sử.

## Địa chỉ hiện tại

| Mục | Trong LAN | Từ xa khi Tailscale kết nối |
|---|---|---|
| Quản lý ổ đĩa | [Mở trang Ổ đĩa](http://192.168.1.1/cgi-bin/luci/admin/services/nas/disks) | [Mở trang Ổ đĩa qua Tailscale](http://mynas/cgi-bin/luci/admin/services/nas/disks) |
| Hướng dẫn kết nối | [Mở hướng dẫn](http://192.168.1.1/cgi-bin/luci/admin/services/nas/connect) | [Mở hướng dẫn qua Tailscale](http://mynas/cgi-bin/luci/admin/services/nas/connect) |
| BitLocker 100 GiB | `\\192.168.1.1\BITLOCKER` | `\\mynas\BITLOCKER` |
| NTFS khoảng 831,5 GiB | `\\192.168.1.1\DANGKHOA` | `\\mynas\DANGKHOA` |

**Ngày 30/10: BITLOCKER và DANGKHOA đều đọc/ghi được.** Đã chạy CHKDSK trên ổ cắm trực tiếp vào Windows, xác nhận cả hai không còn dirty, cắm lại router và thử tạo/đọc/xóa tệp qua SMB. Xem trạng thái thực tế trong trang Ổ đĩa; manager vẫn không force dirty NTFS.

Dùng tài khoản SMB đã được cấp và nhập mật khẩu trực tiếp trên thiết bị. Mật khẩu SMB, mật khẩu quản trị LuCI và mật khẩu BitLocker là các thông tin riêng biệt. Tên NAS hiện dùng trong Windows là `mynas`; kiểm tra trang hướng dẫn trong router nếu alias không phân giải.

## Trang Ổ đĩa

![Danh sách ổ và trạng thái sau reboot](reports/2026-10-29-disk-manager/screenshots/disks-after-reboot.jpg)

- Quét thiết bị và phân vùng thực tế, nhận thay đổi topology/disk sequence; ổ mới không bị gán nhầm cấu hình theo `sda`/`sdb`.
- Chỉnh tên hiển thị, đường dẫn dưới `/mnt`, chế độ chỉ đọc/đọc ghi và tự gắn/mở khóa theo UUID.
- Mật khẩu nhập trong LuCI, xử lý nền; chỉ lưu khóa đã xác minh khi chọn tự mở, quyền root-only.
- Tháo gắn an toàn, từ chối nếu đang bận; NTFS từ chối RW thì fallback RO, không force.
- Việt/Anh theo ngôn ngữ LuCI; menu Material dài xuống dòng thay vì che nội dung các trang.

Ngày 29/10 đã thử reboot thật: module dm-zero tự nạp, BitLocker tự mở và mount chỉ đọc, KSMBD/cron chạy lại. Windows mở được `BITLOCKER` qua LAN và IP Tailscale; TCP 445 đi qua interface Tailscale. Ngày 30/10 đã thử My Nas 2 trên LDPlayer: SMB nội bộ đọc/ghi và xem trạng thái ổ thật; đăng nhập tailnet và thử 4G/5G còn chờ chủ tài khoản.

## Mã triển khai và module

| Thư mục | Nội dung |
|---|---|
| [router/luci-disk-manager](router/luci-disk-manager/README.md) | View LuCI, RPC/ACL, scan, manager, job nền, boot/hotplug, bản dịch và sửa theme |
| [releases/dm-zero/6.12.112](releases/dm-zero/6.12.112/README.md) | APK tự dựng đúng kernel, SHA-256 và thông tin build |
| [scripts/kernel/dm-zero](scripts/kernel/dm-zero/Makefile) | Mã nguồn/gói module; [workflow tái lập](.github/workflows/build-dm-zero.yml) |
| [docs/REMOTE-ACCESS.md](docs/REMOTE-ACCESS.md) | Windows/Android truy cập NAS từ xa qua Tailscale |

Runtime quản lý được các filesystem có driver trên router; BitLocker còn cần dm-zero đúng kernel. Khi nâng firmware/kernel, kiểm tra và dựng lại module tương ứng. Installer cài lại có hướng dẫn trong thư mục mã; không khôi phục nguyên snapshot cũ cho ổ mới.

## Bảo mật và lịch sử

Không đưa khóa BitLocker, SSH private key, mật khẩu SMB/Wi-Fi, Tailscale state hoặc backup cấu hình chưa audit lên Git. Khóa tự mở nằm trên router: ai có root hoặc đọc được flash/backup chứa khóa có thể lấy mật khẩu. Giữ recovery key riêng. Truy cập từ xa qua tailnet, không port-forward SMB 445 ra Internet. Xem [SECURITY.md](SECURITY.md).

- [Hướng dẫn triển khai 12/10 đã lưu lịch sử](docs/history/README-2026-10-12.md).
- [Nhật ký đầy đủ 12/10](reports/2026-10-11-clean-rebuild/2026-10-12-full-journal.md).
- Các snapshot `router/current`, tài liệu VeraCrypt/NAS1/NAS2/PRIVATE và app Windows/Android cũ là mốc lịch sử, không dùng để suy ra UUID/share đang hoạt động.
