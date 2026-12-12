# My Nas 2.4.33 — Android

**2.4.33:** Albums ưu tiên thumbnail JPEG nhúng, cache riêng trên điện thoại tới 2.048 mục/64 MiB và hai lượt tải ảnh có giới hạn. Ảnh đã cache hiện trước hàng đợi; metadata bổ sung chờ sau ảnh. Tải lên thủ công ưu tiên băng thông, sau đó tự tiếp tục thumbnail. [Thay đổi và kiểm thử](../../reports/2026-12-12-android-albums/README.md).

**2.4.32:** chọn ổ và thư mục NAS để gom ảnh/video vào một thư viện; quét có giới hạn và tự tìm mục mới trong các nguồn đã chọn.

**2.4.31:** kết nối NAS hiển thị mã chẩn đoán đã lọc và ghi dấu `MYNAS_CONNECT_ERROR` an toàn để hỗ trợ tìm lỗi mà không ghi thông tin đăng nhập, địa chỉ hoặc đường dẫn.

**2.4.30:** cải thiện bố cục Bộ sưu tập khi bật cỡ chữ lớn; hàng mục gợi ý tự tăng chiều cao và tên mục giữ tối đa hai dòng.

**2.4.29:** chia một tệp thành các đoạn truyền song song, dùng chung giới hạn 1–4 luồng cho sao lưu, tải lên và tải xuống. [Cách dùng và kiểm thử](../../reports/2026-12-05-single-file-ranges/README.md).

**2.4.26:** trạng thái sao lưu trên từng ảnh điện thoại, tự nhận ảnh mới và giữ chỉ mục chống gửi lại. [Cách dùng và kiểm thử](../../reports/2026-12-05-backup-badges/README.md).

© Trần Đăng Khoa. Tên mới được dùng ở biểu tượng ứng dụng, màn khởi động, tiêu đề, thông báo và Giới thiệu. Cài đè giữ tài khoản, Tailscale và thiết lập sao lưu cũ.

**2.4.26:** giao diện **Ảnh · Bộ sưu tập · Tạo**, thanh điều hướng nổi, tìm kiếm riêng, chọn nhiều và trình xem ảnh mới, sau khi dùng trực tiếp Google Photos trên Samsung. Chạm ảnh đại diện để vào Kết nối, Sao lưu và Ổ đĩa. Có thùng rác, khôi phục, yêu thích và lịch sử sao lưu có tìm kiếm. [Hướng dẫn và kiểm thử có hình](../../reports/2026-12-04-google-photos-design/README.md).

**2.4.23:** dọn phiên SMB khi dừng và hết lượt sao lưu: gửi lệnh đóng thư mục chia sẻ, kết thúc phiên rồi mới đóng kết nối; xóa phiên hết hạn khỏi danh sách. [Nguyên nhân, số liệu và ảnh kiểm thử Samsung](../../reports/2026-12-04-smb-session-cleanup/README.md).

**2.4.20:** sao lưu mới lưu thẳng vào thư mục đích, giữ ngày sửa gốc và thông tin ngày chụp/quay khi Android cung cấp. Mục **Đã sao lưu** có lịch sử; chỉ mục cũ được giữ để tiếp tục và tránh gửi lại. Bản cũ hoặc gửi dở ở bố cục năm/tháng được nhận lại.

**2.4.17:** thanh đường dẫn bấm được để về thư mục cha/gốc; có nút Quay lại trên thanh tiêu đề. Vào thư mục mới cuộn từ đầu, quay lại giữ vị trí cũ. Một nút chuyển lưới/danh sách; menu **⋮ → Tạo thư mục / Tải lên**. Ổ đĩa dùng danh sách phân vùng, bấm xem thông tin và **⋮** để gắn/mở khóa/tháo gắn. Hộp thoại, giấy phép và thành phần Material được Việt hóa. [Ảnh và kiểm thử](../../reports/2026-12-03-app-interface/README.md).

