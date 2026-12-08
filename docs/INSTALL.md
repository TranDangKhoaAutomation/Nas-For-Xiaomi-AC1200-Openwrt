# Cài và cập nhật My Nas

**Hồ sơ router Samba ngày 08/12 đang xác minh dài hạn:** tải [Cai-NAS.cmd từ main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/router/Cai-NAS.cmd) và đối chiếu [checksum hiện tại](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/releases/router/SHA256SUMS.txt). Tải thêm [KhoaNAS-Router.tar.gz](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/router/KhoaNAS-Router.tar.gz) vào cùng thư mục với CMD rồi chạy CMD. Gói `Ready.zip` ở liên kết `latest` vẫn thuộc bản phát hành trước; nhãn ổn định mới sẽ được cập nhật sau gate theo dõi 30 giờ. Phiên bản Windows 1.3.0 có hướng dẫn và liên kết tải riêng bên dưới; gói router không thay đổi các app.

Tải [KhoaNAS-Ready.zip](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Ready.zip), giải nén toàn bộ rồi mở `BAT-DAU.txt`. Không cần sửa mã nguồn.

| Tệp | Dùng để làm gì |
|---|---|
| Cai-NAS.cmd + KhoaNAS-Router.tar.gz | Cài/cập nhật giao diện và dịch vụ NAS trên router |
| KhoaNAS-Android.apk | Android ARM64, gồm Samsung Galaxy A15 |
| KhoaNAS-Open.exe | My Nas cho Windows; bản 1.3.0 tải riêng từ main ở mục Windows bên dưới |
| SHA256SUMS.txt | Đối chiếu tính toàn vẹn của các tệp |

**Phạm vi hỗ trợ router:** OpenWrt 25.12.6, ramips/mt7621, kernel 6.12.112. Đây là gói phần mềm bổ sung, không phải firmware Sysupgrade. Sai phiên bản thì bộ cài dừng; không ép cài module khác kernel. Cài dependency trên máy mới cần Internet và kho APK của firmware tương ứng.

## Router

1. Kết nối máy tính tới đúng router. Ưu tiên LAN khi cài/cập nhật dịch vụ mạng.
2. Chạy `Cai-NAS.cmd`, nhập IPv4 LAN hoặc Tailscale. Windows cần OpenSSH Client.
3. Kiểm tra danh tính máy chủ SSH rồi nhập mật khẩu quản trị trực tiếp khi được hỏi. Nếu máy chủ đổi khóa, đối chiếu thiết bị trước khi kết nối.
4. Sau `INSTALL_OK`, mở LuCI → **Các dịch vụ → NAS**. Bộ cài lưu bản sao cấu hình riêng trên router, kiểm tra checksum, dependency và module dm-zero trước khi triển khai.
5. Máy đã cấu hình: bộ cài được thiết kế giữ thiết lập theo UUID, tài khoản SMB, khóa và Tailscale. Máy mới/reset: chọn phân vùng ở **Ổ đĩa**, thêm thư mục ở **Chia sẻ**, thêm tài khoản và cấp quyền ở **Tài khoản SMB**.
6. BitLocker: nhập mật khẩu trên router và chọn tự mở khi cần. Dữ liệu trên ổ vẫn được mã hóa BitLocker; không xóa lớp mã hóa. Khóa tự mở chỉ lưu root-only trên router.

**Kiểm chứng cập nhật 08/12/2026:** bộ cài đã được chạy lại trên NAS thật đang dùng Samba, giữ nguyên cấu hình theo UUID, tài khoản, khóa và PID của SMB/Tailscale. Reboot sạch xác nhận tự mở BitLocker, hai phân vùng RW và hai tệp ghi trước reboot đọc lại khớp SHA-256. Lượt theo dõi sau reboot được ghi trong [báo cáo hiện tại](../reports/2026-12-08-userspace-smb/README.md). Đây là kiểm chứng trên hồ sơ NAS đang dùng; quy trình cài mới/reset vẫn cần chọn ổ và thông tin đăng nhập riêng.

