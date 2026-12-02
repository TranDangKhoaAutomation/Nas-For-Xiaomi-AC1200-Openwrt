# Kiểm thử Samsung và hướng dẫn — Khoa NAS 2.4.5

Kiểm thử ngày 01/12/2026; hoàn tất lượt phát nền/tắt màn hình ngày 02/12/2026, GMT+7. Thiết bị: Samsung Galaxy A15 (SM-A155F), NAS Xiaomi MT7621, kết nối SMB qua Tailscale nhúng trong app. APK được cài đè, giữ cấu hình và thông tin đăng nhập đã lưu. Tất cả ảnh bên dưới dùng tệp mẫu riêng; không đưa ảnh/video/tài liệu cá nhân, mật khẩu hoặc mã ghép đôi vào báo cáo.

## Kết quả kiểm thử

| Hạng mục | Kết quả và phạm vi |
|---|---|
| Flutter analyze | Sạch |
| Flutter | 42 ca; toàn bộ đạt, gồm ca đệm, điều khiển khi đang đệm, kết thúc/tua lại, phát nền, Office, kết nối và sao lưu |
| JVM native | 14 bài đạt: 6 HTTP Range, 8 Office; reader/Office trong bản cuối khớp nguồn đã kiểm thử |
| Go | Toàn bộ package nasnet đạt; thêm hồi quy HEAD không đọc payload, Range nhỏ tối đa 64 KiB, tăng buffer và đặt lại khi tua |
| Đóng gói/router | 8 bài đạt; bảo vệ phiên Tailscale và mapper BitLocker được giữ |
| Samsung: cài đè | ARM64 cùng chữ ký cũ; APK đã cài được đối chiếu byte với APK release trong lượt 2.4.5 |
| Video mẫu 7,54 giây | Ba lượt ghi màn hình 24 giây đều đến 0:07/0:07; kiểm tra các khung hình không thấy vòng xoay trở lại giữa lượt phát |
| Thời gian mở mẫu | Khoảng 4 giây trong các lượt ghi; là số đo của đường truyền/lượt thử này, không cam kết cho mọi video/mạng |
| Sau khi hết/tạm dừng | Vòng xoay được ẩn; giữ đúng nút Phát/Tạm dừng. Có ca hồi quy tự động; Samsung bản cuối đã thử hết clip → tua về 0:00, giữ tạm dừng và nút Phát |
| Phát nền | Đạt: Home, Phát/Tạm dừng/Dừng, giữ vị trí khi pause, service/wakelock được dọn |
| Tắt màn hình | Đạt ngày 02/12: màn hình vật lý OFF ở cả hai lần đo; video tiến thêm 7 giây |
| Office | DOCX, XLSX, PPTX, ODT, ODS, ODP đều hiển thị nội dung trên Samsung ở 2.4.4; class đọc Office giữ nguyên trong 2.4.5. Đã thử lại DOCX tiếng Việt trên 2.4.5 |
| PDF/TXT | PDF dựng trang và chuyển 1/2 → 2/2; TXT tiếng Việt đọc trong app. PDF được thử lại trên 2.4.5 |
| Backup qua NAS thật | Gửi bằng phiên SMB sao lưu riêng, đọc lại và đối chiếu byte, bỏ qua bản trùng, giữ nguồn; phiên duyệt tệp vẫn hoạt động |
| Dọn fixture SMB | Tài khoản/share thử trên RAM đã xóa; hash tài khoản, credential DB và cấu hình SMB ban đầu giữ nguyên |
| Ổ đĩa/NAS | Kiểm tra đọc: DANGKHOA và BitLocker đang rw, SMB chạy; lượt này không chạy lại installer hay sửa metadata NTFS |

Kiểm thử backup trên NAS là kiểm thử lõi gửi dữ liệu thật, không phải chứng minh lịch WorkManager đã tự sao lưu Camera cá nhân qua 4G. Lịch và thư mục ảnh cá nhân chưa được bật thay người dùng. Lượt này chưa kiểm tra 4G độc lập, video dài hàng giờ hoặc mọi codec/thiết bị. APK x86_64 đã build/xác minh chữ ký; kiểm thử runtime 2.4.5 tập trung vào Samsung, kết quả LDPlayer 2.4.2 là lịch sử.

## Lượt kiểm thử cuối ngày 02/12

Giữ nguyên APK 2.4.5 đã phát hành, không thay APK cùng số phiên bản. Trên Samsung thật, clip 7,54 giây phát hết rồi tua về 0:00/0:07; app giữ trạng thái tạm dừng và nút Phát, không còn vòng xoay.

