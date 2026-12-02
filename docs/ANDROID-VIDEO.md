# Xem video trong Khoa NAS 2.4.13

Trong tab **Tệp**, xem ảnh nhỏ và thời lượng ngay ở lưới hoặc danh sách. **Chạm video để mở và tự phát sau khi đủ đệm**, không cần bấm Phát lần nữa. Nút tải ở góc trên dùng khi muốn lưu ra điện thoại.

| Nút | Chức năng |
|---|---|
| ⚙ → Tốc độ phát | Tốc độ từ 0.25x đến 2x |
| Lùi/tiến 10 | Tua 10 giây, giới hạn trong thời lượng tệp |
| ⚙ → Thông tin tệp | Tên, vị trí, dung lượng, thời lượng, độ phân giải và metadata đọc được |
| ⚙ → Phụ đề | Chọn/tắt phụ đề từ NAS hoặc SRT/VTT trên điện thoại |
| ⚙ → Phát nền | Nghe tiếp khi chuyển app/tắt màn hình |
| ⚙ → Lặp lại | Lặp toàn bộ video |
| ⚙ → Bật/Tắt tiếng | Bật/tắt tiếng |
| ⚙ → Rãnh âm thanh | Chọn khi có nhiều rãnh và Android hỗ trợ |
| ⚙ → Lấp đầy/Vừa màn hình | Lấp đầy có thể cắt mép hình |
| Toàn màn hình | Theo chiều video: video dọc giữ dọc, video ngang giữ ngang; Quay lại để thoát |
| Xoay ngang/dọc | Nút xoay ở góc trên khi toàn màn hình hoặc trong ⚙; cho phép chọn chiều thủ công |

Mặc định app tạm dừng khi chuyển sang ứng dụng khác. Bật **⚙ → Phát nền** để nghe tiếp khi ra màn hình chính hoặc tắt màn hình; thông báo Android có **Phát/Tạm dừng/Dừng**. Tùy chọn này áp dụng cho lượt xem hiện tại. Quay lại khỏi trang player, đóng app khỏi đa nhiệm, buộc dừng hoặc ngắt NAS sẽ dừng lượt phát. Android có thể dừng app khi thiếu tài nguyên; không tự khởi động lại phiên phát đã đóng. Phát nền vẫn truyền dữ liệu video gốc, chưa tự chuyển sang luồng chỉ âm thanh.

## Chạm và tự ẩn điều khiển

- Toàn màn hình: sau 3 giây không thao tác khi đang phát, tạm dừng hoặc đã kết thúc, nút điều khiển, thanh tua và nút xoay tạm ẩn. Hình video giữ nguyên kích thước, không nhảy khi ẩn/hiện nút.
- Khi điều khiển đang ẩn, chạm một lần chỉ hiện điều khiển và giữ nguyên trạng thái phát/tạm dừng. Khi điều khiển đang hiện, chạm vùng video hoặc nút Phát/Tạm dừng để đổi trạng thái. Khi tạm dừng, bộ đếm tự ẩn vẫn chạy. Hết clip cũng tự ẩn sau 3 giây; khi đang đệm thì các nút giữ hiện.
- Chạm đúp vùng trái để lùi 10 giây, vùng phải để tiến 10 giây. Vùng giữa không tua. Có nhãn ±10 giây; chạm đúp không đồng thời kích hoạt chạm một lần/tạm dừng.
- Sau khi xoay trong trình phát, thoát toàn màn hình trả lại hướng dọc/ngang của trang trước lúc vào toàn màn hình. Đóng video khôi phục hướng duyệt tệp: nếu Android đang khóa xoay thì giữ hướng dọc/ngang trước đó; nếu bật tự xoay thì theo hệ điều hành. Đổi thiết lập xoay Android sẽ bỏ khóa tạm của app.
- Khi mở cài đặt hoặc đang kéo thanh tua, bộ đếm tự ẩn tạm dừng. Đóng cài đặt/thả tay thì đếm lại khi video đã khởi tạo và không đang đệm. Nút Quay lại Android vẫn thoát toàn màn hình.

