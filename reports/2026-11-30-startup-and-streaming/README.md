# Android 2.4.1 — Tailscale, ảnh trước khi phát và xoay màn hình

Ngày 30/11/2026. Bản này thực hiện ba thay đổi trên app và kiểm tra khả năng chuyển mã của router NAS thực tế.

## Hành vi đã sửa

- Phiên Tailscale có sẵn được khôi phục ở màn hình chờ trước khi vào app. Backend Running thì mở giao diện chính; NeedsLogin hoặc NeedsMachineAuth cũng vào giao diện để đăng nhập/duyệt thiết bị. Trạng thái được kiểm tra mỗi 500 ms khi đang khôi phục.
- Đã đăng xuất, chưa có tệp phiên hoặc dùng LAN thì không chờ khởi động Tailscale. Dấu đăng xuất nằm trong secure storage; kiểm tra có phiên chỉ xét sự tồn tại của tệp, không đọc hoặc xuất nội dung khóa/trạng thái.
- Quá 20 giây chưa sẵn sàng có Thử lại và Vào ứng dụng. Native start/status đang chờ được gộp; kết quả muộn không mở lại màn hình chờ đã bỏ qua. Khôi phục Tailscale không còn phụ thuộc việc đã lưu cấu hình SMB.
- Android cập nhật snapshot giao diện mạng khi IP/link properties/capabilities thay đổi và khi trở lại app, bổ sung cho callback Available/Lost cũ. Chưa đo tốc độ reconnect sau đổi Wi-Fi/4G trên điện thoại thật trong lượt này.
- Mở video hiện poster/ảnh cache, chưa tạo VideoPlayerController. Bấm Phát mới bắt đầu đọc video. Lưới chỉ lấy cache video, không tự tải video gốc để tạo thumbnail.
- Khi chưa có cache, có thể dùng Phim.jpg/jpeg/png/webp cạnh Phim.mp4, tối đa 2 MiB. Thiếu ảnh thì có nút Phát; metadata chưa có có thể chưa hiện thời lượng. Giữ ảnh/cache cũ, không tự tạo poster NAS mới trong bản này.
- Toàn màn hình theo chiều video; video dọc không bị ép ngang. Có nút xoay dọc/ngang thủ công, và thoát trả quyền xoay cho hệ thống. Tốc độ/chất lượng/phụ đề/lặp/âm thanh/lấp đầy được gộp vào ☰.

[Hướng dẫn video](../../docs/ANDROID-VIDEO.md) · [Hướng dẫn Android](../../software/android/README.md).

## Chia phần dữ liệu và giới hạn chuyển mã

Luồng hiện tại là **SMB → HTTP loopback có token → player Android**, hỗ trợ HTTP Range/HEAD/tua. Bộ đệm đọc SMB có giới hạn 1 MiB; HTTP trả đúng dải byte yêu cầu. Đây là phát dần theo byte, không phải tải thủ công toàn bộ ra Downloads; cũng **chưa phải HLS nhiều chất lượng với các đoạn 2–4 giây**. Cửa sổ tải trước do player quản lý.

HLS chia đoạn và chuyển mã giảm bitrate là hai việc khác nhau. Chia bản gốc thành đoạn không tự làm nó nhẹ hơn. Yêu cầu giữ bản gốc cao nhất, tạo luồng 360p/480p theo yêu cầu trên NAS là hướng xử lý hợp lệ, nhưng bộ chuyển mã phải chạy kịp tốc độ phát.

### Phép thử trên router thật

SSH qua Tailscale truy cập được. Router báo Xiaomi Mi Router 3G, MT7621/MIPS 1004Kc, MemTotal 248560 kB, không có thiết bị /dev/video*, /dev/dri hoặc /dev/mpp_service được cung cấp cho encoder.

