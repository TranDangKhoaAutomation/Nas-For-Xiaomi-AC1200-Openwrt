# Báo cáo kiểm thử My Nas trên Samsung và Windows

> **Trạng thái: ứng dụng đã kiểm thử và fixture QA riêng đã được dọn.** APK sạch My Nas 2.4.32+41 cài trên Samsung, tự kết nối, tải ảnh cùng/khác chia sẻ, phát video và giữ thiết lập người dùng. Báo cáo ghi rõ phạm vi và giới hạn các phép thử.

## Thiết bị và phạm vi

- Điện thoại: Samsung SM-A155F, Android 16, ABI ARM64.
- Bản ứng dụng đang thử: My Nas 2.4.32+41, mã phiên bản 2041. Cài đè bằng `install -r`; tài khoản, thiết lập và chỉ mục sao lưu cũ được giữ.
- APK sạch ARM64 đã cài: 44.876.137 byte, SHA-256 `e002867df00115001065ddf2176ee7aa1b720b42db09d6c31c9535daeff50ab7`.
- APK x86_64: 48.087.517 byte, SHA-256 `5e6b5920b6a802444f3485a637068d71b5813a37a33b29aa7b147babe9fb7bd3`. Cả hai ABI đều mang mã phiên bản đúng và chung chứng thư SHA-256 `826d488dda7a4d91e8e79b647ac08b18ea94e71f42364e280f076c9a20fe9bd1`; x86_64 được xác minh gói nhưng chưa chạy trên giả lập hoặc thiết bị thật.
- Bản sạch qua `flutter analyze lib test`; bộ Flutter 148/148 đạt, gồm hai kiểm thử tích hợp `NasApp` cho tải cùng chia sẻ và đổi chia sẻ. Kiểm thử Kotlin 37/37 đạt trong 11 bộ. APK sạch giữ mã 2041 và được cài đè không xóa dữ liệu.
- Chứng thư APK giống bản đang cài. Quyền đọc metadata vị trí ảnh được khai báo và đã cấp trong app.
- Các ảnh trong báo cáo là ảnh chụp giao diện bằng fixture tổng hợp; không dùng hình ảnh cá nhân.

## Kết quả đã xác nhận trên điện thoại

### Cài đặt và kết nối

Cài bản mới giữ hồ sơ người dùng và chỉ mục cũ. App tự kết nối lại NAS qua Tailscale; màn quản lý kết nối hiển thị trạng thái Tailscale đã kết nối và nút **Ngắt kết nối**. Thiết lập nhớ đăng nhập vẫn bật. Lịch tự sao lưu được bật lại theo chế độ **Khi có ảnh mới · Chất lượng gốc**, đích DANGKHOA/Albums; bốn luồng truyền vẫn được giữ. Chỉ mục tăng từ 342 lên 492 trong giai đoạn thử vì app đã gửi các ảnh đang chờ; lịch sử không bị đặt lại hoặc xóa. Máy không đổi cài đặt thời gian tắt màn hình hay xoay màn hình.

### Sao lưu giữ nguyên tên và dữ liệu ảnh

Dùng ảnh JPEG tổng hợp có EXIF và vị trí GPS giả lập (0°N, 0°E). Tệp sao lưu giữ nguyên basename, kích thước 11.122 byte, SHA-256 `273daf9323b725c3d1e517d721ff335649b2ed71209117a449bf7852a252e7d6`, EXIF `DateTimeOriginal` và GPS. Thời gian sửa trên NAS khớp nguồn. Tệp JSON cạnh bản sao giữ đường dẫn tương đối nguồn, tên gốc, MIME, kích thước, thời gian sửa, SHA-256 và cờ cho biết bản ảnh gốc có thể đọc được. Android Samsung DocumentsUI đã lưu ảnh tải xuống với thời gian sửa theo lúc tải; provider không áp dụng gợi ý thời gian sửa nguồn. Bytes ảnh gốc và EXIF/GPS vẫn khớp. Vì vậy không khẳng định mtime của tệp tải về được giữ qua bộ chọn Android.