## Ảnh xem trước và dữ liệu mạng

Lưới và danh sách ưu tiên cache thumbnail. Với video chưa có ảnh, app đọc các đoạn nhỏ theo HTTP Range để lấy thời lượng và dựng một khung hình bằng codec Android. Mỗi ảnh giới hạn 4 MiB payload HTTP, cache block 64 KiB, thời gian đọc mạng khoảng 8 giây; chỉ xử lý một tác vụ thumbnail mỗi lúc. Bộ đệm SMB có thể đọc thêm dữ liệu ngoài payload HTTP. Tác vụ chưa chạy quá 10 giây bị bỏ qua; mục lướt qua trong 150 ms chưa được yêu cầu dựng ảnh.

Nếu codec, metadata hoặc mạng không đáp ứng giới hạn, mục vẫn có biểu tượng Video và mở được trình phát bằng một chạm. Có thể làm mới/quay lại thư mục để thử lại; lỗi tạo ảnh được cache tối đa một phút. Thời lượng chỉ hiện khi đọc được. Thumbnail thành công được cache tối đa 80 mục. Đổi share/ngắt phiên hủy công việc thumbnail cũ.

Sau khi chạm video, app bắt đầu phát qua HTTP Range và SMB theo phần, hỗ trợ tua. Ảnh cache hoặc poster cùng tên như Phim.jpg/png/webp (tối đa 2 MiB) có thể hiện trong lúc mở; không chờ ảnh mới phát. Không cần xuất toàn bộ tệp ra Downloads trước. Bản 2.4.7 đo đệm trong lúc mở để cân bằng khởi đầu và độ ổn định. Nếu đã có ít nhất 3 giây theo tốc độ phát và tốc độ đệm trung bình vượt tốc độ phát 1,5 lần, app có thể phát sớm. Khi chưa có tín hiệu mạng đủ nhanh, app chờ đệm trước khi tự phát: clip tối đa 15 giây chờ hết clip, video dài chờ khoảng 8 giây nội dung nhân với tốc độ phát (không vượt cuối tệp). Với clip còn tối đa 60 giây, app cũng ước lượng thời gian nhận phần còn lại (cộng biên an toàn 25% và 1 giây) để có thể mở sớm thay vì luôn đợi hết clip. Màn hình hiện **Đang đệm video**; sau tối đa 60 giây chưa đủ dữ liệu sẽ báo lỗi thay vì chờ vô hạn. Khi mở video, app ngừng tạo thumbnail mới, vô hiệu hóa queue cũ và đóng Range reader thumbnail đang chạy; ảnh cache vẫn dùng được. Quay lại thư mục sẽ làm mới danh sách để tiếp tục tạo ảnh. Một yêu cầu ảnh thường đã chạy có thể vẫn hoàn tất.

Đọc video từ SMB dùng bộ đệm thích ứng: bắt đầu với 64 KiB để mở nhanh, sau 256 KiB tăng khối đọc tối đa lên 1 MiB và quay lại khối nhỏ khi tua. Cách này giảm số lần đọc mạng trong lúc phát nhưng không thể bù cho kết nối có tốc độ thấp hơn bitrate video trong thời gian dài; lúc đó vẫn có thể phải đệm lại. Không tạo bản video chất lượng thấp trên router.

Không tua lại vị trí 0 sau khi vừa mở; thông tin rãnh âm thanh/hình được lấy sau khi bắt đầu phát để không kéo dài thời gian chờ. Đệm trước có thể làm thời gian chờ ban đầu dài hơn, giảm nguy cơ phát vài giây rồi phải đệm lại. Không tải ra Downloads; video dài vẫn đọc dần qua Range. Mạng bị ngắt hoặc tốc độ nhận thấp hơn bitrate kéo dài vẫn có thể làm gián đoạn; cần bản có bitrate thấp hơn để giảm dữ liệu mạng. [Báo cáo Samsung và kiểm thử](../reports/2026-12-01-samsung-buffering/README.md). Đây chưa phải máy chủ HLS chuyển mã thành các đoạn 2–4 giây; chia đoạn không tự làm giảm bitrate bản gốc.

