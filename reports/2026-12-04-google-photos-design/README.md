# My Nas 2.4.25 — thiết kế lại theo trải nghiệm Google Photos

Ngày thực hiện: 04–05/12/2026. Phát hành: 05/12/2026. © Trần Đăng Khoa.

## Tham chiếu trực tiếp trên Samsung

Đã mở Google Photos **8.2.1.1030128190** đang cài trên Samsung A15, màn hình 1080 × 2340, mật độ 450 dpi. Đã thử các màn Ảnh, Bộ sưu tập, Tìm kiếm, nhấn giữ chọn ảnh, trở lại và mở trình xem ảnh. Chỉ xem và chọn tạm để khảo sát giao diện; không xóa/chỉnh sửa/chia sẻ ảnh, không thay đổi sao lưu hoặc tài khoản Google.

Các đặc điểm quan sát và áp dụng:

| Google Photos trên thiết bị | My Nas mới |
|---|---|
| Thanh điều hướng nổi, dạng viên thuốc; tìm kiếm tách bên phải | Ba mục **Ảnh · Bộ sưu tập · Tạo**, nút tìm kiếm riêng |
| Ảnh phủ sát ô; lưới bốn cột trên điện thoại | Lưới sát nhau, thumbnail/thời lượng video; nhóm theo ngày sửa của tệp NAS |
| Thẻ ảnh ngang phía trên | Thẻ **Gần đây**, **Video**, **Yêu thích** dùng ảnh thật đang có trong thư viện |
| Đã ghim, thư mục/bộ sưu tập | **Yêu thích**, **Video**, **Thùng rác**; thư mục trên NAS và lối vào quản lý tệp |
| Nhấn giữ chọn, dấu chọn tròn, bộ đếm phía trên và thao tác phía dưới | Chọn ảnh/video, chọn cả ngày, tải xuống, yêu thích và xóa qua thùng rác |
| Tài khoản mở từ ảnh đại diện | Ảnh đại diện GitHub của chủ app; tài khoản SMB/NAS, Kết nối, Sao lưu, Ổ đĩa, trợ giúp |
| Xem ảnh nền đen, thông tin phía trên, thao tác phía dưới | Vuốt/phóng to, yêu thích, tải xuống, chỉnh sửa, thông tin, xóa; chạm ẩn/hiện điều khiển |

Ảnh chụp Google Photos có dữ liệu cá nhân nên không đưa vào Git/báo cáo công khai. Ảnh minh họa My Nas bên dưới chỉ dùng dữ liệu thử riêng. Một số ảnh đã che ô thông báo Messenger cá nhân bằng hình chữ nhật có nhãn; không dựng lại hoặc sửa nội dung giao diện. Mã kiểm chứng ảnh và vùng che nằm trong [screenshots.json](screenshots.json). Trạng thái “Sao lưu đang tắt” trong ảnh là lúc tạm dừng để kiểm thử.

## Ảnh chụp và hướng dẫn nhanh

| Thư viện ảnh | Chọn nhiều | Tìm kiếm |
|---|---|---|
| <img src="images/photos.png" width="260" alt="Màn Ảnh trên Samsung"> | <img src="images/selection.png" width="260" alt="Nhấn giữ chọn ảnh"> | <img src="images/search.png" width="260" alt="Tìm theo tên"> |
| Chạm ảnh để mở; video có ảnh xem trước và thời lượng. | Nhấn giữ, chọn thêm hoặc chọn theo ngày; thao tác phía dưới. | Chạm kính lúp; tìm trong thư viện đang mở. |

| Bộ sưu tập | Tạo | Tài khoản và cài đặt |
|---|---|---|
| <img src="images/collections.png" width="260" alt="Bộ sưu tập"> | <img src="images/create.png" width="260" alt="Tải lên và tạo thư mục"> | <img src="images/account.png" width="260" alt="Tài khoản và cài đặt"> |
| Mở Yêu thích, Video, Thùng rác hoặc thư mục NAS. | Tải tệp, tạo thư mục, sửa ảnh hoặc mở sao lưu. | Chạm ảnh đại diện để vào Kết nối, Sao lưu và Ổ đĩa. |

