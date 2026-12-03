# My Nas 2.4.18 — giao diện và sao lưu tiếp nối

03–04/12/2026 · Bản phát hành 2026.12.03.2 · © Trần Đăng Khoa.

**My Nas** là tên hiển thị mới ở biểu tượng, màn khởi động, tiêu đề và thông báo phát/sao lưu. **Trợ giúp** có phiên bản, bản quyền Trần Đăng Khoa và giấy phép các thư viện. Cài đè giữ dữ liệu và phiên Tailscale cũ. Liên kết/tên tệp phát hành cũ được duy trì cho cập nhật.

## Sao lưu: nhận biết đã xong và tiếp tục phần còn thiếu

- Giữ chỉ mục hoàn tất qua nâng cấp, bổ sung lịch sử bằng chuyển đổi SQLite tại chỗ. Tệp chưa hoàn tất không được đánh dấu xong; lần quét sau bỏ qua phiên bản đã ghi nhận và tiếp tục các tệp còn lại.
- Bản mới lưu thẳng tại `<thư-mục-đích>/<tên>_<mã-phiên-bản>.<đuôi>`, không tạo thư mục thiết bị/năm/tháng. Mã phiên bản dựa trên nguồn, ID, dung lượng và ngày sửa; nguồn thiếu ngày sửa dùng hash nội dung.
- Nhận lại tệp hoàn tất hoặc `.part` ở bố cục cũ khi cần, tránh tạo bản trùng chỉ vì đổi cấu trúc thư mục. Dữ liệu cũ giữ vị trí cũ; không tự di chuyển/xóa hàng loạt.
- Bản mới giữ ngày sửa nguồn trên NAS. Ngày chụp/quay được lưu trong chỉ mục khi Android cung cấp; thiếu thì ghi rõ **Sửa**, không lấy ngày tải lên làm ngày chụp. Nội dung ảnh/video được truyền theo dữ liệu nguồn Android cho phép đọc.
- **Sao lưu → Đã sao lưu** hiện số phiên bản đã ghi nhận ở nơi lưu hiện tại và 50 mục hoàn tất gần nhất; bấm mục để xem tên, ngày, dung lượng và đường dẫn. Mục lịch sử không tự bật hoặc thay thiết lập sao lưu.

![Minh họa lịch sử sao lưu — dữ liệu mẫu](images/illustration-backup-history.png)

## Giao diện toàn ứng dụng

| Trang | Thao tác |
|---|---|
| Tệp | Chọn chia sẻ, xem số mục/dung lượng, đổi lưới/danh sách bằng một nút. Menu ⋮ có Tạo thư mục/Tải lên; menu cạnh từng tệp có thao tác riêng. |
| Thư mục | Bấm một cấp trong đường dẫn để về cấp đó, ngôi nhà về gốc. Mũi tên trên tiêu đề hoặc Quay lại Android lùi một cấp. Vào thư mục mới từ đầu; quay lại giữ vị trí cuộn. |
| Ổ đĩa | Danh sách phân vùng, dung lượng và trạng thái. Bấm hàng xem thông tin/UUID/tự gắn; menu theo trạng thái để gắn/mở khóa/tháo gắn. Giữ xác nhận tháo gắn. |
| Kết nối | Hàng trạng thái và bộ chọn NAS Material. Một nút Kết nối/Ngắt kết nối. Mật khẩu có nhãn Hiện/Ẩn. |
| Sao lưu | Một công tắc chính, nguồn toàn thư viện hoặc thư mục tự chọn, lịch sử hoàn tất và thiết lập nâng cao thu gọn. |
| Chung | Material 3 sáng/tối theo hệ thống, thành phần Material tiếng Việt, tiêu đề dài rút gọn và thanh tệp gọn khi xoay ngang. |

| Kết nối | Tệp |
|---|---|
| ![Minh họa kết nối](images/illustration-connection.png) | ![Minh họa tệp](images/illustration-files.png) |

| Ổ đĩa | Sao lưu tối |
|---|---|
| ![Minh họa phân vùng](images/illustration-disks.png) | ![Minh họa sao lưu](images/illustration-backup-dark.png) |

![Minh họa ngang](images/illustration-files-landscape.png)

Các ảnh trên có nhãn **MINH HỌA · DỮ LIỆU GIẢ LẬP**, được render từ chính widget. IP/tài khoản/dung lượng/UUID là mẫu, không chứng minh thao tác ổ thật đã đạt.

## Kiểm thử tự động

| Kiểm tra | Kết quả |
|---|---|
| Flutter | 60 bài đạt, gồm lịch sử/ngày, điều hướng/giữ cuộn, menu, chọn đúng UUID, sao lưu, kết nối và các hành vi video cũ |
| Phân tích | `flutter analyze --no-pub lib test`: không vấn đề |
| SQLite | 2 bài đạt: chạy DDL thực trên dữ liệu v1, giữ khóa và thời điểm hoàn tất, tạo schema lịch sử mới |
| Go | Đạt: nội dung/thời gian gốc, bố cục phẳng, nhận lại bản cũ/gửi dở, không tạo bản trùng, không công bố hoàn tất khi lưu metadata thất bại |
| Android JVM | 16 bài; lệnh bỏ các tác vụ đóng gói Flutter asset của debug để tránh khóa thư mục trên Windows. APK release đã dựng đủ asset thành công. |
| Bố cục | Bốn tab, Giới thiệu, thông tin phân vùng, lịch sử, sáng/tối, chữ 200% và ngang 892×412 |
| Phát hành | ARM64 cho Samsung và x86_64 cho LDPlayer; phiên bản 2.4.18, ARM64 code 2027; hash trong validation.json và distribution/release.json |

