# My Nas 2.4.24 — thư viện ảnh và khôi phục dữ liệu

Ngày kiểm tra: 04/12/2026. © Trần Đăng Khoa.

## Thay đổi chính và cách dùng

| Thao tác | Cách dùng |
|---|---|
| Duyệt ảnh/video gọn | Trong **Tệp**, mở thư mục rồi chạm biểu tượng **Thư viện ảnh**. Chỉ hiện ảnh/video của thư mục đang mở, nhóm theo ngày sửa của tệp. Chạm **Duyệt tệp** để hiện lại mọi loại tệp |
| Xem ảnh | Chạm ảnh để mở, vuốt trái/phải hoặc dùng nút trước/tiếp. Chạm đúp hoặc dùng hai ngón để phóng to; khi đang phóng to, vuốt di chuyển trong ảnh |
| Đánh dấu yêu thích | Chạm trái tim trong trình xem, hoặc nhấn giữ chọn nhiều ảnh/video rồi chạm trái tim. Lọc **Yêu thích** trong nút lọc cạnh ô tìm kiếm |
| Tìm và sắp xếp | Tìm theo tên, ngày `dd/mm/yyyy` hoặc `yyyy-mm-dd` trong thư mục hiện tại. **Thêm → Sắp xếp** có tên, mới nhất, cũ nhất và dung lượng |
| Xem thông tin/cắt xoay | **Tùy chọn ảnh → Thông tin tệp / Cắt và xoay ảnh**. Lưu ảnh sửa thành bản riêng, giữ ảnh gốc |
| Xóa có thể khôi phục | Chọn mục → Xóa → **Chuyển vào thùng rác**. Chạm **Hoàn tác** trên thông báo, hoặc **Thêm → Thùng rác → Khôi phục** |
| Giải phóng dung lượng | Trong **Thùng rác**, chọn **Xóa vĩnh viễn**, rồi xác nhận riêng. Không có tự dọn sau một số ngày; dữ liệu vẫn chiếm dung lượng cho tới khi xóa vĩnh viễn |
| Xem toàn bộ lịch sử sao lưu | **Sao lưu → Đã sao lưu**. Tìm tên/đường dẫn trong toàn bộ chỉ mục đã hoàn tất, không còn giới hạn tìm ở 50 mục mới nhất; dùng **Xem thêm** để tải trang tiếp |

Yêu thích lưu riêng trên điện thoại, theo tài khoản NAS/share/đường dẫn và phiên bản tệp. Không đồng bộ yêu thích giữa các máy. Thư viện hiện tại dùng **ngày sửa** và ghi rõ “Sửa”; chưa phải danh mục EXIF toàn NAS. Lịch sử sao lưu giữ ngày chụp/quay nếu có, hoặc ngày sửa, không tạo thư mục ngày/tháng mới.

## Lỗi tìm thấy khi thao tác tự do

1. **Lựa chọn bị ẩn:** ở bản 2.4.23, chọn ảnh rồi đổi lọc sang Video vẫn giữ lựa chọn không còn thấy trên màn hình. Đã tái hiện trên Samsung bằng ảnh mẫu. Bản mới khóa các nút có thể đổi tập tệp khi đang chọn; nếu danh sách/yêu thích thay đổi, loại các mục không còn hiển thị khỏi lựa chọn.
2. **Phiên đọc cũ sau NAS khởi động lại:** quan sát danh sách cũ không hiện thư mục mẫu vừa tạo cho tới khi ngắt/kết nối lại. Sau một phiên mới, thao tác tạo ngoài app rồi Làm mới hoạt động. Bổ sung nối lại tối đa một lần cho lệnh đọc nếu còn thông tin đăng nhập; giữ thư mục đang mở. Nếu không còn mật khẩu, trở về trang Kết nối và yêu cầu đăng nhập. Không tự lặp lệnh ghi, xóa hoặc đổi tên.
3. **Lịch sử chỉ hiện 50 mục:** bổ sung truy vấn, phân trang và tìm kiếm toàn bộ chỉ mục. Nâng SQLite từ v2 lên v3, giữ các khóa/timestamp hoàn tất cũ; hỗ trợ tìm tiếng Việt không dấu và ký tự `%`, `_` dưới dạng ký tự thường.
4. **Thùng rác trên NAS thật:** phát hiện ở lượt kiểm thử APK đầu tiên; tệp mẫu đã chuyển đúng vào thư mục dữ liệu nhưng bước đọc dấu định dạng chưa thành công. Đổi sang đọc có giới hạn đúng kích thước metadata; cài lại APK và xác nhận app đọc/hiển thị lại tệp mẫu trong thùng rác trên NAS thật. Giữ nguyên dữ liệu khi lỗi. Kết quả khôi phục tiếp theo ghi trong validation.json.

![Lỗi lựa chọn bị ẩn trước khi sửa](images/hidden-selection-before.png)

![Thư viện ảnh mới trên Samsung](images/photo-library.png)

![Thông tin ảnh mẫu](images/photo-info.png)

## Bảo vệ dữ liệu

