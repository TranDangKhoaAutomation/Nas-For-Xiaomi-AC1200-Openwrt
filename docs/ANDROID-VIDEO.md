# Xem video trong Khoa NAS 2.4.2

Trong tab **Tệp**, xem ảnh nhỏ và thời lượng ngay ở lưới hoặc danh sách. **Chạm video để mở và phát ngay**, không cần bấm Phát lần nữa. Nút tải ở góc trên dùng khi muốn lưu ra điện thoại.

| Nút | Chức năng |
|---|---|
| ☰ → Tốc độ phát | Tốc độ từ 0.25x đến 2x |
| Lùi/tiến 10 | Tua 10 giây, giới hạn trong thời lượng tệp |
| ☰ → Chất lượng | Độ phân giải đang phát; chọn luồng/bản video khác nếu có |
| ☰ → Phụ đề | Chọn/tắt phụ đề từ NAS hoặc SRT/VTT trên điện thoại |
| ☰ → Lặp lại | Lặp toàn bộ video |
| ☰ → Bật/Tắt tiếng | Bật/tắt tiếng |
| ☰ → Rãnh âm thanh | Chọn khi có nhiều rãnh và Android hỗ trợ |
| ☰ → Lấp đầy/Vừa màn hình | Lấp đầy có thể cắt mép hình |
| Toàn màn hình | Theo chiều video: video dọc giữ dọc, video ngang giữ ngang; Quay lại để thoát |
| Xoay ngang/dọc | Nút xoay ở góc trên khi toàn màn hình hoặc trong ☰; cho phép chọn chiều thủ công |

App tạm dừng khi chuyển sang ứng dụng khác. Đổi bản chất lượng giữ vị trí phát trong giới hạn thời lượng bản mới và giữ tốc độ/lặp/phụ đề. Nếu mở bản mới thất bại, app giữ bản cũ. Các thiết lập áp dụng cho lượt xem hiện tại.

## Ảnh xem trước và dữ liệu mạng

Lưới và danh sách ưu tiên cache thumbnail. Với video chưa có ảnh, app đọc các đoạn nhỏ theo HTTP Range để lấy thời lượng và dựng một khung hình bằng codec Android. Mỗi ảnh giới hạn 4 MiB payload HTTP, cache block 64 KiB, thời gian đọc mạng khoảng 8 giây; chỉ xử lý một tác vụ thumbnail mỗi lúc. Bộ đệm SMB có thể đọc thêm dữ liệu ngoài payload HTTP. Tác vụ chưa chạy quá 10 giây bị bỏ qua; mục lướt qua trong 150 ms chưa được yêu cầu dựng ảnh.

Nếu codec, metadata hoặc mạng không đáp ứng giới hạn, mục vẫn có biểu tượng Video và mở được trình phát bằng một chạm. Có thể làm mới/quay lại thư mục để thử lại; lỗi tạo ảnh được cache tối đa một phút. Thời lượng chỉ hiện khi đọc được. Thumbnail thành công được cache tối đa 80 mục. Đổi share/ngắt phiên hủy công việc thumbnail cũ.

Sau khi chạm video, app bắt đầu phát qua HTTP Range và SMB theo phần, hỗ trợ tua. Ảnh cache hoặc poster cùng tên như Phim.jpg/png/webp (tối đa 2 MiB) có thể hiện trong lúc mở; không chờ ảnh mới phát. Không cần xuất toàn bộ tệp ra Downloads trước. Cửa sổ đệm do trình phát quản lý. Đây chưa phải máy chủ HLS chuyển mã thành các đoạn 2–4 giây; chia đoạn không tự làm giảm bitrate bản gốc.

## Chất lượng video

App lấy các luồng hình thực sự có trong video qua trình phát Android. Nếu có nhiều luồng, menu có **Tự động** và các độ phân giải khả dụng. MP4 thông thường chỉ có một luồng hình nên không thể tự biến thành 480p/720p bằng một nút bấm.

Có thể đặt các bản đã mã hóa sẵn trong cùng thư mục:

```text
Phim.mp4
Phim.720p.mp4
Phim.1080p.mp4
```

Mở một bản trên, mở **☰ → Chất lượng** rồi chọn bản cần phát. App không tự chuyển mã, tạo hoặc ghi đè bản video trên router. Giảm tốc độ phát và chế độ lấp đầy không giảm bitrate tệp gốc; muốn giảm dữ liệu mạng cần chọn bản/luồng có bitrate thấp hơn.

## Phụ đề

Đặt phụ đề cạnh video, cùng tên gốc; có thể thêm mã ngôn ngữ:

```text
Phim.mp4
Phim.vi.srt
Phim.en.srt
Phim.vtt
```

Bấm **☰ → Phụ đề → tên phụ đề**. App phát hiện SRT/VTT trong danh sách thư mục đang mở, không cần tải thủ công ra Downloads. Hoặc chọn **Chọn SRT/VTT trên điện thoại**. Nếu vừa thêm tệp vào NAS, làm mới danh sách và mở lại video.

Trong **☰ → Phụ đề → Cỡ chữ và đồng bộ**, chỉnh cỡ chữ và bấm **Sớm/Trễ 0,5 s**. Giá trị dương làm phụ đề xuất hiện muộn hơn; **Đặt lại** đưa độ lệch về 0. Phụ đề tối đa 1 MiB, hỗ trợ UTF-8 và UTF-16 có BOM. Phụ đề nhúng trong MKV/MP4, ASS/SSA và kiểu chữ/hiệu ứng nâng cao chưa được hỗ trợ.

Codec phụ thuộc thiết bị Android. Nếu bản chất lượng khác có mốc thời gian hoặc bản dựng khác, phụ đề có thể cần chỉnh lại. Không cần cài lại phần router cho bản cập nhật này.

[Kiểm thử thumbnail và mở một chạm](../reports/2026-11-30-video-thumbnails/README.md) · [Phép thử chuyển mã trên router và lịch sử 2.4.1](../reports/2026-11-30-startup-and-streaming/README.md) · [Hướng dẫn Android](../software/android/README.md).