Khi thay nội dung rồi giữ nguyên tên, bản thứ hai (11.106 byte, SHA-256 `ec9bde092a57383c52eacc2a9668ee4090621ffa8bba829630cf8545b9911def`) được lưu trong `MyNas-versions/<mã-nội-dung>/` cùng basename ban đầu. Bản đầu vẫn nguyên vẹn; cả hai JSON metadata đều có mặt. Đây xác nhận giữ hai phiên bản nội dung khác nhau mà không ghi đè hoặc thêm hash vào tên ảnh. Khi Android MediaStore không cung cấp ngày chụp, JSON ghi `takenMillis: 0`; ngày chụp nhúng trong EXIF vẫn giữ nguyên trong byte gốc.

### Thư viện lấy ảnh từ nhiều nguồn NAS

Đã chọn một thư mục trong chia sẻ DANGKHOA và một thư mục trong BITLOCKER. Gallery đọc được bốn ảnh mẫu với đúng ảnh thu nhỏ thuộc từng chia sẻ. Chạm ảnh mở trực tiếp trình xem. Ảnh thu nhỏ dùng đường dẫn tệp cục bộ theo hợp đồng hiện tại.

APK sạch đã tự kết nối NAS trên Galaxy A15 và thử tải qua Samsung DocumentsUI ở cùng chia sẻ và khác chia sẻ. Ảnh JPEG được lưu đúng basename, 11.122 byte; SHA-256, EXIF `DateTimeOriginal` và GPS tổng hợp khớp. Ảnh PNG từ BITLOCKER giữ đúng basename, 3.595 byte và SHA-256. Sau khi tải xong, trình duyệt NAS trở về DANGKHOA/Albums. Android không giữ mtime nguồn khi lưu qua SAF như mô tả ở trên. Một hạn chế giao diện nhỏ còn lại: sau khi remount chia sẻ tạm, tab con của Bộ sưu tập trở về Ảnh.

![Lưới ba cột của thư viện hiển thị ảnh mẫu từ hai nguồn NAS](images/android-two-source-gallery.png)

![Bộ chọn Samsung lưu tệp trong thư mục fixture QA trên điện thoại](images/android-source-download-picker.png)

### Hủy tác vụ và giao diện video

Tắt sao lưu khi một lượt đang chuyển đã dừng lượt đó, không đổi PID tiến trình app và không tạo native crash mới. Dòng trạng thái chuyển sang **Đã dừng • tự sao lưu đã tắt**. Sau phép thử, tự sao lưu đã được bật lại. Chỉ mục tăng trong giai đoạn này do các ảnh đang chờ thực sự được xử lý; không đặt lại hoặc xóa lịch sử người dùng.

Trên APK sạch 2.4.32, clip QA dài 2:10 được quan sát tiếp tục phát từ mốc 0:07 đến 0:28. Thử menu cho thấy tốc độ 1,0×, phụ đề tắt, phát nền tắt và thông tin tệp; điều khiển chất lượng chưa được cung cấp. Trong lượt trước cùng bản, video dài 2:10 đã tới cuối; tại các ảnh chụp 0:33, 1:22 và 2:00 điều khiển toàn màn hình đã ẩn trong lúc video vẫn chạy. Đây là các điểm quan sát riêng, không phải ghi nhận liên tục mạng hoặc khung hình. Thoát toàn màn hình trở về dọc và đóng video trở về đúng thư mục QA. Đã chọn phụ đề SRT nhưng chưa xác nhận chữ phụ đề hiển thị.

Các luồng trước đó trên 2.4.31 xác nhận mở ảnh, thông tin, cắt thành bản mới giữ ảnh gốc; xem TXT, PDF nhiều trang và DOCX; tua, tốc độ 1,5×, toàn màn hình và phát nền.

### Các luồng khác trên Samsung

Trên bản 2.4.31 trước đó đã thử chọn nhiều, chuyển lưới/danh sách, quay lại thư mục, xem ảnh/video, thông tin tệp, cắt ảnh thành bản mới giữ nguyên ảnh gốc, mở TXT/PDF nhiều trang/DOCX, tải lên/xuống tệp mẫu, đổi tên, tạo thư mục và hoàn tác xóa trong thư mục QA. Đây là lịch sử kiểm thử trước bản 2.4.32, không được tính là kiểm thử lại tất cả các luồng trên APK sạch cuối.

## Kiểm tra đọc/ghi hai phân vùng qua Windows