## Luồng sao lưu trên giả lập

Trên **LDPlayer 9, Android 9/API 28 x86_64**, dùng APK release và SMB có tài khoản riêng, chỉ lắng nghe loopback trên máy thử. Không dùng thông tin đăng nhập NAS thật trong bộ thử.

Ảnh giả lập được lấy trước lần thu gọn chiều cao hộp lịch sử cuối cùng. Phần bố cục sau đó được kiểm tra bằng widget và trên Samsung; không mở lại giả lập theo yêu cầu của người dùng.

1. Tệp JPEG mẫu có ngày chụp năm 2021 được Android quét vào thư viện. Sao lưu hoàn tất, SHA-256 khớp nguồn và giữ ngày sửa.
2. Tệp nằm trực tiếp trong thư mục đích; lịch sử hiện ngày chụp/quay. Quét lần hai ghi nhận 0 tệp mới, chỉ mục và thư mục đích có đúng một bản.
3. Bật sao lưu liên tục, đưa app về nền, đăng ký JPEG mới qua MediaStore như ứng dụng máy ảnh tạo ảnh. App tự phát hiện và gửi; lịch sử có hai mục hoàn tất, cả hai tệp khớp nội dung gốc. Broadcast quét tệp của giả lập không tự lập chỉ mục ổn định, nên bước tạo mẫu dùng MediaStore trực tiếp.
4. Kiểm thử SMB riêng nhận lại `.part` 64 KiB và gửi tiếp đúng byte đến cuối. Kiểm thử mô phỏng ghi lỗi trên tệp thật cũng đạt. Lượt mất kết nối Tailscale thật trên Samsung chưa thử trong đợt này.

Đợt thử phát hiện và sửa lỗi `SQLiteOpenHelper` chưa hỗ trợ `AutoCloseable` trên Android cũ, cùng tình trạng nút Sao lưu ngay kế thừa lịch chờ sau lỗi. Bấm tay nay thay lượt đang chờ để thử lại ngay, giữ điều kiện mạng/pin và lượt truyền đang chạy.

| Một ảnh hoàn tất | Ảnh mới khi app ở nền |
|---|---|
| ![LDPlayer: một ảnh](images/emulator-backup-history.png) | ![LDPlayer: ảnh mới](images/emulator-background-backup.png) |

## Samsung thật

Đã cài đè APK cuối 2.4.18 (code 2027) qua ADB không dây trên Samsung A15. Đã kiểm tra Giới thiệu/tên/bản quyền, mở cả bốn tab và trang Đã sao lưu trên máy thật; có 619 mục được ghi nhận. Không lặp lại lượt gửi ảnh mẫu trên Samsung trong lần này; luồng truyền được xác minh bằng bộ thử độc lập trước đó.

![My Nas 2.4.18 và bản quyền trên Samsung](images/samsung-about-2418.png)

Lượt giao diện 2.4.17 đã xác minh My Nas/bản quyền, mở DANGKHOA từ xa qua Tailscale, lưới/danh sách, menu tệp, đi hai cấp và quay lại bằng đường dẫn/mũi tên. Ảnh dưới là **2.4.17**, trước khi thêm lịch sử sao lưu 2.4.18:

| Samsung: thư mục mẫu | Samsung: Giới thiệu |
|---|---|
| ![Ảnh thật 2.4.17](images/samsung-files-grid.png) | ![Bản quyền trên 2.4.17](images/samsung-about.png) |

Chưa thử quản trị/gắn/tháo/mở khóa ổ thật trong lượt này. Chưa đo lại phát video dài hoặc mô phỏng mất mạng trên Samsung; các kiểm thử hồi quy player vẫn đạt. Bộ chuyển mã/router và thuật toán stream không đổi.

## Dọn dữ liệu thử

Đã xóa đúng hai tệp mẫu và dùng rmdir cho các thư mục thử trên NAS. Đã trả thời gian tắt màn hình về 30 giây. Hồ sơ sao lưu thật được giữ qua cài đè. Giả lập thử nghiệm đã dừng, quyền root/ADB của cấu hình máy thử được trả về giá trị ban đầu. Theo yêu cầu chỉ dùng Samsung, không khởi động lại giả lập để xóa trạng thái thử bên trong app; bản chụp thiết lập cũ vẫn được giữ ngoài Git. Máy chủ SMB loopback thử nghiệm đã dừng.

## Cài và dùng

1. [Tải APK Samsung hiện hành](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/latest/download/KhoaNAS-Android.apk) để cài đè, không gỡ bản cũ.
2. Mở **My Nas**, vào **Sao lưu → Đã sao lưu** để xem lịch sử. Tệp mới được tự thêm khi đủ quyền và điều kiện đã chọn.
3. Bản mới nằm trực tiếp trong thư mục đích. Lịch sử ghi ngày chụp/quay nếu có; thiếu thì dùng ngày sửa với nhãn riêng.
4. Trong Tệp, dùng đường dẫn/mũi tên để quay lại; chọn ⋮ để tạo thư mục hoặc tải lên. Trợ giúp hiển thị **My Nas · 2.4.18 · © Trần Đăng Khoa**.

[Hướng dẫn Android](../../software/android/README.md) · [Sao lưu và giới hạn Android](../../docs/ANDROID-BACKUP.md) · [Xem tệp](../../docs/ANDROID-FILES.md).