## Thông tin tệp và chất lượng gốc

Mở **⚙ → Thông tin tệp** để xem tên, vị trí trên NAS, loại tệp, dung lượng, ngày sửa, thời lượng và độ phân giải. Codec/fps/bitrate hình chỉ hiện khi player đọc được; dữ liệu thiếu được bỏ qua. Bảng dùng thông tin sẵn có, không tạo lại player hoặc tải toàn bộ tệp, không hiển thị URL token hay mật khẩu.

Bản 2.4.7 bỏ mục Chất lượng: thử chuyển mã 480p/360p theo yêu cầu trên MT7621 không tạo nội dung kịp tốc độ phát; H.264 phần mềm cũng thiếu trong gói chính thức. App tiếp tục phát chất lượng gốc theo Range, không tạo nhiều bản trên ổ và không dùng Windows làm máy chuyển mã. Các bản video khác vẫn là tệp riêng có thể mở trong thư mục. [Số đo thực tế và quyết định](../reports/2026-12-02-hls-transcoding/README.md).

## Phụ đề

Đặt phụ đề cạnh video, cùng tên gốc; có thể thêm mã ngôn ngữ:

```text
Phim.mp4
Phim.vi.srt
Phim.en.srt
Phim.vtt
```

Bấm **⚙ → Phụ đề → tên phụ đề**. App phát hiện SRT/VTT trong danh sách thư mục đang mở, không cần tải thủ công ra Downloads. Hoặc chọn **Chọn SRT/VTT trên điện thoại**. Nếu vừa thêm tệp vào NAS, làm mới danh sách và mở lại video.

Trong **⚙ → Phụ đề → Cỡ chữ và đồng bộ**, chỉnh cỡ chữ và bấm **Sớm/Trễ 0,5 s**. Giá trị dương làm phụ đề xuất hiện muộn hơn; **Đặt lại** đưa độ lệch về 0. Phụ đề tối đa 1 MiB, hỗ trợ UTF-8 và UTF-16 có BOM. Phụ đề nhúng trong MKV/MP4, ASS/SSA và kiểu chữ/hiệu ứng nâng cao chưa được hỗ trợ.

Codec phụ thuộc thiết bị Android. Nếu bản chất lượng khác có mốc thời gian hoặc bản dựng khác, phụ đề có thể cần chỉnh lại. Không cần cài lại phần router cho bản cập nhật này.

[Kiểm thử thumbnail và mở một chạm](../reports/2026-11-30-video-thumbnails/README.md) · [Phép thử chuyển mã trên router và lịch sử 2.4.1](../reports/2026-11-30-startup-and-streaming/README.md) · [Hướng dẫn Android](../software/android/README.md).

Bản 2.4.10 sửa timeout phản hồi HTTP Range của Media3 lên 60 giây. Bản 2.4.9 sửa lớp truyền SMB: khối đầu 64 KiB, sau 256 KiB đã gửi thì tăng lên tối đa 1 MiB; tua trở lại khối nhỏ. Giới hạn ba luồng đọc media để tổng bộ đệm không vượt khoảng 3 MiB. Khởi tạo video và nạp đủ đệm có thời hạn riêng tối đa 60 giây để không hủy nhầm khi MP4 từ xa đọc metadata chậm; Media3 chờ phản hồi mỗi HTTP Range tối đa 60 giây. Nếu mạng không đủ bitrate thì vẫn có thể đệm. Loại tệp đã biết có Content-Type sẵn nên HEAD không đọc nội dung để dò MIME, tránh đọc thừa trước khi mở. Hủy reader thumbnail chạy ở worker để không chặn luồng giao diện Android.
