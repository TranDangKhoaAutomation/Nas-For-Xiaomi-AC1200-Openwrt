# My Nas 2.4.26 — trạng thái sao lưu trên từng ảnh

Ngày: 05/12/2026. © Trần Đăng Khoa.

## Sử dụng

Mở **Ảnh → biểu tượng Ảnh trên điện thoại**, hoặc **Sao lưu → Ảnh trên điện thoại**. Có thể mở từ menu Quản lý NAS khi chưa kết nối NAS; đọc ảnh và trạng thái không chờ Tailscale/SMB.

| Nhãn trên ảnh/video | Ý nghĩa |
|---|---|
| Đã sao lưu, mây xanh có dấu tích | Phiên bản này đã truyền hoàn tất và được ghi trong chỉ mục cục bộ |
| Chưa sao lưu, mây vàng mũi tên | Chưa có bản ghi hoàn tất; được bộ sao lưu tự động xử lý khi nằm trong nguồn đã chọn |
| Đang gửi, mây xanh dương | Đúng phiên bản tệp đang được bộ sao lưu gửi; không ghép theo tên ảnh |
| Ngoài nguồn | Loại ảnh/video này chưa được chọn để tự gửi |
| Chưa thiết lập | Chưa có hồ sơ sao lưu NAS |
| Chưa xác minh | Không có ngày sửa đáng tin cậy, hoặc nguồn đang dùng nhà cung cấp thư mục không thể ghép chắc chắn với MediaStore |

Có lọc Tất cả / Chưa sao lưu / Đã sao lưu, tìm tên trong các trang ảnh đã tải và Xem thêm. Nhấn giữ để chọn; Quay lại bỏ chọn trước. Chạm ảnh xem ngay trên máy, vuốt/phóng to; thông tin có đường dẫn đích đã lưu. Video điện thoại mở bằng trình phát của thiết bị, không tải qua NAS. Quyền truy cập giới hạn của Android được hiển thị rõ; không đọc dữ liệu riêng của app khác.

Ở thư viện **NAS**, tệp có biên nhận sao lưu khớp tài khoản, host, share, đường dẫn, kích thước và ngày sửa được đánh dấu mây xanh. Tệp NAS khác ghi **Trên NAS**, không bị gán nhầm là ảnh chưa sao lưu. Đối chiếu toàn bộ chỉ mục, không chỉ 50 mục lịch sử mới nhất.

## Tự gửi ảnh mới và chống gửi lại

- Giữ cơ chế theo dõi MediaStore/thư mục và quét định kỳ của sao lưu liên tục. Khi có ảnh/video mới, tự đưa vào lượt quét theo điều kiện mạng/pin đã chọn.
- Dùng cùng mã phiên bản trong bộ gửi và giao diện: thiết bị, URI nguồn, kích thước, ngày sửa (hoặc fingerprint khi nguồn không có ngày sửa), cùng đích NAS. Không đổi mã cũ khi nâng cấp.
- Chỉ đánh dấu hoàn tất sau khi truyền, ghi thời gian và đổi tên nguyên tử thành công. Phiên bản đã hoàn tất được bỏ qua ở các lượt sau. Bản gửi dở dùng tệp tạm cũ để gửi tiếp; nếu máy chủ đã hoàn tất trước lúc app ghi chỉ mục, tái sử dụng đường dẫn xác định thay vì tạo bản thứ hai.
- Chỉ mục SQLite nâng v3 → v4 bằng cách thêm chỉ mục tìm đích; giữ mọi khóa hoàn tất và timestamp. Đọc trạng thái không tải ảnh/video qua mạng. Ảnh đã sửa/xóa khỏi MediaStore được kiểm tra lại theo lô, kể cả ở dưới trang đầu, tránh giữ dấu xanh của phiên bản cũ.
- Ảnh đổi kích thước/ngày sửa là phiên bản mới. Bản sao ở URI khác được xem là tệp khác; đây không phải khử trùng lặp toàn thư viện bằng so sánh nội dung/pixel.