Ở clip mẫu nền 30 giây bật lặp, sau khi về Home, vị trí tăng từ 9.414 lên 15.414 ms. Tạm dừng giữ nguyên 17.417 ms ở hai lần đo cách nhau 2 giây. Phát tiếp rồi tắt màn hình bằng nút nguồn: màn hình vật lý đều OFF ở lần đo sau 1 giây và sau thêm 5 giây; vị trí phát tăng từ 18.630 lên 25.630 ms. Dừng bằng điều khiển media xóa service và giải phóng wakelock. Đây là phép thử ngắn trên máy thật, chưa phải phép thử Doze nhiều giờ.

Các lượt trước bị gián đoạn bởi sự kiện đánh thức màn hình (nút nguồn/gesture/biometric trong nhật ký hệ thống), nên không được tính là đạt. Lượt cuối giữ máy yên và đạt. Không tắt hay thay đổi ứng dụng khác trên điện thoại. [Số đo đã loại thông tin riêng](background-check-20261202.json).

Đã trả thời gian tự tắt màn hình về 30 giây, đóng player thử và xóa đúng các tệp/thư mục mẫu do lượt này tạo trên NAS. Thông tin đăng nhập và dữ liệu cá nhân được giữ nguyên.

![Samsung bản cuối: tua về đầu sau khi hết clip, giữ nút Phát](screenshots/07-rewind-final-245.png)

## Vì sao phải sửa thêm phần truyền dữ liệu

Bản trước dùng read-ahead 1 MiB. HTTP ServeContent có thể đọc một block chỉ để dò loại nội dung, rồi tua về đầu và đọc lại. Với đường truyền chậm, trình phát phải chờ nhiều dữ liệu trước khi có metadata/khung hình. Trong lượt 2.4.4 có lần mở mẫu vượt 20 giây và báo lỗi; không lấy việc một lượt 2.4.3 từng phát được để kết luận mọi đường truyền đều ổn.

2.4.5 đặt Content-Type cho loại tệp đã biết, nên HEAD không đọc payload. Khối đầu là 64 KiB; sau ít nhất 256 KiB được tiêu thụ mới tăng lên 256 KiB. Tua đặt lại khối nhỏ, mỗi lần đọc được chặn theo giới hạn. Thumbnail vẫn dùng block 64 KiB và hạn mức riêng. Hủy reader thumbnail chạy ở worker để không chặn luồng giao diện Android.

App ngừng tạo thumbnail mới trong khi xem video. Đệm được điều chỉnh theo tốc độ nhận: có thể phát sớm khi đủ 3 giây theo tốc độ phát và mạng nhanh; clip còn tối đa 60 giây có thêm dự báo thời gian nhận phần còn lại, biên an toàn 25% và 1 giây. Nếu chưa đủ tín hiệu, dùng đệm an toàn tối đa khoảng 8 giây theo tốc độ phát, hoặc hết clip ngắn. Không nhận đủ sau khoảng 30 giây đệm thì báo lỗi, không chờ vô hạn. Metadata rãnh hình/âm thanh tải sau khi bắt đầu phát.

Vòng xoay chỉ hiển thị khi đang chờ dữ liệu để phát, không đứng lại trên hình cuối. App theo dõi yêu cầu Phát/Tạm dừng riêng với trạng thái đang đệm của decoder. Hết video hủy yêu cầu phát để thao tác tua sau đó không làm lệch nút điều khiển. Đây là sửa trạng thái app; nếu tốc độ mạng liên tục thấp hơn bitrate bản gốc hoặc mạng bị ngắt, vẫn cần nguồn nhẹ hơn hoặc chờ thêm.

## Hướng dẫn xem và phát nền

1. Cài đè **KhoaNAS-Android.apk** để giữ dữ liệu. Trong **Kết nối**, dùng thông tin NAS đã lưu và bấm **Kết nối NAS**.
2. Vào **Tệp**, chọn chia sẻ/thư mục. **Lưới** hiện ảnh nhỏ và thời lượng; **Danh sách** giúp duyệt nhiều tệp. Chạm video một lần, app đệm rồi tự phát; không cần xuất ra Downloads.
3. Dùng **☰** để chỉnh tốc độ, phụ đề SRT/VTT, lặp, tiếng, chế độ lấp đầy và chất lượng thực sự có. Toàn màn hình theo chiều video, có nút xoay dọc/ngang.
4. Muốn nghe tiếp khi chuyển app/tắt màn hình, bật **☰ → Phát nền**. Thông báo Android có **Phát/Tạm dừng/Dừng**. Mặc định tùy chọn tắt và áp dụng cho lượt xem hiện tại.
5. Quay lại khỏi player, đóng task hoặc force-stop sẽ kết thúc lượt phát. App không tự khởi động phát lại sau khi đã đóng. Phát nền vẫn đọc nguồn video gốc, chưa tự tách thành luồng audio tiết kiệm dữ liệu.

