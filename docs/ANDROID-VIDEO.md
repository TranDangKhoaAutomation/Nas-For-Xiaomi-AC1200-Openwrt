# Xem video trong Khoa NAS 2.4.0

Trong tab **Tệp**, bấm video để phát từ NAS. Nút tải ở góc trên chỉ dùng khi muốn lưu ra điện thoại.

| Nút | Chức năng |
|---|---|
| 1.0x | Tốc độ từ 0.25x đến 2x |
| Lùi/tiến 10 | Tua 10 giây, giới hạn trong thời lượng tệp |
| 720p… | Độ phân giải đang phát; chọn luồng/bản video khác nếu có |
| CC | Chọn/tắt phụ đề từ NAS hoặc SRT/VTT trên điện thoại |
| Lặp lại | Lặp toàn bộ video |
| Loa | Bật/tắt tiếng |
| ⋯ → Rãnh âm thanh | Chọn khi có nhiều rãnh và Android hỗ trợ |
| ⋯ → Lấp đầy/Vừa màn hình | Lấp đầy có thể cắt mép hình |
| Toàn màn hình | Chế độ ngang; bấm Quay lại để thoát trước khi đóng video |

App tạm dừng khi chuyển sang ứng dụng khác. Đổi bản chất lượng giữ vị trí phát trong giới hạn thời lượng bản mới và giữ tốc độ/lặp/phụ đề. Nếu mở bản mới thất bại, app giữ bản cũ. Các thiết lập áp dụng cho lượt xem hiện tại.

## Chất lượng video

App lấy các luồng hình thực sự có trong video qua trình phát Android. Nếu có nhiều luồng, menu có **Tự động** và các độ phân giải khả dụng. MP4 thông thường chỉ có một luồng hình nên không thể tự biến thành 480p/720p bằng một nút bấm.

Có thể đặt các bản đã mã hóa sẵn trong cùng thư mục:

```text
Phim.mp4
Phim.720p.mp4
Phim.1080p.mp4
```

Mở một bản trên, bấm nút độ phân giải rồi chọn bản cần phát. App không tự chuyển mã, tạo hoặc ghi đè bản video trên router. Giảm tốc độ phát và chế độ lấp đầy không giảm bitrate tệp gốc; muốn giảm dữ liệu mạng cần chọn bản/luồng có bitrate thấp hơn.

## Phụ đề

Đặt phụ đề cạnh video, cùng tên gốc; có thể thêm mã ngôn ngữ:

```text
Phim.mp4
Phim.vi.srt
Phim.en.srt
Phim.vtt
```

Bấm **CC → tên phụ đề**. App phát hiện SRT/VTT trong danh sách thư mục đang mở, không cần tải thủ công ra Downloads. Hoặc chọn **Chọn SRT/VTT trên điện thoại**. Nếu vừa thêm tệp vào NAS, làm mới danh sách và mở lại video.

Trong **CC → Cỡ chữ và đồng bộ**, chỉnh cỡ chữ và bấm **Sớm/Trễ 0,5 s**. Giá trị dương làm phụ đề xuất hiện muộn hơn; **Đặt lại** đưa độ lệch về 0. Phụ đề tối đa 1 MiB, hỗ trợ UTF-8 và UTF-16 có BOM. Phụ đề nhúng trong MKV/MP4, ASS/SSA và kiểu chữ/hiệu ứng nâng cao chưa được hỗ trợ.

Codec phụ thuộc thiết bị Android. Nếu bản chất lượng khác có mốc thời gian hoặc bản dựng khác, phụ đề có thể cần chỉnh lại. Không cần cài lại phần router cho bản cập nhật này.

[Kiểm thử và ảnh minh họa](../reports/2026-11-30-video-player/README.md) · [Hướng dẫn Android](../software/android/README.md).