**2.4.16:** thêm sao lưu liên tục có thông báo, phiên SMB riêng, tự phát hiện ảnh mới và tự nối lại/gửi tiếp khi mất mạng. Bấm Ngắt kết nối ở trang Kết nối không tắt sao lưu. Chọn **Sao lưu → Thiết lập sao lưu → Liên tục**, bật tự động rồi lưu. Android có giới hạn chạy nền; vẫn giữ lịch dự phòng khi dịch vụ tạm dừng. [Hướng dẫn](../../docs/ANDROID-BACKUP.md).

**Video:** giữ bộ đệm SMB thích ứng từ 64 KiB lên tối đa 1 MiB; đặt timeout đọc HTTP Media3 thành 60 giây để chờ phản hồi Range chậm qua NAS/Tailscale thay vì lỗi sau timeout mặc định khoảng 8 giây. Flutter vẫn giới hạn khởi tạo và tích đủ đệm trong 60 giây; hiển thị tiến trình trong lúc chờ. Toàn màn hình ẩn điều khiển sau 3 giây không thao tác khi đang phát, tạm dừng hoặc đã kết thúc, chạm một lần hiện nút, chạm lần sau phát/tạm dừng; chạm đúp tua ±10 giây. Khi thoát toàn màn hình trả về hướng của trang trước đó; đóng video khôi phục hướng duyệt tệp theo chế độ khóa/tự xoay của Android. [Hướng dẫn video](../../docs/ANDROID-VIDEO.md).

Ứng dụng Material 3 bằng Flutter, dùng logo GitHub của TranDangKhoaAutomation.
Ảnh dùng lưới, Bộ sưu tập và Tạo dùng thẻ/nút Material, sáng/tối theo hệ thống; chọn thiết bị bằng hộp thoại Android quen thuộc. Trang Sao lưu có một công tắc chính, không yêu cầu mở các thẻ lớn để bật/tắt.
Tailscale và SMB nằm trong tiến trình ứng dụng qua Go/gomobile; không cần cài ứng dụng
Tailscale riêng, không tạo Android VPN và không chuyển lưu lượng của ứng dụng khác.

## Sử dụng

**Kết nối:** chỉ có một nút: Kết nối NAS khi chưa nối, Ngắt kết nối khi đã nối. Ngắt NAS không đăng xuất Tailscale hoặc dừng sao lưu nền.

**Quay lại:** trong thư mục con, nút/cử chỉ Quay lại của Android lùi một cấp; hộp thoại hoặc trang xem tệp đóng trước. Đang tải thư mục thì không gửi chồng nhiều yêu cầu. Ở thư mục gốc mới dùng hành vi thoát thông thường của Android.

**Video:** thumbnail và thời lượng video ở cả lưới/danh sách; tự tạo ảnh mới bằng các đoạn Range có giới hạn rồi cache. Chạm video là mở và phát ngay, không có bước bấm Phát thứ hai. Toàn màn hình theo chiều video và có nút xoay; tốc độ, phụ đề, thông tin tệp, lặp, âm thanh và lấp đầy nằm trong **⚙**. Xem [hướng dẫn video](../../docs/ANDROID-VIDEO.md).

**Mở ứng dụng:** phiên Tailscale đã lưu được khôi phục qua màn hình chờ trước khi vào app; khi đã đăng xuất, chưa có phiên hoặc dùng trong nhà thì mở giao diện chính ngay. Backend báo NeedsLogin cũng thoát màn hình chờ để đăng nhập. Quá 20 giây chưa sẵn sàng có Thử lại/Vào ứng dụng. Khôi phục Tailscale độc lập với cấu hình SMB; các yêu cầu start/status đang chờ được gộp, không xếp thêm nhiều yêu cầu. Native cập nhật giao diện mạng khi đổi IP/capabilities hoặc trở lại app.