Dùng FFmpeg **6.1.4-r1 / libffmpeg-full** từ [feed OpenWrt chính thức](https://downloads.openwrt.org/releases/25.12.6/packages/mipsel_24kc/packages/). Cài vào cây thư mục riêng trong /tmp, xác minh bằng khóa gói hệ thống, tắt scripts/commit hooks; không cài vào database gói của router đang chạy. Dữ liệu đầu vào là /dev/zero, đầu ra null; không đọc video cá nhân hoặc ghi ổ USB.

| Phép thử | Kết quả |
|---|---|
| H.264 v4l2m2m, 720p → 360p, 2 khung hình | Không tìm được thiết bị hợp lệ, encoder không mở được |
| MPEG-4 phần mềm, raw YUV 1080p/24 fps → 640×360, 500 kbit/s | 4 khung hình trong 3,445 giây, khoảng 1,2 fps; speed cuối 0,0363x; maxrss 22240 kB |
| Giới hạn phép thử | Một luồng encoder/filter, nice 19, giới hạn CPU 3 giây. Job dừng do giới hạn CPU như dự kiến; chưa phải phép thử mọi codec hoặc benchmark hiệu năng tối đa |
| Chi phí chưa tính | Chưa giải mã video H.264/H.265 gốc, chưa xử lý âm thanh hoặc nhiều người xem |

Kết quả này không đủ để cung cấp luồng chuyển mã HD → 360p thời gian thực tin cậy trên cấu hình hiện tại. **Bản 2.4.1 chưa triển khai máy chủ HLS/chuyển mã NAS.** Lựa chọn chất lượng chỉ dùng luồng/bản đã thực sự có. Cần bộ xử lý chuyển mã phù hợp hoặc các bản đã mã hóa sẵn để giảm bitrate mà vẫn giữ bản gốc.

Đã xóa toàn bộ cây thử riêng trên RAM; /tmp trở lại khoảng 524 KiB đã dùng / 120,9 MiB còn trống. command -v ffmpeg ở hệ thống thật vẫn không có kết quả. Không khởi động lại Tailscale/SMB, không đổi firmware, mount, khóa BitLocker hoặc mật khẩu.

## Kiểm thử app và bản cài

| Phần | Kết quả |
|---|---|
| Flutter analyze trong software/android | Sạch |
| Toàn bộ Flutter | 36 bài đạt, gồm một bài ảnh báo cáo cũ opt-in không render ở lượt toàn bộ |
| Startup mới | 6 bài: chờ Running, đăng xuất/mới, hết hạn, LAN, quá hạn và kết quả muộn, gộp start/status |
| Player | Các bài điều khiển cũ vẫn đạt; thêm video dọc/xoay hai chiều/hoàn nguyên và không tạo player trước Phát |
| Lưới | Dùng cache cho video, không gọi tác vụ dựng thumbnail video từ xa |
| Go Range và bảo vệ URL | 2 bài đạt: dải byte, suffix range, HEAD, 416/tua và thu hồi URL sau ngắt phiên |
| Build release | ARM64 + x86_64 thành công; 2.4.1 / versionCode 2009 và 4009 |
| Chữ ký/lõi mạng | apksigner đạt, cùng chứng thư cũ; libgojni.so khớp byte với APK 2.4.0; nguồn Dart/Kotlin khớp repo |

Samsung Galaxy A15 đã được cài đè **2.4.1**, giữ dữ liệu; xác minh versionCode 2009 và khởi chạy thành công (ADB cold launch khoảng 696 ms, không phải thời gian reconnect Tailscale). Sau đó ADB ngắt. Không đăng xuất tài khoản Tailscale thật để thử trường hợp mất phiên; trường hợp đó dùng mock. Chưa xác minh reconnect 4G, mọi codec hoặc streaming mới trên điện thoại thật. Ảnh bên dưới là widget render với dữ liệu/player giả lập, không phải ảnh Samsung. Ảnh trước Phát minh họa trạng thái chưa có ảnh được hiển thị và nút Phát, không xác nhận poster từ NAS thật đã được tải.

[APK Samsung/ARM64](../../releases/android/KhoaNAS-v2.4.1-arm64-v8a.apk) · [APK LDPlayer x86_64](../../releases/android/KhoaNAS-v2.4.1-x86_64.apk).

## Ảnh minh họa từ widget test

![Trước khi bấm Phát](screenshots/00-poster-before-play-illustration.png)

![Video dọc toàn màn hình và nút xoay](screenshots/04-portrait-fullscreen-illustration.png)

![Khôi phục Tailscale](screenshots/05-restoring-tailscale-illustration.png)

![Lối thoát khi mạng chậm](screenshots/06-tailscale-recovery-illustration.png)
