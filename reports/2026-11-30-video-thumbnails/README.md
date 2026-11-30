# Android 2.4.2 — thumbnail và mở video bằng một chạm

Ngày 30/11/2026. Cập nhật theo yêu cầu: ảnh xem trước nằm ở lưới/danh sách; chạm video thì mở và phát ngay.

## Hành vi

- Lưới và danh sách đều có thumbnail, nhãn Video hoặc thời lượng nếu lấy được. Không yêu cầu đã phát video trước để tạo ảnh mới.
- Mục đang hiển thị chờ 150 ms trước khi yêu cầu dựng ảnh; mục đã rời khỏi cây widget trong khoảng đó không gửi yêu cầu. Future thumbnail được giữ qua các lần dựng lại cùng mục.
- Cache ảnh thành công tối đa 80 mục. Không lưu lỗi tạo ảnh vĩnh viễn; có thể làm mới hoặc vào lại thư mục sau một phút để thử lại.
- Chạm video khởi tạo player và phát luôn. Nếu có ảnh cache hoặc poster cùng tên, ảnh có thể hiện trong lúc khởi tạo; phát không phụ thuộc tải xong ảnh. Không xuất video ra Downloads để xem.
- Giữ tốc độ, phụ đề, chọn chất lượng thực có trong menu ☰ và xoay dọc/ngang.

## Giới hạn dữ liệu đọc cho thumbnail

`PreviewRangeReader` cấp dữ liệu cho [MediaDataSource của Android](https://developer.android.com/reference/android/media/MediaDataSource) và [MediaMetadataRetriever](https://developer.android.com/reference/android/media/MediaMetadataRetriever). Chỉ nhận URL HTTP loopback có token do lõi Go cấp. HEAD lấy kích thước, mỗi GET phải có Range hợp lệ và phản hồi 206/Content-Range đúng.

Mỗi ảnh tối đa 4 MiB payload HTTP, block 64 KiB, cache trong bộ nhớ 8 block, tối đa 80 yêu cầu và thời hạn đọc mạng khoảng 8 giây. SMB có bộ đệm nên tổng dữ liệu mạng có thể lớn hơn payload HTTP. Android có thể trả ảnh sớm hơn; codec không hỗ trợ hoặc cần quá giới hạn thì hiện biểu tượng dự phòng. Thời hạn này ràng buộc truy cập dữ liệu, không phải cam kết mọi decoder của nhà sản xuất dừng CPU trong đúng 8 giây.

Chỉ một worker thumbnail; queue tối đa 12, yêu cầu chờ quá 10 giây được bỏ qua. Đổi share/kết nối/đăng xuất vô hiệu hóa generation cũ và đóng reader thumbnail đang chạy. Video đã mở vẫn dùng luồng HTTP Range bình thường để phát/tua; hạn mức thumbnail không áp vào player.

## Kiểm thử

- 37 bài Flutter đạt: 36 bài toàn bộ và một bài bổ sung xác minh ảnh chậm không chặn tự phát. Gồm lưới/danh sách có thời lượng, chạm mở không tải xuống, tự phát không bấm Phát lần hai, điều khiển tốc độ/phụ đề/chất lượng, xoay và startup Tailscale. Có một bài ảnh báo cáo cũ chỉ render khi bật opt-in.
- Analyze trong `software/android` sạch.
- Sáu bài JVM dùng HTTP server thật: đọc đầu/cuối và cache block, byte budget, máy chủ bỏ qua Range, deadline, đóng reader, URL bên ngoài/URL có thông tin đăng nhập.
- Hai bài Go HTTP Range/tua và thu hồi URL sau ngắt phiên đạt; tám bài đóng gói/hồi quy mapper đạt.

## Build và thiết bị

APK ARM64 và x86_64 đã build release thành công, phiên bản **2.4.2**, versionCode **2010 / 4010**. apksigner xác minh cùng chứng thư cũ, cho phép cài đè giữ dữ liệu. Nguồn Dart/Kotlin trong build khớp repo; thư viện native trong APK khớp AAR vừa dựng sau bước strip của Android.

AAR được dựng lại từ nguồn Go hiện hành, xác minh có đủ API phát video, khám phá thiết bị, hủy kết nối và sao lưu. Đã sửa `native/build.py`: bỏ gomobile init tự kéo gobind@latest, tạo thư mục bootstrap và xác minh cả hai tool đúng phiên bản x/mobile đã ghim trước khi bind. Phụ thuộc Tailscale vẫn 1.104.4.

| APK | SHA-256 |
|---|---|
| ARM64 | `09f3ef1fa2ead2996b050cb683582193eaf16217b6c0f19ec28274e68ea695ee` |
| x86_64 | `1f789fa6aaf4db888c611f15e6561c18386814b7179c0d3a4ff86a82941b299f` |

**Codec Android thực trên LDPlayer đạt:** chạy harness tạm bằng app_process, dùng chính PreviewRangeReader đã biên dịch của app và MediaDataSource/MediaMetadataRetriever Android. Video mẫu Butterfly-209.mp4 của video_player example dài **7.541 ms**, kích thước **2.429.896 byte**; dựng được ảnh **320×180**, chỉ dùng **1 HEAD + 3 GET Range, 196.608 byte payload**. Jar thử và reverse port được dọn; đã đóng máy ảo sau thử. Phép thử codec dùng máy ảo đã bật ADB sẵn; hộp thoại ADB của KhoaNAS-Test không giữ được lựa chọn qua tự động hóa nên đã hủy thay đổi.

Các bài Flutter dùng player giả lập; phép thử LDPlayer xác minh decoder/thumbnail qua harness, không phải toàn bộ luồng SMB/Tailscale của app. Samsung Galaxy A15 chưa xuất hiện qua ADB trong lượt này, vẫn ở bản đã cài 2.4.1. Chưa cài hoặc kiểm thử 2.4.2 trên Samsung/4G; APK mới sẵn để cài đè.

[APK Samsung/ARM64](../../releases/android/KhoaNAS-v2.4.2-arm64-v8a.apk) · [APK LDPlayer x86_64](../../releases/android/KhoaNAS-v2.4.2-x86_64.apk).

## Minh họa giao diện

Ảnh dựng bằng widget test, dùng dữ liệu và ảnh mẫu tự tạo; không phải ảnh thư viện cá nhân hoặc màn hình Samsung.

![Lưới ảnh và video có thumbnail, thời lượng](screenshots/05-media-grid-illustration.png)

[Hướng dẫn video](../../docs/ANDROID-VIDEO.md) · [Nguồn đọc Range](../../software/android/android/app/src/main/kotlin/com/trandangkhoa/nas_client/PreviewRangeReader.kt) · [Test JVM](../../software/android/android/app/src/test/kotlin/com/trandangkhoa/nas_client/PreviewRangeReaderTest.kt).