Router đã chọn `nas_disks.smb.backend=samba4` được bộ cài tự nhận và giữ nguyên. Hồ sơ giữ AES phần mềm và xử lý SMB ngoài kernel, giới hạn 32 yêu cầu SMB credits, xác nhận ghi sau fsync. Xem [vận hành và phạm vi chuyển backend](SMB-USERSPACE.md).

Kiểm tra không thay đổi cấu hình: giải nén gói trên router rồi chạy `sh install.sh --check-only`. Lệnh này báo dependency thiếu; không tự sửa firmware.

## Android

1. Tải [APK ARM64](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk), mở trên điện thoại và cài đè để giữ dữ liệu. Không cần gỡ app trước.
2. **Kết nối → Từ xa → Đăng nhập Tailscale**. App có thiết bị Tailscale riêng và không dùng VPN hệ thống.
3. Chọn router từ danh sách thiết bị được tailnet cho phép nhìn thấy. Nếu chưa hiện, dùng nút tìm thiết bị sau khi trạng thái đã kết nối. Thiết bị xuất hiện không có nghĩa là đã có quyền SMB.
4. Nhập tài khoản/mật khẩu SMB. Chọn chia sẻ trong **Tệp**, chuyển lưới/danh sách, chạm ảnh/video để xem trực tiếp.
5. Sao lưu tự động và sửa ảnh: xem [hướng dẫn ảnh/video](ANDROID-BACKUP.md).

[APK x86_64 cho LDPlayer](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android-x86_64.apk) tải riêng, không dùng cho Samsung ARM64. APK dùng cùng chứng thư thử nghiệm cục bộ với bản 2.0/2.1; chứng thư mới khác sẽ không cài đè được. Không đưa khóa ký vào repo.

## Windows

Tải [My Nas 1.3.0 cho Windows x64 từ nhánh main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/windows-open-nas/KhoaNAS-Open.exe). Đây là liên kết trực tiếp tới mã nguồn main, chưa phải bản gắn tag; gói `Ready.zip`/`latest` chưa được cập nhật theo bản Windows này. Xem [báo cáo build và kiểm chứng](../reports/2026-12-08-windows-integrated/README.md).

Chạy `KhoaNAS-Open.exe`; app cài vào hồ sơ Windows hiện tại và tạo shortcut **My Nas** trong Start Menu. Trong **Kết nối**, nhập IP router và tài khoản SMB. Chế độ **Từ xa · Tailscale trong My Nas** yêu cầu đăng nhập danh tính Tailscale riêng của app lần đầu qua trình duyệt; không cần cài app Tailscale, Windows service hay VPN adapter để dùng các chức năng bên trong My Nas. Chế độ **Mạng nội bộ · LAN** dùng kết nối LAN.

Các mục **Tệp tin** và **Sao lưu** dùng kết nối riêng của My Nas; có duyệt/xem trước tệp, tải lên/xuống, sao lưu tăng dần với 1, 2 hoặc 4 luồng và lịch 5/15/30 phút khi My Nas còn chạy. Bật **Khởi động cùng Windows** trong **Cài đặt** để app ở khay hệ thống sau khi đăng nhập; mặc định tắt. [Hướng dẫn truy cập từ xa](REMOTE-ACCESS.md).

**Mở trong File Explorer** dùng kết nối SMB của Windows. Windows cần đường mạng tới NAS: LAN tại nhà hoặc ứng dụng Tailscale Windows đã cài và kết nối. Tailscale tích hợp trong My Nas không thêm route hệ thống nên không tự làm UNC/Explorer hoạt động.

Bộ cài công khai không chứa mật khẩu, SSH private key, khóa BitLocker hoặc trạng thái Tailscale. Máy mới vẫn cần đăng nhập và chọn đúng ổ bằng thông tin riêng của bạn.