![Đệm ban đầu trên Samsung 2.4.5](screenshots/01-buffering-245.png)

![Đang phát trực tiếp từ NAS](screenshots/02-playing-245.png)

![Đến cuối clip, không còn vòng xoay](screenshots/03-ended-245.png)

![Menu gom điều khiển và bật phát nền](screenshots/06-background-menu-245.png)

## Đọc tài liệu

Chạm PDF để chuyển trang/phóng to. DOCX/XLSX/PPTX và ODT/ODS/ODP mở ngay trong app dưới dạng nội dung chữ/bảng cơ bản; có thể chọn và sao chép chữ. Thanh **Bố cục giản lược** phân biệt với bản in nguyên trang. Công thức Excel dùng kết quả đã lưu, không chạy lại công thức/macro; không tự mở liên kết hoặc nội dung nhúng từ Internet. DOC/XLS/PPT nhị phân cũ chưa có trình xem tích hợp.

Office tối đa 32 MiB, XML 2 MiB/thành phần và 8 MiB tổng đọc, nội dung hiển thị 256 Ki ký tự. Tài liệu quá dài/khóa/hỏng có thể bị rút gọn hoặc từ chối; xem [định dạng và giới hạn](../../docs/ANDROID-FILES.md). Xử lý trên điện thoại qua HTTP loopback có token và SMB đã đăng nhập, không gửi tài liệu lên dịch vụ xem bên ngoài.

![Word DOCX tiếng Việt trong app](screenshots/04-docx-245.png)

![PDF hai trang trong app](screenshots/05-pdf-245.png)

## Sao lưu từ điện thoại lên NAS

Mở **Sao lưu**: dòng **Điện thoại → NAS · Giữ bản gốc** cho biết chiều sao lưu. Thêm Camera/Screenshots hoặc thư mục muốn bảo vệ qua trình chọn Android; chọn ảnh, video, nơi lưu trên NAS, tài khoản SMB và điều kiện Wi-Fi/sạc/lịch. Bấm **Lưu thiết lập** rồi **Sao lưu ngay**, hoặc bật **Tự động sao lưu**. Mặc định tắt; app không tự chọn ảnh cá nhân.

Sao lưu một chiều, không đồng bộ xóa và không xóa bản gốc trên điện thoại. Có chỉ mục bỏ qua bản đã gửi, tệp tạm và gửi tiếp khi gián đoạn; nguồn thay đổi được ghi thành phiên bản mới khi metadata phản ánh thay đổi. Android có thể hoãn lịch theo pin/mạng/Doze. Xem [hướng dẫn sao lưu](../../docs/ANDROID-BACKUP.md).

## Bản phát hành

Android **2.4.5**, versionCode **2013 / 4013**, cùng chứng thư cũ. Nguồn Dart/Kotlin khớp cây build cuối; thư viện Go trong APK được đối chiếu với AAR dựng lại, sau bước strip của Android. Không đóng gói mật khẩu, khóa SSH/BitLocker hoặc trạng thái Tailscale.

| APK | SHA-256 |
|---|---|
| ARM64 Samsung | `10ce77b1c0efc8a8305ac79c6108d571c1a7b0eff0c55d4af6daafd50f08dc5c` |
| x86_64 | `2b8b4c133f7c78dac51a7d2f071f757b303623f7b4309371621f9b05cbeaf928` |

[APK ARM64](../../releases/android/KhoaNAS-v2.4.5-arm64-v8a.apk) · [APK x86_64](../../releases/android/KhoaNAS-v2.4.5-x86_64.apk) · [Hướng dẫn video](../../docs/ANDROID-VIDEO.md).

Giới hạn còn lại: chưa có HLS/chuyển mã theo yêu cầu trên router MT7621. Menu chất lượng chỉ chọn luồng/bản có sẵn; truyền theo Range không tự giảm bitrate. Kết quả các lượt thử không phải cam kết mọi video trên mọi mạng đều không bao giờ đệm. [Phép thử năng lực router](../2026-11-30-startup-and-streaming/README.md). Cách khai báo mediaPlayback theo [tài liệu Android](https://developer.android.com/develop/background-work/services/fgs/service-types#media).