| Xem ảnh | Thông tin | Cắt và xoay |
|---|---|---|
| <img src="images/viewer.png" width="260" alt="Trình xem ảnh"> | <img src="images/info.png" width="260" alt="Thông tin tệp"> | <img src="images/editor.png" width="260" alt="Cắt xoay tiếng Việt"> |
| Vuốt đổi ảnh; chạm đúp/hai ngón để phóng to. | Xem tên, vị trí, loại tệp, dung lượng và ngày sửa. | Lưu thành bản riêng cùng thư mục NAS; giữ ảnh gốc. |

| Thùng rác | Video mẫu hoàn tất |
|---|---|
| <img src="images/trash.png" width="260" alt="Ảnh mẫu trong thùng rác"> | <img src="images/video.png" width="260" alt="Video mẫu phát đến hết"> |
| Menu từng mục có Khôi phục và Xóa vĩnh viễn. | Clip thử 30 giây đã tới 0:30/0:30; đây không phải phép đo video lớn hoặc mạng yếu. |

## Cách sử dụng

1. **Kết nối NAS** như trước. Sau khi kết nối, mở màn Ảnh.
2. Mặc định dùng thư mục đích sao lưu đã thiết lập khi host/tài khoản/share khớp. Nếu chưa có cấu hình phù hợp, bắt đầu từ gốc share.
3. Đổi thư viện: **Bộ sưu tập → Xem tất cả**, mở thư mục mong muốn, rồi **Thêm → Thư viện ảnh ở đây**. Ghi nhớ riêng theo NAS/tài khoản/share.
4. Nhấn giữ ảnh để chọn. Chạm vòng tròn cạnh ngày để chọn/bỏ cả nhóm; Quay lại thoát chọn trước. Xóa đưa vào Thùng rác, không xóa bản gốc điện thoại.
5. **Bộ sưu tập → Thùng rác** để khôi phục hoặc xóa vĩnh viễn. Lỗi trùng tên giữ nguyên cả hai bản.
6. Chạm ảnh đại diện để vào **Sao lưu**, **Kết nối NAS** hoặc **Quản lý ổ đĩa**. Trang quản trị vẫn có menu **Quản lý NAS** để đổi nhanh; Quay lại về thư viện.
7. **Tạo** có tải lên, tạo thư mục, mở ảnh để cắt/xoay và thiết lập sao lưu. Nếu chưa mở được thư mục đích, không chạy thao tác ghi vào thư mục khác.

## Phạm vi dữ liệu và chức năng

Đây là thiết kế lại giao diện và thao tác quản lý ảnh trên NAS. Tên/ảnh đại diện/bản quyền vẫn là **My Nas — Trần Đăng Khoa**. App dùng NAS/Tailscale của người dùng; không kết nối dữ liệu ảnh với Google Photos.

Màn Ảnh hiện tập ảnh/video của **thư mục thư viện đã chọn**. Sao lưu hiện hành lưu phẳng, không sinh thêm cây năm/tháng. Ngày nhóm trên NAS là **ngày sửa**, được ghi rõ; chưa có danh mục EXIF xuyên mọi thư mục/share. Yêu thích lưu trên từng điện thoại. Tìm kiếm theo tên/ngày trong nguồn đang xem; chưa có tìm người, khuôn mặt, vật thể hoặc trợ lý AI. Các mục này không được trình bày như đã hoạt động.

Giữ trình phát video có tốc độ, phụ đề, xoay màn hình, phát nền và bộ đệm; giữ trình xem PDF/tài liệu, quản lý BitLocker và sao lưu liên tục. Không thêm lựa chọn độ phân giải không có bản chuyển mã thực tế.

Các sửa lỗi nền, thùng rác và nâng cấp chỉ mục trước khi thiết kế lại có [bằng chứng riêng](../2026-12-04-photos-exploration/README.md).

## Các vấn đề phát hiện trong lượt dùng thật