1. Trong **Kết nối**, chọn **Từ xa → Đăng nhập Tailscale** và tự xác thực trên trình duyệt.
   Đây là thiết bị Tailscale riêng của app; quản trị viên tailnet có thể cần duyệt thiết bị.
2. Chọn router từ danh sách thiết bị Tailscale. Nếu chưa có IP, danh sách tự mở sau khi kết nối; có thể dùng nút tìm thiết bị. Danh sách chỉ gồm các peer app được phép nhìn thấy, không quét dải IP hoặc tự xác nhận thiết bị đó là NAS. Nhập tài khoản/mật khẩu SMB rồi nhấn **Kết nối NAS**.
   Trong mạng nhà có thể chọn **Trong nhà** và dùng IP LAN, không cần Tailscale.
3. **Tệp** lấy danh sách share thật từ router. Hỗ trợ duyệt, tạo thư mục, đổi tên,
   xóa tệp/thư mục có xác nhận, tải lên và tải xuống qua bộ chọn tệp Android. Chuyển lưới/danh sách, xem ảnh/video trực tiếp, thumbnail và thời lượng video. TXT/Markdown/CSV/JSON/log/mã nguồn đọc ngay trong app; PDF có chuyển trang/phóng to; âm thanh có phát/tạm dừng/tua. Ảnh có nút cắt/xoay rồi lưu bản JPEG mới, giữ ảnh gốc.
4. **Ổ đĩa** dùng tài khoản LuCI riêng để xem phân vùng, gắn/mở khóa hoặc tháo gắn.
   Mật khẩu BitLocker được hỏi khi router chưa có khóa đã lưu. Ổ mới được nhận theo UUID.
5. **Sao lưu**: chọn Toàn bộ ảnh và video, cấp quyền Android một lần, đặt nơi lưu và chọn Liên tục hoặc Theo lịch. Có thể dùng nguồn thư mục tự chọn. Mặc định tắt; lưu cấu hình lần đầu, sau đó dùng một công tắc để bật/tắt. [Hướng dẫn đầy đủ](../../docs/ANDROID-BACKUP.md).

Liên kết `smb://IP/SHARE` từ LuCI chỉ điền địa chỉ, không tự đăng nhập hoặc nhận mật khẩu
qua URL. App chỉ nhận IPv4 LAN hoặc Tailscale. Chế độ từ xa gọi trực tiếp TCP netstack của tsnet, không
tự chuyển sang mạng hệ thống nếu Tailscale chưa sẵn sàng.

Trạng thái Tailscale ở vùng dữ liệu riêng của app và bị loại khỏi Android Backup.
SMB chỉ lưu mật khẩu bằng Android Keystore khi chọn **Nhớ đăng nhập**; mật khẩu quản trị
không được lưu. Phiên LuCI chỉ nằm trong bộ nhớ. Gỡ app/xóa dữ liệu sẽ xóa kết nối đã lưu;
thiết bị Tailscale cũ có thể cần xóa riêng trong bảng quản trị tailnet.

Sao lưu liên tục dùng foreground service dataSync và phiên SMB riêng; Android WorkManager 2.11.1 giữ lịch dự phòng và tác vụ theo thay đổi nội dung. Không làm mất phiên xem tệp. Tệp tạm có thể gửi tiếp sau gián đoạn; hoàn tất mới đổi tên. Cấu hình sao lưu mã hóa AES-GCM bằng Android Keystore. Lịch có thể bị Android lùi; không chạy sau force-stop cho tới khi mở lại app. Sao lưu một chiều, không xóa ảnh điện thoại hoặc đồng bộ xóa. Chỉ mục đã hoàn tất không tự kiểm tra lại nếu người dùng xóa bản sao trên NAS.

