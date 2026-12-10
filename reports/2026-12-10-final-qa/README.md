# Kiểm thử tích hợp cuối — My Nas và NAS

**Kiểm thử ứng dụng/NAS:** 10/12/2026. **Đóng gói và bộ cài:** 11/12/2026. Ảnh trong thư mục `images/` là hình minh họa Qt dựng bằng dữ liệu mẫu; không phải ảnh chụp phiên NAS đang dùng hay điện thoại thật.

## Kết quả chính

| Phạm vi | Kết quả | Giới hạn |
|---|---|---|
| My Nas Windows 1.6.9 | 156/156 kiểm thử mã nguồn đạt; bốn hồ sơ cấu hình chuẩn không đổi trong lượt kiểm thử; 18 module sản xuất khớp manifest; gói EXE đạt toàn bộ kiểm tra đóng gói và bản cài khớp SHA-256 `406ed9ce90630e89b41f964b3d9c525033db74c186707dfad8dc0a94a0f79ad1`. Trạng thái ứng dụng qua API báo đã kết nối và mount share. | Sau khi người dùng nhấn Escape, không tự động điều khiển lại cửa sổ foreground. Đây không phải xác nhận mọi thao tác thủ công qua nhiều ứng dụng. |
| Bố cục Windows | 9/9 kiểm tra khung cửa sổ đạt. Giao diện Qt với dữ liệu mẫu được kiểm ở 1536×816 và 1024×600; hộp thoại đến 800×480; có chạy thử với Segoe UI. | Kiểm tra hình học và widget trong môi trường Qt; không giả định mọi DPI/màn hình đã được kiểm thủ công. |
| SMB thật qua Windows | Duyệt và thao tác tệp, tải lên/xuống, đổi tên, xem thông tin, xóa, sao lưu, đồng bộ hai chiều, quét không thay đổi và ánh xạ ổ tạm đều đạt trên hai share thật: `DANGKHOA` và `BITLOCKER`. | Chạy từ bộ kiểm thử Qt/SMB cô lập, không phải điều khiển trực tiếp cửa sổ người dùng. |
| NAS — ổn định | Gate 30 giờ đạt: 361 mẫu trong 108.230 giây, khoảng cách mẫu lớn nhất 302 giây. Ở snapshot cuối (uptime khoảng 57,1 giờ), cùng phiên boot và cùng tiến trình Samba/Tailscale (PID và thời điểm bắt đầu); không cảnh báo mới, cả hai phân vùng đọc/ghi. | Bằng chứng trong khoảng thời gian đã quan sát; không phải cam kết ổn định vô hạn. Không cắt điện hoặc reboot thêm trong đợt này. |
| Tính toàn vẹn | 10 mẫu canary (Windows↔NAS) có SHA-256 khớp chính xác; đã dọn đủ mẫu và thư mục thử nghiệm. | Mẫu thử đã xóa sau xác minh. |
| BitLocker | Phân vùng vẫn được mã hóa; mapper còn hoạt động với AES phần mềm 128-bit. Khóa không bị xóa. | Báo cáo không chứa khóa hay vị trí lưu khóa. |
| Android | **2.4.30+39** đạt 133/133 bài Flutter; native AAR được build lại, danh tính ký tương thích bản trước. APK ARM64 và x86_64 đã build và chữ ký được xác minh. | Chưa cài APK và chưa thử Samsung/emulator. Tham chiếu checksum trong `releases/android/verification-2.4.30.json`. |

## Tác vụ sao lưu và cấu hình người dùng

Đã cô lập dữ liệu của bộ kiểm thử sao lưu trong cả hai checkout. Một lịch kiểm thử dùng host/share mẫu với nguồn tạm không còn tồn tại được giữ bản sao rồi tắt để tránh chạy lịch sai; nhật ký lịch không bị xóa. Các tác vụ đồng bộ thật trong Control Center và cấu hình người dùng khác không bị sửa. Kiểm tra băm cấu hình trước/sau xác nhận hồ sơ thật không đổi.

Bằng chứng Windows: [`verification-1.6.9.json`](../../releases/windows-open-nas/1.6.9/verification-1.6.9.json) ghi SHA-256 của EXE, 156 bài đạt, bốn tệp cấu hình thật không đổi trong lượt thử cuối, 18 module khớp mã đã dựng và kết nối sau cài.

## Dùng My Nas và Explorer

Mở My Nas từ Start Menu; kết nối đã lưu có thể tự kết nối lại khi ứng dụng mở. Trong **Kết nối**, chọn **VPN My Nas** hoặc LAN, sau đó kết nối NAS. Trong **Sao lưu**, chọn thư mục nguồn trên Windows, thư mục đích trong share đang mở, số luồng và chế độ chạy. Tên mạng NAS hiện dùng là `mynas`; ví dụ Explorer: `\\mynas\DANGKHOA` hoặc `\\mynas\BITLOCKER`.