Đã ghi rồi flush/fsync và đọc lại 1 MiB dữ liệu tổng hợp trên từng phân vùng SMB. Hash sau đọc khớp nội dung đã gửi trên cả DANGKHOA và BITLOCKER; hai tệp thử nghiệm do lượt này tạo đã được xóa chính xác sau lần đối chiếu thứ hai. Tổng thời gian mỗi lượt round-trip là 5,922 và 7,438 giây, gồm ghi, flush và đọc; đây không phải phép đo tốc độ thuần. Lần kiểm tra sức khỏe cuối ghi uptime 67,74 giờ, cùng boot ID, NTFS3 cả hai phân vùng ở chế độ đọc/ghi, khoảng 76 MB RAM khả dụng và không có cảnh báo kernel.

## Windows My Nas 1.6.10

- Bản đã cập nhật vào đường dẫn cài đặt đang dùng và khởi chạy được: 1.6.10, 87.174.463 byte, SHA-256 `ccb35fb47c14f411d02b44e1864b5219a73fc1110f289a9b58f91c2e0d351cd2`.
- MyNas Network giữ nguyên tiến trình đang chạy; IPC báo đã kết nối và đã gắn ổ. Tác vụ đồng bộ tự động hai phút vẫn bật. Các hash của cấu hình, lịch sao lưu, ledger và hồ sơ trước/sau giống nhau.
- Bộ kiểm thử Windows: 165 đạt. Kiểm tra gói đóng băng: 22/22 đạt. Các thay đổi gồm cache hash cho tệp không đổi, tiến độ giai đoạn/tệp/byte, hủy lượt và trạng thái đồng bộ bền vững.
- Phép thử tự đồng bộ dùng thư mục QA được cấp quyền và I/O SMB Windows thật:

| Lượt | Kết quả | Thời gian | Đọc để tính hash |
| --- | --- | ---: | ---: |
| Tệp ban đầu | Gửi 65.536 byte | 4,578 giây | 262.144 byte |
| Tệp mới khi app đang chạy | Gửi 49.152 byte | 3,734 giây | 196.608 byte |
| Quét lại khi không đổi | Không sao chép | 0,860 giây | 0 byte |

SHA-256 ở máy và NAS khớp cho hai lượt truyền. Đây là mẫu nhỏ trên mạng/thiết bị kiểm tra, không phải cam kết tốc độ của thư viện lớn. Đợt xác minh này không chạy một lượt đồng bộ toàn bộ dữ liệu IOT thật.

## Kiểm tra bộ cài

Bộ kiểm thử đóng gói/router trên Windows: 77 bài, 67 đạt và 10 bỏ qua do yêu cầu môi trường; không có bài thất bại. Các phép thử bỏ qua không được tính là đã xác minh trên router thật.

## Dọn thử nghiệm và giới hạn phạm vi

Đã xóa bốn thư mục fixture thuộc QA trên hai phân vùng, một tệp cũ từ bố cục thử nghiệm, hai thư mục fixture trên Samsung và 14 bản ghi MediaStore do tác vụ tạo. Bằng chứng xác nhận dữ liệu media người dùng không bị đụng tới. Hai nguồn NAS tạm dùng cho thử nghiệm đã gỡ; thư viện NAS chọn lại DANGKHOA/Albums. Thiết lập sao lưu tự động đang bật, đích DANGKHOA/Albums và ledger được giữ nguyên.

Các phép thử Windows SMB đọc/ghi 1 MiB ở mỗi phân vùng đã xác nhận hash khớp rồi xóa chính xác từng tệp thử. Đây là xác minh đọc/ghi mẫu; thời gian round-trip không phải benchmark thông lượng. Những lượt xem video và duyệt ảnh không được giám sát liên tục ở mức gói mạng, nên không kết luận rằng không có gián đoạn ngắn ngoài các mốc đã quan sát.

## Hình minh họa từ fixture tổng hợp

![Mở trình sửa ảnh](images/android-image-editor.png)

![Xem trước ảnh](images/android-image-preview.png)

![Cắt ảnh](images/android-image-cropper.png)

![Phát video toàn màn hình](images/android-video-fullscreen.png)

![Video fixture đang phát ở mốc hai phút](images/android-video-at-two-minutes.png)