- Nguồn thư viện trỏ tới thư mục không còn trên NAS: bổ sung kiểm tra thư mục gốc lúc mở thư viện, chuyển về gốc share với thông báo ngắn và nút chọn lại. Nếu thư mục con mất, có “Chọn thư mục khác”. Không chỉ hướng người dùng tới lỗi kết nối khi NAS vẫn truy cập bình thường.
- Khi tìm lịch sử không có kết quả, đổi câu báo thành “Không tìm thấy tệp phù hợp”; không làm người dùng hiểu nhầm toàn bộ lịch sử đang trống.
- Ô video có một nút truy cập rõ tên, hỗ trợ chạm mở và nhấn giữ chọn, kể cả khi có nhãn thời lượng. Đã xác nhận trên APK cuối.
- Bổ sung tiếng Việt cho nhãn Cắt, Xoay, Gốc và Thu phóng của trình chỉnh ảnh; thanh tiêu đề nền đen phù hợp trình xem.

## Kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| Flutter toàn bộ ứng dụng | 118 bài đạt |
| Phân tích mã `lib test` | Không có vấn đề |
| Bố cục mới | Kiểm tra bốn cột, điều hướng, tìm kiếm riêng, nhấn giữ, tài khoản, chế độ tối/chữ lớn |
| An toàn thao tác tạo | Không mở tải lên/tạo thư mục nếu điều hướng đến đích thất bại |
| Nút Quay lại | Đóng hộp thoại, thoát chọn, lùi từng thư mục, rồi trở lại màn Ảnh |
| Khôi phục phiên đọc | Kiểm tra nối lại có nhớ đăng nhập và yêu cầu nhập lại khi không còn mật khẩu |
| Go/Kotlin/SQLite | 38 bài Go đạt, 1 bỏ qua; 20 vòng đóng phiên SMB; 22 bài Kotlin và 3 bài SQLite đạt. Logic native giữ từ đợt 2.4.24, bổ sung nhãn tiếng Việt cho trình sửa ảnh ở 2.4.25 |
| Samsung | Đã cài đè 2.4.25 (2034), giữ tài khoản; thao tác chọn/tìm/xem ảnh và lưu bản sửa đã kiểm tra. APK trên máy khớp SHA-256 bản phát hành; kiểm tra ảnh sửa thành bản riêng, khôi phục ảnh giữ nguyên hash và video mẫu tới hết. Chi tiết trong [validation.json](validation.json) |

[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk). Cài đè cùng chữ ký giữ tài khoản, chỉ mục và thiết lập sao lưu.

Ảnh gốc trước/sau thao tác sửa và khôi phục được đối chiếu SHA-256. Chỉ xóa dữ liệu QA sau khi kiểm tra dấu sở hữu và danh sách tên chính xác; thư mục thử đã được dọn ngày 05/12. Cả hai phân vùng NAS vẫn gắn đọc/ghi.

**Hoàn nguyên sau kiểm thử:** đã nối lại ADB và trả thời gian tắt màn hình Samsung về **30 giây**. Còn chờ mở khóa để bật lại sao lưu tự động đã tạm dừng trong lúc thử. Đây là thiết lập tạm trên máy thử, không phải mặc định cài APK. Có thể tự bật ở **ảnh đại diện → Sao lưu → Tự động sao lưu** (lưu nếu có nút Lưu). Trạng thái cuối được ghi trong validation.json.

## Xác minh phát hành

Đã đẩy lên main và tag [2026.12.05.1](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.05.1). [GitHub Actions](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/actions/runs/47463095968) hoàn tất thành công. Kiểm tra đủ bảy tệp phát hành, mã SHA-256 do GitHub cung cấp khớp bảng checksum; APK, EXE, gói router và trình cài khớp từng byte với gói đã kiểm tra tại máy. APK ARM64 cũng khớp APK cài trên Samsung. Không tải lại toàn bộ ZIP lớn; tính toàn vẹn của ZIP được đối chiếu digest/checksum do CI xuất. Bằng chứng máy đọc: [publication.json](publication.json).
