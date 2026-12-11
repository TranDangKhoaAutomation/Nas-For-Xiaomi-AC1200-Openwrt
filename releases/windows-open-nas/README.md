# MyNas cho Windows

Bản Windows trong release 2026.12.11.2: **1.6.10**, một tệp `MyNas.exe`, bản quyền Trần Đăng Khoa. Gói đã qua kiểm thử và đối chiếu SHA-256.

**1.6.10** SHA-256: `ccb35fb47c14f411d02b44e1864b5219a73fc1110f289a9b58f91c2e0d351cd2`. 165 kiểm thử Windows và 22 kiểm tra gói đạt; API ứng dụng báo kết nối/mount. Tác vụ đồng bộ tự động và hồ sơ người dùng được giữ qua cập nhật. Xem [ghi chú phát hành](../../distribution/RELEASE-NOTES.md).

[Tải bản phát hành mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/MyNas.exe).

Chạy EXE để cài/cập nhật vào hồ sơ Windows và dùng một shortcut MyNas. Tài khoản, mật khẩu đã nhớ và tác vụ được giữ lại. Đóng cửa sổ và thoát ứng dụng ở khay trước khi cập nhật; trình cài không cắt tác vụ truyền đang chạy.

Chế độ VPN MyNas cài thành phần mạng đi kèm khi cần, cấp đường mạng Windows cho ứng dụng và File Explorer. Windows có thể yêu cầu bạn tự xác nhận UAC. Không cần cài riêng ứng dụng Tailscale. Engine riêng trong ứng dụng là phương án dự phòng; riêng chế độ đó không cấp route cho Explorer.

Bản này tự căn cửa sổ trong vùng hiển thị, cuộn nội dung dài và giữ chế độ video toàn màn hình. Bộ kiểm thử dùng cấu hình tạm riêng. Cập nhật không nhầm thư mục chỉ còn dữ liệu sao lưu cũ với một bản cài đang hoạt động.

[Mã nguồn và hướng dẫn dựng](../../software/windows-open-nas/README.md) · [Kiểm chứng 1.6.10](1.6.10/verification-1.6.10.json) · [Lịch sử 1.6.9](1.6.9/verification-1.6.9.json) · [Báo cáo QA trước](../../reports/2026-12-10-final-qa/README.md).

`KhoaNAS-Open.exe` là tên tải tương thích; alias 1.6.10 sẽ được tạo từ cùng EXE khi đóng gói release. Bản 1.3.1 và 1.6.9 trước đó được giữ trong thư mục phiên bản; các bản lịch sử không bị xóa. Các địa chỉ hay khóa riêng không được đóng gói.
