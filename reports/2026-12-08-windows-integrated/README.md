# Báo cáo My Nas tích hợp cho Windows

Cập nhật: 9/12/2026. Bản build và bản cài cuối đã kiểm tra là **My Nas 1.3.1 Windows x64**. Các kết quả dưới đây gắn với hash cụ thể của bản này; ảnh có ghi phiên bản 1.3.0 được chú thích riêng.

## Dùng My Nas

My Nas có giao diện Qt 6 với bốn thẻ: **Tệp tin**, **Sao lưu**, **Kết nối** và **Cài đặt**. Tailscale được tích hợp riêng trong My Nas cùng native helper đóng gói; để dùng Tệp tin và Sao lưu, không cần cài thêm ứng dụng Tailscale, Windows service hay VPN adapter.

1. Chạy `KhoaNAS-Open.exe` để cài/cập nhật theo tài khoản Windows hiện tại và mở ứng dụng.
2. Trong **Kết nối**, chọn Tailscale trong My Nas hoặc LAN. Với kết nối từ xa, đăng nhập Tailscale trong trình duyệt trước; sau đó nhập địa chỉ NAS, tài khoản/mật khẩu SMB rồi chọn **Kết nối NAS**.
3. Chọn share, rồi mở **Tệp tin** hoặc **Sao lưu**.
4. Để mở bằng File Explorer, Windows cần có route tới NAS qua LAN hoặc Tailscale Windows. Tailscale tích hợp trong My Nas không tạo route cho Explorer.

Để cập nhật, đóng My Nas hoàn toàn, kể cả biểu tượng ở khay hệ thống, rồi chạy EXE mới. Việc này tránh cửa sổ đang mở từ chối cập nhật và tránh mất nội dung biểu mẫu chưa lưu.

Ảnh giao diện cài thực tế 1.3.1 trên Windows:

![Cài đặt My Nas 1.3.1](images/native-131-final-settings-20261209.jpg)

![Hộp thoại giấy phép bốn thẻ với thông báo Go/Tailscale đã đóng gói](images/native-131-final-licenses-go-20261209.jpg)


Ảnh 1.3.0 bên dưới ghi lại các thao tác Tệp tin/Sao lưu trước bản sửa giấy phép; các màn hình này không đổi trong 1.3.1:

- ![Tệp tin khi chưa kết nối, ảnh My Nas 1.3.0](images/native-files-disconnected-20261209.jpg)
- ![Thẻ Sao lưu, ảnh My Nas 1.3.0](images/native-backup-20261209.jpg)
- ![Cảnh báo khi mở Sao lưu lúc chưa kết nối, ảnh My Nas 1.3.0](images/native-backup-disconnected-warning-20261209.jpg)

Ảnh Tệp tin với dữ liệu tên mẫu ANH-MAU là dữ liệu minh họa, không phải nội dung NAS thật:

![Danh sách được đánh dấu là dữ liệu minh họa](images/files-demo.png)

## Bằng chứng build và gói cuối

Bản 1.3.1 được ghi trong [`build-verification.json`](evidence/build-verification.json): EXE SHA-256 `7ec17e7aedf0d4f46318db75c67b35d127d0ea9f045eb07ae9c7b24548911ad5` (**69,856,688 byte**). Native helper SHA-256 `c532c1df365742aeaf0f971fe8b2d991ad1e86caa197700356f131b8e92820be` (23,112,192 byte, Go 1.27.3). 111 tệp nguồn được băm và xác nhận không đổi trong lúc build. Hash native giống bản đã kiểm tra trước; thay đổi 1.3.1 là giao diện Qt, không đổi mã Go.

[`package-smoke.json`](evidence/package-smoke.json) xác nhận đúng EXE hash trên và đạt cả 7 kiểm tra gói: native engine, bốn trang tích hợp, trang kết nối lần đầu, PDF renderer, Qt Multimedia và engine thoát sạch. [`windows-tests.json`](evidence/windows-tests.json) ghi nhận **79/79 kiểm thử đạt**, không lỗi hay bỏ qua. Hai native Go packages đã đạt ở lần kiểm tra trước ([`go-tests.json`](evidence/go-tests.json)); native helper không thay đổi hash trong build 1.3.1 này.

## Bản cài và giao diện Windows đã kiểm tra

EXE 1.3.1 đã cài trên PC sau khi khởi động lại Windows; hash bản cài trùng hash bản build. [`installation-verification.json`](evidence/installation-verification.json) xác nhận danh sách host, lựa chọn khởi động, Windows adapters và Tailscale service được giữ nguyên; đường khởi động chuẩn và một shortcut Start Menu vẫn có.

Lần kiểm tra đầu bằng giao diện Windows dùng My Nas 1.3.0 sau khi công cụ native UI hoạt động lại sau reboot: đã mở bốn thẻ chính, đổi Tệp tin giữa dạng danh sách/lưới rồi khôi phục, và kiểm tra thông báo Sao lưu khi chưa kết nối. Lần kiểm tra trên **bản cài 1.3.1** xác nhận phiên bản và bản quyền, hộp thoại giấy phép mở ngay trong My Nas với đủ bốn thẻ, hiện được notices Go/Tailscale thực tế trong gói, nút **Đóng** đóng hộp thoại và ứng dụng trở lại thẻ Kết nối. Không có cửa sổ chọn ứng dụng ngoài. [`native-ui-verification.json`](evidence/native-ui-verification.json) lưu kết quả và hash của ảnh; ảnh trong phần trên ghi rõ ảnh 1.3.0 hay 1.3.1.

Sau lượt Windows cập nhật và khởi động lại lúc 10:22 ngày 9/12, bản cài 1.3.1 được kiểm tra lại: bốn thẻ và cửa sổ giấy phép hoạt động; phiên bản, bản quyền và nội dung Go/Qt hiển thị đúng. Công cụ mở app từng chọn nhầm bản 1.2.0 nằm trong thư mục riêng của Windows; bản cũ được giữ dưới tên sao lưu. Mở lại theo cùng cách sau đó chỉ hiện bản chính 1.3.1. Không đổi mã ứng dụng hay thiết lập người dùng. Xem [bằng chứng kiểm tra sau cập nhật Windows](evidence/post-pc-update-native-ui-verification.json).

Trạng thái cài hiện tại là `NeedsLogin`, chưa kết nối và chưa mount. Không tự động hóa đăng nhập Tailscale; SMB end-to-end qua private tailnet với NAS thật vẫn chưa được kiểm chứng. Kiểm tra UI không thay đổi thiết lập toàn cục Windows. Bản 1.3.1 được phân phối qua [đường tải EXE trực tiếp từ main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/windows-open-nas/KhoaNAS-Open.exe). Gói `latest` vẫn là bản phát hành trước trong khi lượt NAS 30 giờ chưa hoàn tất.

## Video và phạm vi còn lại

[`video-http-smoke.json`](evidence/video-http-smoke.json) ghi nhận player với fixture tổng hợp cục bộ: 7 khung hình hợp lệ, seek 5.250 ms, thời lượng 30,166 ms (khoảng 30 giây), HTTP GET trả 206 và player báo `NoError`. Đây không phải video từ NAS; không đo hiệu năng NAS và không xác minh phát liên tục 30 giây.

Kiểm tra ổn định NAS 30 giờ vẫn đang chờ kết luận. Kiểm chứng build/package/UI không xác nhận đăng nhập hay SMB tới NAS riêng tư.
