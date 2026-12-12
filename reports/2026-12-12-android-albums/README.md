# My Nas Android 2.4.33 — tải ảnh Albums và ưu tiên tải lên

## Nguyên nhân và thay đổi

Bản trước tải cả ảnh gốc để tạo một thumbnail 320 px, dùng một worker mạng và chỉ giữ 80 thumbnail trên điện thoại. Vì vậy album lớn dễ phải đọc lại nhiều ảnh; thumbnail đã cache cũng có thể chờ sau một ảnh/video đang tải chậm.

- JPEG: thử lấy thumbnail EXIF từ 128 KiB đầu. Chỉ dùng khi cấu trúc TIFF, giới hạn offset và kích thước ảnh giải mã hợp lệ. Không có thumbnail phù hợp thì đọc phần còn lại bằng Range liên tiếp, không tải lại đoạn đầu. Kiểm tra tổng dung lượng và ngày sửa giữa hai phản hồi.
- PNG và các định dạng khác vẫn dùng một lượt đọc gốc. Giới hạn ảnh gốc dùng để dựng thumbnail là 12 MiB; JPEG lớn hơn vẫn có thể hiện nhanh nếu có thumbnail nhúng hợp lệ. Mở ảnh gốc vẫn là luồng riêng.
- Cache thumbnail ở vùng riêng của app, dọn theo LRU về tối đa 2.048 mục và 64 MiB. Tệp cache được viết qua tệp tạm rồi đổi tên; cache hit được phục vụ trước hàng đợi mạng. Ảnh trong lưới giải mã tối đa 320 px.
- Chỉ hai lượt tải thumbnail hoạt động đồng thời, tối đa 64 ô chờ. Ô đã bị hủy/cuộn khỏi cây widget không bắt đầu đọc NAS. Các yêu cầu đã chạy có deadline và được đóng khi đổi phiên hoặc phát video.
- Trong nguồn ảnh NAS, ảnh xem trước được xếp trước metadata bổ sung; widget giữ Future của thumbnail để cập nhật tên/ngày không khởi chạy tải ảnh lại. Yêu cầu từ phiên nguồn cũ không được dùng cho phiên mới.
- Khi tải lên thủ công, các lượt đọc thumbnail mới và metadata phụ chờ; ảnh đã cache vẫn hiện. Hàng đợi tiếp tục sau thành công, hủy hoặc lỗi tải lên. Không tăng giới hạn truyền dữ liệu 1–4 luồng đang có.

Ảnh/video gốc trên NAS không bị thu nhỏ hay đổi tên bởi bộ cache này. Luồng tải lên/sao lưu gốc, metadata, chỉ mục chống trùng, checkpoint và fsync của lõi SMB được giữ nguyên. Không có dịch vụ tạo thumbnail mới trên router.

## Phạm vi số đo

Kiểm thử fixture JPEG hợp lệ được đệm đến 4 MiB, có thumbnail nhúng kiểm tra rằng phần xem trước chỉ đọc 128 KiB payload HTTP thay vì toàn bộ 4 MiB (giảm 96,875% trong mẫu này). Đây là số byte ở fixture, không phải đo tốc độ Internet hoặc cam kết mọi ảnh đều nhanh hơn tương ứng. Ảnh không có thumbnail cần đọc nội dung gốc ở lần đầu; mở lại dùng cache nếu còn hợp lệ. Tốc độ gửi ảnh gốc vẫn phụ thuộc đường Tailscale, relay, mạng và khả năng router/ổ đĩa.

## Kiểm chứng

Kết quả cuối được ghi trong tệp kiểm chứng cùng APK. Kiểm thử gồm JPEG little/big endian, metadata sai/truncated, offset vượt APP1, fallback đúng byte không đọc trùng, PNG một lượt đọc, từ chối Range sai, giới hạn dung lượng/deadline và thay đổi phiên bản giữa hai Range; cache quota; hàng đợi, ưu tiên upload và nguồn phiên cũ.

