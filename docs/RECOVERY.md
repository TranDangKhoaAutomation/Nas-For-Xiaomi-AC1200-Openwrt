# Phục hồi và firmware

## Trạng thái thiết kế

Phương án phục hồi phân tầng mới là **đề xuất**. Nó chưa được kích hoạt trên router đang vận hành và không tạo chính sách reboot tự động mới. Thiết kế mô tả cách phân biệt lỗi dịch vụ, storage và kernel, giới hạn số lần phục hồi, giữ log và kiểm tra nguồn/phần cứng: [đề xuất resilience](superpowers/specs/2026-12-09-nas-resilience-design.md).

## Thiết bị và firmware tham chiếu

Model đã kiểm chứng trước đây:

- Xiaomi Mi Router 3G
- Board `xiaomi,mi-router-3g`
- Target `ramips/mt7621`
- OpenWrt 25.12.6, kernel 6.12.112

Không dùng firmware hoặc ảnh recovery của model khác. Trước khi flash, xác minh model, bootloader và bố cục phân vùng trên thiết bị; không giả định file firmware đúng chỉ vì tên tương tự. Nếu router không khởi động hoặc đã đổi bootloader/layout, dừng và thu thập trạng thái `/proc/mtd` cùng thông tin bootloader trước khi chọn quy trình TFTP/UART/Breed/programmer. Không flash ngẫu nhiên.

Các ảnh firmware/backup cũ không được tuyên bố là bản sao NAND/OOB bit-for-bit. Dùng gói recovery phù hợp model và hướng dẫn của bản phát hành hiện hành; không khôi phục snapshot lịch sử lên thiết bị hiện tại nếu chưa đối chiếu cấu hình.

## Bảo vệ dữ liệu NAS

Gate ổn định 30 giờ đạt trong lượt QA ngày 10/12; hai phân vùng đọc/ghi ở snapshot cuối. BitLocker vẫn mã hóa và khóa được giữ lại. Không xóa mapper/khóa hoặc chạy sửa NTFS chỉ để xử lý một lỗi truy cập tạm thời. Trước thao tác sửa metadata, đảm bảo có bản sao độc lập và xác định đúng ổ/UUID; phương án recovery mới chưa được thử bằng cắt điện hoặc reboot mới trong QA này.

Xem [trạng thái hiện tại](CURRENT-STATE.md), [báo cáo QA](../reports/2026-12-10-final-qa/README.md) và [hồ sơ Samba ngoài kernel](../reports/2026-12-08-userspace-smb/README.md).
