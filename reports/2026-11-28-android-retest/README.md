# Kiểm tra app Android — 28/11/2026

## Bổ sung: Samsung đã kết nối USB

Sau phần thử LDPlayer bên dưới, Samsung Galaxy A15 (SM-A155F, Android 16) đã cấp quyền ADB. Bản đang cài là **2.3.0, versionCode 2005**. Đã cài đè APK ARM64 2.3.1 trong repo bằng adb install -r thành công, xác nhận lại **2.3.1, versionCode 2006**; không gỡ app hoặc xóa dữ liệu.

Khởi chạy lạnh MainActivity trả Status ok, TotalTime khoảng 1232 ms. Tiến trình còn chạy ở lần kiểm tra sau; chưa thấy lỗi AndroidRuntime/flutter mức E trong nhật ký giới hạn theo PID đã đọc. Ảnh màn hình riêng trên máy kiểm tra cho thấy Tailscale trong app báo **Đã kết nối**, IP NAS và thông tin đăng nhập đã lưu vẫn còn, mật khẩu vẫn che. Không đưa ảnh màn hình có thông tin đăng nhập vào repo.

Samsung đang ở cùng LAN router (192.168.1.x). Probe TCP từ chính điện thoại tới 192.168.1.1:445 và :80 đều đạt. Thiết bị app trong tailnet hiện online.

**Sau khi người dùng bấm Kết nối NAS, đã xác nhận đăng nhập và duyệt NAS thành công trên Samsung:** ảnh màn hình riêng cho thấy share DANGKHOA, hai mục ở gốc và dung lượng khoảng 831.4 GiB trống / 831.5 GiB. Router ghi nhận phiên TCP ESTABLISHED từ IP app 100.69.245.103 tới 100.114.53.95:445. Kết hợp với màn hình Từ xa/Tailscale đã kết nối trước đó, đây là bằng chứng app thật đã mở SMB qua Tailscale nhúng, không chỉ trạng thái online/ping. Tiến trình vẫn chạy, chưa thấy lỗi AndroidRuntime/flutter mức E trong lần đọc theo PID. Không đọc nội dung tệp của người dùng hoặc đăng ảnh chứa danh sách tệp cá nhân lên repo.

Điện thoại vẫn ở cùng LAN, nên chưa kiểm chứng NAT/relay hoặc đường Internet từ 4G/mạng ngoài. Chưa thử ghi USB, chuyển share BitLocker, media/codec hoặc sao lưu nền trên Samsung trong phần này.

Các mục Samsung/ADB chưa có trong bảng bên dưới mô tả lượt kiểm tra trước khi điện thoại được cấp quyền; phần bổ sung này là trạng thái mới hơn.

**Các phần đã kiểm tra hoạt động:** mã nguồn 2.3.1 qua phân tích và kiểm thử tự động; lõi SMB gửi/nhận dữ liệu chính xác trên share thử trong RAM; Samsung đã chạy APK 2.3.1 và mở được DANGKHOA qua Tailscale nhúng. LDPlayer mở được và phản hồi thao tác cơ bản. Chưa kiểm chứng 4G, media/codec hoặc sao lưu nền trên Samsung.

## Phạm vi và kết quả

| Phần | Kết quả và giới hạn |
|---|---|
| Flutter analyze | Đạt, không còn vấn đề sau khi chạy pub get theo lockfile |
| Flutter test | 12 bài chức năng đạt; thêm 1 bài hỗ trợ ảnh báo cáo opt-in trả về không render trong lượt này |
| Native Go test | 13 bài đạt; bài SMB tích hợp ban đầu bỏ qua khi chưa có fixture |
| Native SMB với router thật | Chạy riêng bài tích hợp sau khi tạo fixture: đạt |
| APK x86_64 trong repo | com.trandangkhoa.nas_client, 2.3.1, versionCode 4006, min API 26, target API 36 |
| Mở app trên KhoaNAS-Test / LDPlayer | Đạt, nhìn thấy màn hình kết nối và sao lưu |
| Chuyển Từ xa / Trong nhà | Chuyển sang Trong nhà được, hiển thị biểu mẫu và nút kết nối |
| Bấm kết nối khi thiếu thông tin | Hiện ngay thông báo yêu cầu địa chỉ/tài khoản/mật khẩu, không vào trạng thái chờ vô hạn |
| Sao lưu khi chưa cấu hình | Tự sao lưu tắt, Sao lưu ngay vô hiệu hóa, có phần chọn ảnh/video và thư mục |
| Samsung qua USB | Đã cài đè 2.3.1, mở app và xác nhận duyệt DANGKHOA qua Tailscale; xem phần bổ sung phía trên |
| Tailscale nhúng trên LDPlayer | Hiện chưa kết nối; chưa đăng nhập trong lượt này |