My Nas cài thành phần mạng Windows đi kèm (MyNasNetwork) để tạo route hệ điều hành dùng cho My Nas và File Explorer. Không cần cài ứng dụng Tailscale riêng. Lần cài đầu có thể hiện UAC để người dùng tự chấp thuận. Kiểm tra nâng cấp xác nhận thành phần MyNasNetwork đã chạy tiếp tục hoạt động và payload không đổi. Engine Tailscale nhúng là fallback cho kết nối trong ứng dụng; engine này tự nó không tạo route cho Explorer.

## Hình minh họa

Các ảnh dưới là minh họa dữ liệu mẫu ở khung 1024×600, không phải dữ liệu phiên NAS thật:

- ![Tổng quan](images/01-tong-quan.png)
- ![Ổ mạng](images/02-o-mang.png)
- ![Đồng bộ](images/03-dong-bo.png)
- ![Tệp tin](images/04-tep-tin.png)
- ![Sao lưu](images/05-sao-luu.png)
- ![Kết nối](images/06-ket-noi.png)
- ![Cài đặt](images/07-cai-dat.png)

## Bộ cài router

Bộ cài chỉ chọn hồ sơ mới khi chưa có cấu hình NAS, tài khoản/chia sẻ SMB hay dịch vụ SMB khác. Hồ sơ mới dùng Samba 4 ngoài kernel, AES phần mềm và tài khoản dữ liệu `mynas_data` đã khóa đăng nhập. Cấu hình đã tồn tại, kể cả backend legacy chưa đặt, được giữ nguyên; không tự chuyển backend.

Nếu KSMBD hoặc EIP93 đang hoạt động trên thiết bị chưa cấu hình, lượt đầu chỉ chuẩn bị autoload, blacklist trong `/etc/modules.conf` và gỡ liên kết khởi động KSMBD đã xác minh, rồi thoát mã 3. Người dùng cần reboot sạch và chạy lại trước khi cài gói, plugin hoặc tài khoản. Bộ cài không tự dỡ module, dừng dịch vụ hay reboot. SMB chờ đến khi người dùng tạo chia sẻ riêng rồi thêm tài khoản được phép; không tự tạo mật khẩu. Guard của hồ sơ mới chặn mở mapper BitLocker mới nếu EIP93 còn hoạt động, không đóng mapper khỏe đang dùng.

**77 kiểm thử distribution đạt**, không bỏ qua. Trong đó có 23 fixture SMB, 10 fixture crypto, năm bài mapper và bảy bài chạy installer thực trong filesystem tạm. Các trường hợp gồm cấu hình cũ được giữ nguyên, không ghi khi `--check-only`, staging trước mọi thao tác cài gói, không chạy script hậu cài SMB trước khi sẵn sàng, dừng trước cấu hình NAS khi module bất ngờ hoạt động và từ chối trạng thái mơ hồ.

UCI thật trên OpenWrt đã xác nhận trong sandbox: tạo cấu hình mới, dùng save directory riêng để không commit thay đổi không liên quan, rollback cấu hình rỗng thuộc lượt thử và khởi tạo tài khoản dữ liệu khóa cùng database rỗng quyền 0600. Sáu nguồn Ucode biên dịch đạt; harness Samba có 24 xác nhận, kiểm tra RPC/Unicode cũng đạt. Bản sao bộ cài chạy `--check-only` trên NAS thật báo `CHECK_OK`; mã dịch vụ, tiến trình chính, trạng thái backend/crypto và mount không đổi. Thư mục thử được dọn đúng phạm vi. Không cài lại, thay backend hay thử cài mới trên phần cứng trắng.

## APK và gói tải

Android 2.4.30+39 đạt 133 bài Flutter; native AAR dựng lại từ nguồn đã đối chiếu. Manifest [`verification-2.4.30.json`](../../releases/android/verification-2.4.30.json) ghi hai APK đã ký: ARM64 44.655.685 byte, SHA-256 `b6aa7cae329197f004f3b38255d978ca3fd038cb64ebdf46f85a6e0b97fd361e`; x86_64 47.860.249 byte, SHA-256 `cb8542332cf54947a8ff893460060cb4ebb7f382ad970df911452ff65726cc65`. Cả hai giữ signer `826d488dda7a4d91e8e79b647ac08b18ea94e71f42364e280f076c9a20fe9bd1`, tương thích cài đè bản trước.

Bộ nguồn tương ứng tag `khoanas-2026.12.11.1`. `MyNas-Ready.zip` chứa một `MyNas.exe`, APK ARM64 `MyNas-Android.apk`, bộ cài router và giấy phép. APK `MyNas-Android-x86_64.apk` tải riêng. Các tên KhoaNAS cũ là tên tải tương thích có cùng nội dung, không phải nhiều ứng dụng cần cài.

## Giới hạn QA

Samsung vật lý không được kiểm thử vì ADB không thấy thiết bị và không có emulator. Thao tác foreground dừng sau Escape; kiểm thử Windows còn lại gồm mã nguồn, gói EXE, API trạng thái, widget Qt và SMB thật trong môi trường riêng. Không thực hiện cắt điện hoặc reboot mới. Phương án recovery mới chỉ là đề xuất; không có chính sách reboot mới được kích hoạt.