- Thùng rác nằm tại `.mynas-trash` trên **đúng share NAS** của tệp. Dữ liệu từ share BitLocker tiếp tục nằm trong phân vùng mã hóa đó; không chuyển sang phân vùng khác hoặc lưu toàn bộ về điện thoại.
- Ghi metadata khôi phục trước khi đổi tên nguyên tử. Nếu phản hồi mạng không rõ, giữ dữ liệu/metadata để kiểm tra, không tự xóa phần có thể đã chuyển.
- Khôi phục từ chối ghi đè tệp/thư mục trùng tên, kể cả khi xuất hiện đồng thời. Đổi tên mục đang ở vị trí cũ trước khi thử lại.
- Xóa vĩnh viễn cần xác nhận riêng. Nếu bị ngắt giữa chừng, giữ thông tin nhận dạng và đánh dấu xóa chưa hoàn tất; không trình bày phần dữ liệu còn lại như bản có thể khôi phục đầy đủ.
- Không nhận nhầm thư mục `.mynas-trash` có dữ liệu của ứng dụng khác; không hiển thị raw exception/mật khẩu cho người dùng.
- Xóa trên NAS không xóa ảnh gốc trên điện thoại. Chỉ mục “đã sao lưu” ghi nhận lần truyền đã hoàn tất, không phải bằng chứng tệp vẫn còn trên NAS sau khi người dùng xóa thủ công. Bản này không tự tải lại các tệp cố ý xóa trên NAS.

## Kiểm thử

Chỉ dùng thư mục riêng có dấu sở hữu `000_MyNas_QA_2424_…`, ảnh màu tổng hợp, TXT và video mẫu. Không xóa/chỉnh ảnh cá nhân; không mở Google Photos trong pha 2.4.24 này; lượt khảo sát giao diện trực tiếp tiếp theo được ghi trong [báo cáo 2.4.25](../2026-12-04-google-photos-design/README.md). Không dùng giả lập và không khởi động lại SMB/router để tạo lỗi trong đợt này.

| Phạm vi | Kết quả |
|---|---|
| Flutter toàn bộ ứng dụng | 113 bài đạt |
| Phân tích `lib test` | Không có vấn đề |
| Kotlin/JVM | 22 bài đạt |
| Go native và máy chủ SMB loopback có xác thực | 38 bài đạt, 1 kiểm tra cần fixture NAS khác bỏ qua |
| Vòng đời phiên SMB | 20 lượt dừng/hết hạn đều nhận xác nhận TREE_DISCONNECT/LOGOFF |
| Nâng cấp SQLite/tìm kiếm/phân trang | 3 bài đạt; dữ liệu cũ được giữ |
| Samsung A15 | Cài đè 2.4.24, versionCode 2033, giữ tài khoản/thiết lập; kiểm tra thực tế ghi trong validation.json |

Phục hồi phiên đọc và lỗi mất mạng/mất phản hồi khi di chuyển/xóa được kiểm thử bằng fault injection trong test, không cố tình ngắt dịch vụ đang phục vụ dữ liệu thật. Không khẳng định đã thử mất điện vật lý; kiểm thử reboot NAS nằm ở [báo cáo riêng](../2026-12-04-nas-boot/README.md).

## Đối chiếu Google Photos

Đối chiếu tài liệu Google hiện hành ngày 04/12/2026; đây là các chức năng tham khảo phù hợp với NAS hiện tại, không phải tuyên bố tương đương toàn bộ Google Photos.

| Chức năng | My Nas sau cập nhật |
|---|---|
| Nhấn giữ chọn nhiều, yêu thích | Có; yêu thích riêng trên từng thiết bị |
| Duyệt ảnh theo thời gian, vuốt/phóng to | Có trong thư mục đang mở; nhóm theo ngày sửa, chưa có danh mục EXIF toàn NAS |
| Thùng rác, khôi phục, xóa vĩnh viễn | Có trên từng share; không tự hết hạn và không xóa bản gốc điện thoại |
| Theo dõi sao lưu và tìm lại | Có lịch sử hoàn tất, tìm tên/đường dẫn toàn chỉ mục, phân trang |
| Cắt/xoay và phát video | Giữ chức năng có sẵn, lưu ảnh chỉnh sửa thành bản riêng |
| Album ảo/chia sẻ album bằng liên kết | Chưa có |
| Nhận diện người/thú cưng, tìm vật thể bằng AI | Chưa có |
| Tìm toàn bộ ảnh trên mọi share theo EXIF | Chưa có; tìm tệp hiện tại giới hạn trong thư mục |

Nguồn chính thức: [Xóa, thùng rác và khôi phục](https://support.google.com/photos/answer/6128858?co=GENIE.Platform%3DAndroid&hl=en), [Collections và Favorites](https://support.google.com/photos/answer/18993146?hl=en), [Tìm ảnh/video và kiểm tra sao lưu](https://support.google.com/photos/answer/6306652?co=GENIE.Platform%3DAndroid&hl=en).

## Cài và cập nhật

[Tải APK Samsung mới nhất](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk). Cài đè bằng cùng chữ ký giữ dữ liệu cũ. Nút/tên gói APK giữ tương thích liên kết tải hiện hành; tên hiển thị ứng dụng là **My Nas**, © **Trần Đăng Khoa**.

Dữ liệu QA dùng tiếp cho thiết kế 2.4.25 đã được dọn ngày 05/12/2026. Tình trạng thiết lập sao lưu sau lượt kiểm thử cuối xem báo cáo 2.4.25.
