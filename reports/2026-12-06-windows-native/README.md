# My Nas Windows 1.2.0 — giao diện Qt theo Windows

06/12/2026 · © Trần Đăng Khoa.

Đã thay lớp tô màu/bo góc riêng bằng **Qt Windows 11 style**, dùng palette và điều khiển chuẩn của Qt trên Windows. Giữ logo GitHub của chủ dự án. Cửa sổ cài đặt gọn hơn, có thể đổi kích thước và có ba tab:

- **Kết nối:** địa chỉ router đã lưu.
- **Chung:** Khởi động cùng Windows và công cụ sao chép/giám sát.
- **Giới thiệu:** My Nas 1.2.0, bản quyền Trần Đăng Khoa.

Công cụ sao chép dùng cùng kiểu điều khiển. Biểu mẫu và trạng thái bằng tiếng Việt; nhật ký nằm trong **Chi tiết**. Người dùng tự chọn nguồn. Robocopy dùng 1/2/4 luồng để xử lý các tệp; giám sát tải cần tài khoản quản trị router qua Tailscale. Windows quản lý phiên SMB khi mở File Explorer.

## Kiểm tra

| Mục | Kết quả |
|---|---|
| Kiểm thử tự động | 17 đạt |
| Thiết lập và phím Enter | Giữ IP/checkbox; Enter lưu; lỗi lưu cho sửa lại |
| Khởi động cùng Windows | Chỉ sửa giá trị của app; giữ lựa chọn khi cập nhật |
| Một phiên | Kiểm tra IPC/khóa tiến trình thật trong thư mục riêng đạt |
| Shortcut | My Nas; chỉ bỏ shortcut cũ khi đích và tham số khớp app |
| Công cụ sao chép | Kiểm tra tham số, giới hạn luồng và số liệu giám sát bằng dữ liệu giả lập |
| EXE | Mã của 5 module nhúng khớp mã nguồn hiện tại |
| Cài trên PC | Hash EXE đã cài khớp bản phát hành; IP và lựa chọn khởi động được giữ |
| Giao diện thật | Đã mở ba tab, công cụ sao chép và Chi tiết trên Windows 11 x64 |

Đã sửa bước đóng gói để dùng cache riêng, làm sạch khi build và đối chiếu bytecode nhúng với mã nguồn. Kiểm tra này bắt được trường hợp EXE có số phiên bản mới nhưng chứa một phần giao diện cũ. File Properties hiển thị My Nas 1.2.0 và bản quyền Trần Đăng Khoa.

[Bằng chứng](verification.json) · [Log kiểm thử](tests.txt) · [Hướng dẫn](../../software/windows-open-nas/README.md).

## Ảnh bản đã cài

![connection](images/connection.jpg)

![general](images/general.jpg)

![about](images/about.jpg)

![transfer](images/transfer.jpg)

![details](images/details.jpg)

## Phạm vi

Lượt này xác minh giao diện, thiết lập, shortcut/khởi động, IPC và đóng gói. Đã kiểm tra màu sáng trên Windows 11; chưa đổi Windows sang màu tối/high contrast. Không đăng nhập router hoặc chạy sao chép dữ liệu thật trong lượt sửa giao diện. EXE chưa ký số.

## Phát hành đã xác minh

[My Nas 2026.12.06.1](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.06.1) có Windows **1.2.0**, Android giữ **2.4.29**. GitHub Actions thành công; 7 tài sản phát hành có digest khớp checksum. Các tài sản ngoài ZIP khớp bản đã kiểm tra cục bộ. ZIP được đối chiếu digest công bố, không tải lại toàn bộ ZIP trong lượt xác minh này. [Bằng chứng phát hành](publication.json).

[Tải EXE](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/download/khoanas-2026.12.06.1/KhoaNAS-Open.exe).