Trạng thái “Đã sao lưu” là biên nhận lần truyền đã hoàn tất, dùng được khi NAS ngoại tuyến. Không kiểm tra lại toàn NAS mỗi năm giây. Việc xóa thủ công bản NAS không tự gây tải lại ảnh cố ý xóa; lịch sử hoàn tất không phải xác nhận tệp vẫn còn sau thao tác ngoài app. Giữ nguyên sao lưu một chiều, không xóa ảnh gốc điện thoại.

## Giữ màn hình sáng

My Nas đặt `FLAG_KEEP_SCREEN_ON` khi màn chính ở phía trước và bỏ cờ khi tạm rời app. Áp dụng khi duyệt/xem ảnh/video, kể cả đang tạm dừng; không cần tăng thời gian tắt màn hình của Android. Nút nguồn vẫn khóa máy theo thao tác người dùng.

## Kiểm thử

<img src="images/phone-backup-status.png" width="360" alt="Ba ảnh mẫu trên Samsung có nhãn Đã sao lưu">

| Kiểm tra | Kết quả |
|---|---|
| Flutter toàn app / phân tích mã | 125 bài đạt / không có vấn đề |
| Kotlin của app | 27 bài đạt |
| SQLite v3 → v4 / tra trạng thái ngoài 50 mục mới nhất | 4 bài đạt, giữ 700 bản ghi mẫu và khóa/timestamp cũ |
| Go truyền sao lưu | 3 bài đạt; lượt loopback cần fixture riêng bỏ qua trong lần chạy này |
| Samsung / NAS thật | Ba ảnh mẫu hiện Đã sao lưu; hash từng bản NAS khớp ảnh gốc |
| Quét lại và cập nhật APK | Ba đường dẫn và hash giữ nguyên; không thêm bản trùng |
| Ảnh mới ở nền | Ảnh thứ ba và ảnh thứ tư tự lên NAS; ảnh thứ tư được thêm sau khi bản cuối cài xong và app ở Home |
| Giữ sáng màn hình | Timeout Android 30 giây, giữ-sáng-khi-sạc của hệ thống tắt; sau 53,6 giây cửa sổ My Nas vẫn giữ màn hình, không khóa |
| Rời app | Cờ giữ sáng được bỏ khi về Home; sao lưu nền vẫn có dịch vụ hoạt động |
| APK trên máy | SHA-256 khớp chính xác APK ARM64 đã ghim phát hành |

Dữ liệu thử là bốn JPEG riêng có dấu sở hữu và tên ngẫu nhiên. Đã xóa đúng các hàng MediaStore/tệp mẫu trên điện thoại và đối chiếu hash trước khi xóa bốn bản NAS. Giữ mọi ảnh cá nhân; công tắc sao lưu liên tục vẫn bật. Trả thời gian tắt màn hình về 30 giây và bỏ từ khóa tìm QA. Các biên nhận của lượt thử vẫn là lịch sử truyền đã hoàn tất.

Một lệnh Gradle phạm vi toàn module ban đầu còn chạy bộ Robolectric API 36 của plugin video bằng Java 17 nên bị chặn bởi yêu cầu Java 21+. Bộ **`:app:testDebugUnitTest`** chạy đúng phạm vi ứng dụng đạt 27/27; không thay đổi plugin video trong bản này. Nhật ký và bằng chứng máy đọc được tóm tắt trong [validation.json](validation.json). Không dùng giả lập.

## Phát hành

Đã cập nhật main và [bản 2026.12.05.2](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.05.2). GitHub Actions thành công; đủ bảy tệp tải xuống. APK, EXE, gói router và trình cài khớp checksum của các tệp đã kiểm tra tại máy; APK ARM64 cũng khớp bản cài trên Samsung. ZIP được đối chiếu digest/checksum xuất từ CI, không tải lại toàn ZIP. [Bằng chứng phát hành](publication.json).