Media dùng HTTP 127.0.0.1 có token ngẫu nhiên, hỗ trợ Range/HEAD/seek; đổi share/ngắt kết nối thu hồi URL. Cache thumbnail được dọn theo giới hạn 2.048 mục và 64 MiB; mã hóa không biến URL thành đường dẫn công khai. Video/HEIC phụ thuộc codec Android. Tệp tải lên không ghi đè tệp trùng tên; tải lên thủ công bị hủy có thể còn tệp chưa hoàn tất.

Bấm tệp để xem trước; **Tải xuống** là thao tác riêng trong menu hoặc trang xem. Tệp chưa hỗ trợ (như DOC/XLS/PPT nhị phân cũ hoặc ZIP) hiện thông báo và nút tải, không tự tải. Văn bản hiển thị tối đa 256 KiB đầu, hỗ trợ UTF-8 và UTF-16 có BOM; HTML/XML được đọc như văn bản, không chạy nội dung web. PDF tối đa 32 MiB/2000 trang, dùng PdfRenderer của Android: app cần đọc PDF vào cache riêng để dựng trang, không yêu cầu chọn nơi lưu và xóa cache khi đóng. Âm thanh/video dùng codec có trên Android.
Đăng nhập root chỉ dùng với router có module `nas.disks` trong repo này. Không mở SMB ra WAN.

## Build từ mã nguồn

Mã nguồn hiện hành là thư mục này; `apps/android` và APK v1 là bản lịch sử.
Toolchain đang dùng: Flutter 3.47.2/Dart 3.13.2, JDK 17, Android SDK 36, NDK 28.2.13676358,
Go **1.27.3**, gomobile/gobind **v0.0.0-20261011034528-197770444867**,
Tailscale **1.104.4**. Phiên bản được ghim trong `native/go.mod` và `native/build.py`.

Đặt `JAVA_HOME`, `ANDROID_HOME`, `ANDROID_NDK_HOME` và thêm Go 1.27.3 vào `PATH`, sau đó:

```powershell
cd native
go test ./nasnet
python build.py
cd ..
flutter pub get
flutter analyze lib test
flutter test
.\android\gradlew.bat -p android :app:testDebugUnitTest
flutter build apk --release --split-per-abi --target-platform android-arm64,android-x64
```

`native/build.py` biên dịch AAR cho arm64-v8a và x86_64. AAR/cache không được commit.
Script xác minh phiên bản gomobile/gobind đã ghim; không gọi `gomobile init` vì bước đó cài lại gobind@latest và có thể thay bản ghim.
APK được tạo trong `build/app/outputs/flutter-apk/`. Bản arm64 dành cho điện thoại phổ biến;
x86_64 dùng cho LDPlayer. Android tối thiểu 8.0/API 26. Cấu hình hiện dùng khóa ký thử nghiệm
cục bộ của Android; muốn phát hành lâu dài cần thiết lập khóa ký riêng ngoài Git.

