# Báo cáo My Nas tích hợp cho Windows

Cập nhật: 9/12/2026. Đây là báo cáo kiểm chứng cho My Nas 1.3.0 Windows x64; mỗi kết quả được gắn với đúng bản build hoặc bản cài đã kiểm tra.

## Dùng My Nas

My Nas có giao diện Qt 6 với bốn thẻ: **Tệp tin**, **Sao lưu**, **Kết nối** và **Cài đặt**. Tailscale được tích hợp riêng trong My Nas cùng native helper đóng gói; để dùng Tệp tin và Sao lưu, không cần cài thêm ứng dụng Tailscale, Windows service hay VPN adapter.

1. Chạy `KhoaNAS-Open.exe` để cài/cập nhật theo tài khoản Windows hiện tại và mở ứng dụng.
2. Trong **Kết nối**, nhập địa chỉ NAS và thông tin SMB. Chọn Tailscale trong My Nas hoặc LAN. Với Tailscale, đăng nhập qua trình duyệt nếu được yêu cầu rồi chọn **Kết nối NAS**.
3. Chọn share, rồi mở **Tệp tin** hoặc **Sao lưu**.
4. Để mở bằng File Explorer, Windows cần có route tới NAS qua LAN hoặc Tailscale Windows. Tailscale tích hợp trong My Nas không tạo route cho Explorer.

Để cập nhật, đóng My Nas hoàn toàn, kể cả biểu tượng ở khay hệ thống, rồi chạy EXE mới. Việc này tránh cửa sổ đang mở từ chối cập nhật và tránh mất nội dung biểu mẫu chưa lưu.

![Thẻ Tệp tin; danh sách được đánh dấu là dữ liệu minh họa](images/files-demo.png)

Ảnh này dùng tên mẫu ANH-MAU và nhãn **Dữ liệu minh họa**, không phải nội dung NAS thật. Ảnh trạng thái chưa kết nối và ba thẻ còn lại:

- ![Tệp tin khi chưa kết nối](images/files-disconnected.png)
- ![Thẻ Sao lưu](images/backup.png)
- ![Thẻ Kết nối](images/connection.png)
- ![Thẻ Cài đặt](images/settings.png)

## Bằng chứng build và gói cuối

Bản build cuối được ghi trong `work/mynas-windows-integrated-130/build-verification.json`: EXE SHA-256 `94926cfcc4c07df09e98342efe3aa6df2ff380ffac6b752424d38ce937288d2c` (69,856,079 byte). Native helper SHA-256 `c532c1df365742aeaf0f971fe8b2d991ad1e86caa197700356f131b8e92820be` (23,112,192 byte, Go 1.27.3); 111 mã nguồn được băm và xác nhận không đổi trong lúc build. Bản build này gồm sửa thời gian chờ router RPC từ 10 lên 35 giây, vượt deadline native 30 giây.

`package-smoke.json` xác nhận cùng EXE hash `94926c…` và đạt cả 7 kiểm tra gói: engine native, bốn trang, trang kết nối lần đầu, PDF renderer, Qt Multimedia và engine thoát sạch. `go-tests.json` xác nhận hai Go package `nasnet` và `cmd/mynas-desktop` đều đạt. Lần chạy Windows gần nhất đạt 78 kiểm thử trong 8,324 giây. Đây là kết quả build/package/test, không xác nhận đăng nhập hay SMB tới NAS riêng tư.

## Bản cài đã kiểm tra

Bản EXE cuối SHA-256 `94926cfcc4c07df09e98342efe3aa6df2ff380ffac6b752424d38ce937288d2c` đã được cài trên PC lúc **02:36 ngày 09/12/2026 (GMT+7)**, sau khi Windows khởi động lại. Hash của EXE đã cài trùng bản build và đường tải trên main. Ứng dụng chấp nhận đóng an toàn trước cập nhật; danh sách host, lựa chọn khởi động, Windows adapters và Tailscale service được giữ nguyên. Đối chiếu lệnh khởi động xác nhận đường dẫn cài chuẩn, một shortcut Start Menu và thiết lập chạy cùng Windows vẫn bật.

Bản ghi `work/mynas-windows-integrated-130/installation-verification.json` lưu kết quả cập nhật này. Trạng thái ghi nhận là `NeedsLogin`, chưa kết nối và chưa mount. SMB end-to-end qua private tailnet với NAS thật chưa được kiểm chứng; lần đăng nhập Tailscale của người dùng vẫn còn chờ.

## Video và phạm vi còn lại

`work/mynas-video-http-smoke-20261208.json` ghi nhận player với fixture tổng hợp cục bộ: 7 khung hình hợp lệ, seek 5.250 ms, thời lượng 30,166 ms (khoảng 30 giây), HTTP GET trả 206 và player báo `NoError`. Đây không phải video từ NAS; không đo hiệu năng NAS và không xác minh phát liên tục 30 giây.

Kiểm tra UI dùng Qt in-process; tự động hóa giao diện Windows native không khả dụng trong môi trường này (Node assets báo OS error 3), nên chưa có thao tác thủ công xuyên các ứng dụng Windows. Kiểm tra ổn định NAS 30 giờ vẫn là hoạt động riêng chưa có kết luận hoàn tất.