ADB của máy ảo chưa kết nối được. Vì vậy chưa đối chiếu version của **app đang cài trong LDPlayer** với APK 2.3.1 trong repo và không khẳng định ảnh UI là runtime của đúng APK đó. Không cài đè, gỡ app hoặc xóa dữ liệu máy ảo. Kiểm thử mã nguồn và metadata APK ở trên là các bằng chứng riêng.

## SMB thật, dữ liệu thử trong RAM

Tạo một tài khoản thử ngẫu nhiên, không có shell, và share xác thực KHOANAS_TEST trong /tmp của router. Không cho guest và không thay quyền các share dữ liệu. Dùng trực tiếp package native/nasnet của mã nguồn app với yêu cầu SMB signing hiện có để thử:

- Đăng nhập và lấy share từ 192.168.1.1, chọn share thử.
- Tạo thư mục, đổi tên, tải lên khoảng 0.5 MiB dữ liệu tổng hợp.
- Gửi lại cùng tên bị từ chối, không ghi đè.
- Tải về và so sánh toàn bộ bytes, kết quả khớp.
- Xóa đúng tệp/thư mục thử sau khi hoàn tất.

Lượt xác nhận cuối bài tích hợp đạt trong khoảng 0.49 giây (không phải phép đo tốc độ chuẩn). Đã dọn tài khoản/share thử và kiểm tra mã băm của /etc/passwd, /etc/shadow, /etc/group, cơ sở mật khẩu KSMBD, cấu hình runtime KSMBD và cấu hình UCI khớp trước thử. Không còn qaapp_ hoặc share KHOANAS_TEST. KSMBD và Tailscale vẫn running; các mount USB giữ nguyên.

Lượt dọn đầu gặp khác biệt BusyBox find không hỗ trợ -delete; tài khoản/share đã được gỡ, phần thư mục RAM còn lại đã dọn bằng đúng đường dẫn sinh cho test. Sau đó chạy lại fixture với rmdir và xác minh hoàn nguyên thành công. Mật khẩu thử không ghi vào log/report/repo. Không đọc/xuất mật khẩu thật.

Đây là kiểm thử **lõi Go chạy trên Windows tới router qua LAN**, không phải bằng chứng cho Android Keystore, codec Android, tsnet nhúng, đăng nhập qua UI hay tác vụ WorkManager trên điện thoại.

## Các hành vi đã được kiểm tra tự động

- Kết nối chờ quá hạn 35 giây thoát trạng thái bận; nút Hủy hoạt động; kết quả native trả muộn không tự mount hoặc khôi phục phiên.
- Native cancel ngắt socket đang chờ và không kẹt do chờ mutex; socket thành công không bị đóng khi kết thúc thao tác.
- Chọn peer Tailscale không gửi thông tin đăng nhập; không tự chuyển kết nối từ xa sang LAN khi chưa có node nhúng.
- Lưới/danh sách, thời lượng video bằng dữ liệu giả lập, mở media thay vì tự tải về; HTTP Range/HEAD/seek và thu hồi URL media.
- Thiết lập sao lưu mặc định tắt, lưu điều kiện chỉnh được; tiếp tục tệp bị gián đoạn không lặp bytes và từ chối đường dẫn vượt phạm vi.

Các bài media dùng fixture/mocks, chưa kiểm tra video/HEIC thực tế hay cắt/xoay ảnh trên Android trong lượt này. Sao lưu nền chưa được chờ chạy theo lịch thực tế.

## Ảnh từ máy ảo thật

Thông báo kiểm tra biểu mẫu khi bấm kết nối mà chưa điền thông tin:

![Thông báo thiếu thông tin kết nối](screenshots/01-connection-validation.jpg)

Màn hình sao lưu đang tắt, chưa chọn đích. Banner đỏ phía trên là thông báo từ phép thử biểu mẫu trước đó:

![Sao lưu mặc định tắt](screenshots/02-backup-default-off.jpg)

## Kết luận cho lần thử

Chưa phát hiện lỗi mới trong những phần đã thử; không đổi phiên bản hoặc phát hành APK mới chỉ từ lượt kiểm tra này. Samsung đã xác nhận đăng nhập Tailscale/SMB và liệt kê DANGKHOA. Các phần còn cần thử là mạng ngoài LAN, media/codec và sao lưu nền.

BitLocker của NAS đang mount chỉ đọc, có NTFS dirty/lỗi I/O theo [kiểm tra router](../2026-11-28-router-retest/README.md). Chưa thử ghi lên ổ USB thật; lỗi quyền ghi vào phân vùng đó cần xử lý ở ổ/router trước, không thể khắc phục chỉ bằng đổi app.
