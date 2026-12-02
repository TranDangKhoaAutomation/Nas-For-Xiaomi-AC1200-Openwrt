# Thử nghiệm HLS 480p trên router

`nas-hls-480p` là bộ tạo luồng thử nghiệm thủ công, **không được installer cài và không được app gọi**. [Kết quả MT7621 ngày 02/12](../../reports/2026-12-02-hls-transcoding/README.md) không đạt tốc độ xem liên tục, nên chức năng chọn chất lượng đã được bỏ khỏi app.

Cú pháp:

```sh
sh nas-hls-480p /duong-dan/ffmpeg /duong-dan/mau.mp4 /tmp/khoanas-hls-lab-0123456789ab/public/session-test 480 h264_v4l2m2m 45
```

FFmpeg và thư viện phải được chuẩn bị trong cây RAM riêng, dùng gói đúng firmware/kiến trúc và xác minh chữ ký; không cài đè lên hệ thống để chạy thử. Thư mục cha `public` phải tồn tại và nằm trong cây RAM của phiên. Đầu ra mới hoàn toàn, không ghi đè phiên trước; không xóa đầu vào. `mpeg4` chỉ dành đo đối chứng giải mã/scale/mã hóa, không phải cam kết tương thích HLS trên Android.

Job tối đa 24 giây nội dung, một luồng nice 19, CPU 60 giây, deadline 15–90 giây, dừng khi RAM khả dụng dưới 32 MiB. fMP4 HLS mục tiêu 2 giây/đoạn, playlist 3 đoạn, xóa đoạn cũ, init riêng, ghi tệp tạm rồi đổi tên. Giới hạn file 16.384 block theo shell; không phải tổng giới hạn mọi tệp. Job ghi progress, RSS/RAM và lý do watchdog để kiểm tra. Không tạo listener, không mở firewall và không đăng ký chạy nền; nếu cần thu đoạn, chỉ dùng listener loopback và SSH tunnel trong phiên thử có kiểm soát.
