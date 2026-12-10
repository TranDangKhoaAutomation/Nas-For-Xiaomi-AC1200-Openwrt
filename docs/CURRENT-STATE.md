# Trạng thái hiện tại — 10/12/2026

## NAS

Gate ổn định 30 giờ **đạt**: 361 mẫu trong 108.230 giây, khoảng cách mẫu tối đa 302 giây. Ở snapshot sức khỏe cuối, router cùng boot và cùng PID/thời điểm bắt đầu của Samba và Tailscale; không có cảnh báo mới. Hai phân vùng `DANGKHOA` và `BITLOCKER` đều đọc/ghi. BitLocker vẫn mã hóa, mapper dùng AES phần mềm 128-bit và khóa được giữ lại.

Mười canary giữa Windows và NAS có SHA-256 khớp; các tệp/thư mục thử đã được dọn. Kết quả là bằng chứng trong khoảng đã quan sát, không phải bảo đảm ổn định vô hạn. Không có cắt điện hoặc reboot mới trong lượt QA này. Xem [báo cáo QA cuối](../reports/2026-12-10-final-qa/README.md) và [hồ sơ Samba ngoài kernel](../reports/2026-12-08-userspace-smb/README.md).

## Windows

My Nas **1.6.9** đã cài và khởi chạy; API của ứng dụng báo đã kết nối và mount share. 156/156 kiểm thử mã nguồn và toàn bộ kiểm tra gói đạt; bốn hồ sơ cấu hình chuẩn giữ nguyên, 18 module sản xuất khớp manifest phát hành. [Manifest Windows](../releases/windows-open-nas/1.6.9/verification-1.6.9.json). Chín kiểm tra hình học cửa sổ đạt; thử nghiệm widget Qt với dữ liệu mẫu bao gồm 1536×816, 1024×600 và hộp thoại 800×480.

Duyệt, thao tác tệp, tải lên/xuống, sao lưu, đồng bộ hai chiều, quét không đổi và ánh xạ ổ tạm đã đạt trên cả hai share thật. Đây là kiểm thử Qt/SMB trong môi trường riêng. Không điều khiển lại cửa sổ foreground sau khi người dùng nhấn Escape; không xem đây là kiểm thử thủ công xuyên mọi ứng dụng Windows.

Trong **Sao lưu**, chọn thư mục nguồn Windows và thư mục đích trong share; có thể chọn số luồng và lịch. Kết nối đã lưu có thể tự kết nối khi My Nas mở. My Nas cài thành phần mạng Windows đi kèm (MyNasNetwork) để cấp route hệ điều hành cho Explorer; không cần cài ứng dụng Tailscale riêng. Bản nâng cấp đã xác minh giữ nguyên tiến trình và payload MyNasNetwork. Dùng tên `mynas` và đường dẫn `\\mynas\DANGKHOA` hoặc `\\mynas\BITLOCKER`. Engine mạng riêng nhúng chỉ là phương án dự phòng cho các kết nối trong app; riêng nó không tạo route cho Explorer.

## Android

Android **2.4.30+39** đạt 133/133 bài Flutter; native AAR được build lại và hai APK ABI đã build, chữ ký nâng cấp được giữ nguyên. Hai APK đã dựng và xác minh; chưa cài trên Samsung trong đợt này. ARM64 SHA-256 `b6aa7cae329197f004f3b38255d978ca3fd038cb64ebdf46f85a6e0b97fd361e`; x86_64 SHA-256 `cb8542332cf54947a8ff893460060cb4ebb7f382ad970df911452ff65726cc65`. Chưa cài hoặc thử trên Samsung/emulator. [Manifest công khai](../releases/android/verification-2.4.30.json).

## Chính sách cài mới router

Chính sách mới đã được triển khai và bảy bài kiểm thử tích hợp toàn luồng đã đạt. Chỉ router được phân loại thực sự pristine (thiếu cấu hình NAS, không có SMB users/shares/listener khác) mới chọn Samba 4, crypto profile `AES phần mềm` và storage `mynas_data` (khóa đăng nhập). Cấu hình hiện có, kể cả backend legacy chưa đặt, được giữ nguyên và không tự migrate. Nếu KSMBD/EIP93 đang hoạt động, lượt đầu chỉ thiết lập blacklist/autoload và gỡ liên kết boot KSMBD đã xác minh rồi thoát mã 3; cần reboot sạch và chạy lại trước khi cài package/plugin/tài khoản. Router mới để `setup_pending`: tạo share riêng và SMB account do người dùng thực hiện; không tự tạo credentials. Guard chỉ chặn mở volume BitLocker mới khi EIP93 hoạt động trong flow fresh. Chưa khẳng định cài mới trên router thật đã được xác minh. Chi tiết kiểm tra trong [báo cáo QA](../reports/2026-12-10-final-qa/README.md).

## Cấu hình và phục hồi

Kiểm thử sao lưu được cô lập khỏi cấu hình thật trong cả hai checkout. Một lịch fixture có nguồn tạm không còn tồn tại được sao lưu rồi tắt; không xóa nhật ký và không sửa các tác vụ thật trong Control Center.

Thiết kế phục hồi mới hiện là **đề xuất**, chưa kích hoạt chính sách reboot mới. Không khẳng định đã thử cắt điện, thay ổ hoặc phục hồi firmware trong đợt này. Xem [Recovery](RECOVERY.md) và [báo cáo QA](../reports/2026-12-10-final-qa/README.md).

Tên NAS dùng cho truy cập Windows/Explorer hiện là `mynas`; hướng dẫn cũ dùng `openwrt` không còn là tên hiện hành. Tham khảo [truy cập từ xa](REMOTE-ACCESS.md), [cài đặt](INSTALL.md) và [lịch sử báo cáo](../reports/).
