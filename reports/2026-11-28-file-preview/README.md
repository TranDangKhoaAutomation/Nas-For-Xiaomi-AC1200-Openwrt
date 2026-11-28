# Android 2.3.2 — xem trước tệp trong app

**Đã cài đè 2.3.2 lên Samsung Galaxy A15 và kiểm tra trực tiếp:** TXT đọc được tiếng Việt, PDF mở và chuyển trang, WAV phát tới cuối, tệp chưa hỗ trợ chỉ hiện lựa chọn tải xuống. Không xuất tệp vào Downloads trong các phép thử này.

## Nguyên nhân và thay đổi

2.3.1 chỉ đưa ảnh/video vào trình xem. Nhánh mở các tệp khác gọi thẳng download(), nên bấm TXT cũng phải tải về. 2.3.2 phân loại tệp trước khi mở:

- Ảnh/video: giữ trình xem trực tiếp hiện có.
- TXT/Markdown/CSV/JSON/log/mã nguồn: trang văn bản chỉ đọc, chọn/sao chép được, tối đa 256 KiB đầu. UTF-8 và UTF-16 có BOM; không thực thi HTML/XML.
- PDF: chuyển trang, phóng to; tối đa 32 MiB/2000 trang. Android PdfRenderer cần tệp có thể truy cập ngẫu nhiên, vì vậy app đọc vào cache riêng rồi xóa khi đóng, không mở hộp lưu Downloads. [Tài liệu Android](https://developer.android.com/reference/android/graphics/pdf/PdfRenderer).
- Âm thanh: dùng player hiện có với điều khiển phát/tạm dừng/tua, codec do Android cung cấp.
- Định dạng chưa hỗ trợ, gồm Word/Excel/ZIP: thông báo và nút Tải xuống, không tự tải. Menu ba chấm vẫn có lựa chọn Tải xuống riêng.

Luồng đọc vẫn qua SMB đã đăng nhập và HTTP loopback có token trong app. PDF và văn bản chỉ chấp nhận URL 127.0.0.1, không chuyển tài liệu tới dịch vụ xem bên ngoài. PDF không theo redirect; giới hạn dung lượng được kiểm tra trước và trong khi đọc; ảnh trang được giới hạn kích thước/bộ nhớ. Thoát màn hình đóng client văn bản hoặc tài liệu PDF.

## Kiểm thử

| Phần | Kết quả |
|---|---|
| Flutter analyze | Không có vấn đề |
| Flutter test | 20 bài đạt: 19 chức năng, 1 hỗ trợ ảnh báo cáo opt-in không render trong lượt này |
| Hồi quy xem trước mới | 7 bài đạt: phân loại, tiếng Việt/UTF-16, cắt văn bản lớn, giới hạn URL, menu tách xem/tải, PDF chuyển trang/đóng, luồng thật không tự download tệp chưa hỗ trợ |
| Android build | ARM64 và x86_64 release thành công; lần đầu cache cũ bị khóa, đã build lại từ thư mục mới |
| Cài đè Samsung | Thành công; 2.3.2 / versionCode 2007; cùng chứng thư với bản cũ, giữ dữ liệu và đăng nhập Tailscale |
| Native PDF từ đúng APK release trên Samsung | Dựng hai trang PNG khác nhau; từ chối PDF có Content-Length quá 32 MiB; từ chối URL ngoài loopback |
| UI TXT trên Samsung | Đọc được tiếng Việt ngay trong app |
| UI PDF trên Samsung | Mở được trang 1, bấm sang trang 2, trở lại danh sách bình thường |
| UI WAV trên Samsung | Player nhận thời lượng 2 giây và chạy tới 0:02 / 0:02. Mẫu là âm thanh im lặng, không coi đây là kiểm tra chất lượng loa hoặc mọi codec |
| UI tệp chưa hỗ trợ | Hiện thông báo và nút tải, không tự mở bộ chọn nơi lưu |
| Nhật ký app sau thử | Tiến trình còn chạy; chưa thấy AndroidRuntime/flutter mức E trong lần đọc giới hạn theo PID app |
| Gói phân phối | 4 kiểm thử đạt, archive router và checksum ứng dụng được builder xác minh |

Samsung dùng Tailscale nhúng tới NAS, điện thoại đang cùng LAN router. Không coi lượt này là kiểm thử Internet/4G. Không đọc các tệp cá nhân để làm fixture và không kiểm tra lại mọi codec ảnh/video, cắt ảnh hoặc sao lưu nền.

## Dữ liệu thử và hoàn nguyên

Tạo share KHOANAS_PREVIEW **chỉ đọc, có xác thực**, chứa TXT/PDF/WAV/tệp chưa hỗ trợ do công cụ sinh trong /tmp của router. Dùng tài khoản SMB có sẵn, không đổi mật khẩu hoặc quyền các share thật. Không ghi thêm vào ổ USB đang có I/O/NTFS dirty. Sau khi thử đã chuyển app về DANGKHOA, gỡ share và tệp RAM, kiểm tra mã băm cấu hình KSMBD runtime/UCI/cơ sở mật khẩu khớp trước thử. Không chạy lại installer hay restart Tailscale.

Chạy phụ bộ dựng PDF trên Android dùng một JVM test riêng và PDF mẫu, đọc lớp đã tối ưu trong đúng APK release. Lượt đầu harness chưa theo thứ tự tham số mà R8 tối ưu nên lỗi phản xạ; đã chỉnh harness và ba trường hợp đều đạt. Đây không phải lỗi crash của tiến trình Khoa NAS. Tệp thử shell cũng đã dọn.

## Hình từ Samsung thật

Tất cả nội dung dưới đây là dữ liệu thử được sinh riêng.

![TXT tiếng Việt mở ngay trong app](screenshots/01-text.png)

![PDF trang 1](screenshots/02-pdf-page1.png)

![PDF trang 2 sau khi bấm chuyển trang](screenshots/03-pdf-page2.png)

![Âm thanh mẫu chạy hết 2 giây](screenshots/04-audio.png)

![Tệp chưa hỗ trợ có nút tải riêng](screenshots/05-unsupported.png)

## Cài đặt và dùng

Samsung đã được cài 2.3.2. Bấm một tệp được hỗ trợ trong tab Tệp để xem; nút mũi tên tải ở góc trên hoặc menu ba chấm dùng khi muốn lưu ra thiết bị. Không cần cài lại phần router để nhận trình xem mới.

[APK ARM64](../../releases/android/KhoaNAS-v2.3.2-arm64-v8a.apk) · [APK LDPlayer x86_64](../../releases/android/KhoaNAS-v2.3.2-x86_64.apk) · [Hướng dẫn Android](../../software/android/README.md).
