# MyNas cho Windows

Bản hiện tại: **1.6.9**, một tệp `MyNas.exe`, bản quyền Trần Đăng Khoa.

[Tải bản phát hành mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas.exe).

Chạy EXE để cài/cập nhật vào hồ sơ Windows và dùng một shortcut MyNas. Tài khoản, mật khẩu đã nhớ và tác vụ được giữ lại. Đóng cửa sổ và thoát ứng dụng ở khay trước khi cập nhật; trình cài không cắt tác vụ truyền đang chạy.

Chế độ VPN MyNas cài thành phần mạng đi kèm khi cần, cấp đường mạng Windows cho ứng dụng và File Explorer. Windows có thể yêu cầu bạn tự xác nhận UAC. Không cần cài riêng ứng dụng Tailscale. Engine riêng trong ứng dụng là phương án dự phòng; riêng chế độ đó không cấp route cho Explorer.

Bản này tự căn cửa sổ trong vùng hiển thị, cuộn nội dung dài và giữ chế độ video toàn màn hình. Bộ kiểm thử dùng cấu hình tạm riêng. Cập nhật không nhầm thư mục chỉ còn dữ liệu sao lưu cũ với một bản cài đang hoạt động.

[Mã nguồn và hướng dẫn dựng](../../software/windows-open-nas/README.md) · [Kiểm chứng 1.6.9](1.6.9/verification-1.6.9.json) · [Báo cáo kiểm thử](../../reports/2026-12-10-final-qa/README.md).

`KhoaNAS-Open.exe` giữ vai trò tên tải tương thích và chứa cùng bản MyNas hiện tại. Bản 1.3.1 trước đó được giữ trong thư mục phiên bản; các bản lịch sử không bị xóa. Các địa chỉ hay khóa riêng không được đóng gói.