Lõi nhúng dùng [tsnet](https://tailscale.com/docs/features/tsnet) và
[go-smb2](https://github.com/hirochachacha/go-smb2/tree/v1.1.0).
Không nhúng auth key dùng chung hoặc thông tin đăng nhập vào mã nguồn/APK.

## Kết nối chậm hoặc xoay mãi

Luồng Kết nối NAS có nút Hủy, thông báo bước đang chạy và giới hạn toàn bộ 35 giây; mỗi bước native tối đa 15 giây. Kết quả trả muộn sau hủy không tự khôi phục phiên. Tailscale báo router online không có nghĩa cổng SMB truy cập được. Xem [kiểm thử và probe mạng 31/10](../../reports/2026-10-31-android-connection/README.md).

## Kiểm thử và giới hạn

**2.4.2:** kiểm thử Flutter xác minh thumbnail/thời lượng trong cả lưới và danh sách, chạm mở không tải xuống, tự phát khi vào player. Test JVM dùng HTTP server thật kiểm tra đọc đầu/cuối, tái sử dụng block cache, byte budget, máy chủ bỏ qua Range, deadline, đóng reader và URL ngoài loopback. [Báo cáo mới](../../reports/2026-11-30-video-thumbnails/README.md). Các kiểm thử/lịch sử Tailscale và phép thử chuyển mã MT7621 nằm trong [báo cáo 2.4.1](../../reports/2026-11-30-startup-and-streaming/README.md); HLS/chuyển mã theo yêu cầu chưa được triển khai.


**2.4.0:** analyze sạch; 28 kiểm thử Flutter đạt (27 chức năng và một bài tạo ảnh báo cáo opt-in). Các bài trình phát dùng giao diện nền tảng giả lập để kiểm tra điều khiển, chuyển bản giữ vị trí/thiết lập, lỗi đổi chất lượng, phụ đề và màn hình hẹp/ngang. Chưa thử bản 2.4.0 trên Samsung hoặc NAS/4G thật vì điện thoại không kết nối USB trong lượt này. Xem [báo cáo 30/11](../../reports/2026-11-30-video-player/README.md).

**2.3.2:** đã cài đè lên Samsung và thử TXT tiếng Việt, PDF hai trang, WAV và định dạng chưa hỗ trợ trực tiếp trong UI. Flutter có 20 bài đạt; xem [báo cáo xem trước và ảnh Samsung](../../reports/2026-11-28-file-preview/README.md). Bấm tệp được hỗ trợ để xem; chỉ bấm Tải xuống khi muốn lưu ra thiết bị.

Kiểm tra lại ngày **28/11/2026**: analyze và các kiểm thử tự động đạt; lõi app gửi/nhận dữ liệu đúng với router thật trên share thử trong RAM. Đã cài đè 2.3.1 lên Samsung và xác nhận duyệt DANGKHOA qua Tailscale nhúng. Điện thoại ở cùng LAN; chưa kiểm chứng 4G, media/codec và sao lưu nền trên Samsung. Xem [báo cáo và ảnh kiểm thử mới](../../reports/2026-11-28-android-retest/README.md).

Xem [báo cáo 2.3](../../reports/2026-10-30-android-2.3/README.md) và [bản sửa 2.3.1](../../reports/2026-10-31-android-connection/README.md). Native: 13 kiểm thử đạt, một SMB tích hợp bỏ qua vì không có fixture. Flutter: 12 kiểm thử chức năng đạt, thêm một test tạo ảnh opt-in. Kiểm tra tiếp tục tệp dùng filesystem fixture, không thay cho kiểm thử mạng SMB thật. Chưa xác minh sao lưu nền, codec và tốc độ với NAS thật/4G trong lần này.


## Tìm, lọc và chọn nhiều tệp

Trong **Tệp**, gõ vào **Tìm trong thư mục** để tìm tên ở thư mục đang mở. Nút lọc cạnh ô tìm chọn loại tệp. Nhấn giữ một mục hoặc mở **⋮ → Chọn nhiều**, rồi tích các mục cần dùng. **Chọn tất cả** chọn những mục đang hiển thị theo tìm kiếm/bộ lọc.

Nút tải trong chế độ chọn dùng một lần chọn thư mục đích trên Android; chọn các tệp để tải (mở thư mục để chọn tệp bên trong). Tệp trùng tên được thêm số, tệp đã có được giữ nguyên. Nút xóa hỏi xác nhận; nếu chọn thư mục, xác nhận bao gồm cả dữ liệu bên trong. Không thể hoàn tác xóa. Quay lại một lần bỏ chế độ chọn.

Trong màn hình chọn nơi lưu, chọn một thư mục con hoặc tạo thư mục mới. Android không cho cấp cả gốc bộ nhớ hoặc gốc Download cho app qua bộ chọn thư mục.

Lỗi kết nối tạm thời được thử lại một lần với phiên mới. Nếu vẫn lỗi, kiểm tra mạng/Tailscale/SMB rồi kết nối lại. [Báo cáo Samsung 2.4.20](../../reports/2026-12-04-file-tools/README.md).