Kết quả tự động cuối: **157/157 Flutter**, **50/50 Kotlin/JVM**, kiểm tra mã nguồn không có vấn đề. Đã bổ sung dọn tệp cache tạm/thumbnail mồ côi khi app khởi động lại và khóa chung lúc ghi cặp JPG+JSON; chỉ xử lý các tên cache sở hữu. Thời gian dùng cho LRU được chụp một lần trước sắp xếp để tránh đọc stat lặp và thứ tự thay đổi giữa các luồng. [Kết quả kiểm thử](checks.json).

## Kiểm tra trên điện thoại

1. Mở một Album NAS có ảnh chưa nằm trong cache, chờ các ô đầu hiện ảnh; JPEG có thumbnail nhúng dùng đường đọc ngắn, ảnh khác dùng fallback có giới hạn.
2. Quay lại rồi mở cùng Album: các thumbnail còn hợp lệ được đọc từ cache riêng của app. Không cần đọc lại ảnh gốc để dựng lưới.
3. Cuộn nhanh qua nhiều ảnh rồi dừng: chỉ tối đa hai lượt thumbnail đọc mạng cùng lúc; các ô đã bị hủy không bắt đầu lượt mới.
4. Tải một tệp lên rồi mở lại Album đã cache: ảnh cũ vẫn hiện; lượt thumbnail mạng mới tiếp tục sau khi tải lên xong hoặc lỗi.

Để so sánh thời gian, dùng cùng thư mục và cùng mạng, ghi riêng lần mở đầu và lần mở lại. Các bước này là hướng dẫn thử, không thay thế số đo thực tế trên Samsung. Phần phát video, xem ảnh gốc và tải bản gốc vẫn dùng các đường truyền hiện có.

## APK và Samsung

**2.4.33+42** đã cài đè lên Samsung SM-A155F (Android 16). Đã đối chiếu hash APK đang cài với bản ARM64 vừa dựng, chứng chỉ nâng cấp khớp bản trước và thời điểm cài gốc còn nguyên. Lệnh khởi chạy trả thành công. Không gỡ ứng dụng hoặc xóa dữ liệu khi cập nhật.

Chưa đo độ trễ Album hay thử tương tác toàn luồng trên Samsung ở đợt này: một tác vụ điều khiển khác đang dùng điện thoại nên không thể giữ My Nas phía trước. Không dùng kết quả tự động để khẳng định thông lượng mạng thực tế. APK x86_64 được kiểm chữ ký/versionCode nhưng chưa thử trên thiết bị x86_64. Không thay cấu hình nguồn ảnh, thiết lập sao lưu hay tạo/xóa dữ liệu trên NAS trong đợt này.

[APK và SHA-256](../../releases/android/README.md) · [Manifest dựng/cài](../../releases/android/verification-2.4.33.json).

Gói phát hành 2026.12.12.2 đã kiểm tra 11 tệp và checksum bên trong Ready.zip. Tên tải tương thích trỏ cùng bytes; gói chung chỉ có một EXE và APK ARM64. EXE Windows 1.6.11 giữ nguyên SHA-256. [Bằng chứng đóng gói](packages.json).

## Xác minh bản đã công bố

[CI phát hành trên Linux](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/actions/runs/48919117859) đã đạt, gồm bộ thử distribution, migration chỉ mục và xác minh gói cài. Toàn bộ **11 asset** của release 2026.12.12.2 khớp dung lượng và SHA-256 với gói dựng cục bộ; source/APK của tag là commit `ff0e2ce0db43c4d945f7bbf111957b0289b5f58b`. [Bằng chứng sau phát hành](release-verification.json).

Bộ distribution chạy cục bộ trên Windows có 77 bài: 55 đạt, 10 bỏ qua, 12 lỗi `subprocess.TimeoutExpired` khi chạy fixture bằng Git Bash (2 mốc 30 giây, 10 mốc 10 giây). Không coi lượt Windows này là đạt. Mã installer/crypto/bootstrap của router không đổi trong đợt Android này; cùng bộ kiểm tra đã đạt trên CI Linux dùng để phát hành. Không nới timeout hay bỏ kiểm tra nguồn để phát hành APK.
