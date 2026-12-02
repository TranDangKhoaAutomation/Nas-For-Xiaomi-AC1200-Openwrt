# Khoa NAS 2.4.7 — tự ẩn nút và cử chỉ video

Ngày 02/12/2026, GMT+7. Nối tiếp [menu nổi/Thông tin tệp của 2.4.6](../2026-12-02-hls-transcoding/README.md), bản này thêm các thao tác trên chính vùng video. Không triển khai chuyển mã trên Windows hoặc router; NAS tiếp tục hoạt động độc lập và phát nguồn gốc theo Range.

## Cách dùng

- **Toàn màn hình:** không thao tác 3 giây khi đang phát thì ẩn nút/thanh tua/nút xoay. Các nút nằm trên video, nên hình không đổi kích thước khi ẩn/hiện.
- **Chạm một lần:** tạm dừng hoặc phát tiếp và hiện nút. Khi tạm dừng/hết clip/đang đệm, nút giữ hiện.
- **Chạm đúp trái/phải:** lùi/tiến 10 giây, có phản hồi ±10 giây. Vùng giữa không tua; tua bị chặn trong thời lượng tệp. Hai lần chạm không bị nhận thành một lần tạm dừng.
- **Cài đặt/kéo thanh tua:** giữ nút hiện trong khi thao tác; đóng/thả tay thì đếm lại. Cài đặt vẫn là bảng nổi cạnh bánh răng, không trượt từ dưới lên.

## Kiểm thử

47 ca Flutter đạt, kiểm tra mã sạch. Các ca mới đo đúng mốc 3 giây, chạm phát/tạm dừng, không đổi khung video khi ẩn nút, chạm đúp không làm pause, giữ nút khi mở cài đặt, đệm hoặc hết video. Timer được hủy khi rời player. 9 kiểm thử đóng gói/mapper đạt, thêm hồi quy ZIP giống nhau khi dựng trên Windows hoặc Linux. Lớp Kotlin/AAR không đổi so với 2.4.5 đã có 14 ca JVM đạt.

Kết quả Samsung bản cuối được bổ sung sau lượt cài. Không suy ra đã thử mọi codec, 4G độc lập hoặc phát nhiều giờ. Các thao tác này không làm giảm bitrate nguồn; mạng không đủ tốc độ vẫn có thể phải đệm.
