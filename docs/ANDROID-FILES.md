# Xem tệp trực tiếp trong My Nas 2.4.18

Mở **Tệp**, chạm tên hoặc ảnh xem trước để đọc trong app. **Tải xuống** là thao tác riêng; việc xem không xuất tệp vào Downloads.

Dùng nút ở thanh công cụ để chuyển **Lưới / Danh sách**. Bấm tên thư mục trong đường dẫn để quay về cấp đó; nút ngôi nhà về gốc chia sẻ. Nút Quay lại trên thanh tiêu đề và cử chỉ Android đều lùi một cấp. Vào thư mục mới bắt đầu từ đầu; quay lại giữ vị trí cuộn trước đó. Menu **⋮** cạnh Làm mới có **Tạo thư mục** và **Tải lên**; menu cạnh mỗi tệp có thao tác riêng.

| Loại tệp | Cách xem |
|---|---|
| PDF | Chuyển trang, phóng to; tối đa 32 MiB và 2.000 trang |
| DOCX | Đọc đoạn văn và chữ trong bảng |
| XLSX | Đọc trang tính theo thứ tự, giá trị ô dạng chữ/số và kết quả công thức đã được lưu |
| PPTX | Đọc chữ theo thứ tự trang chiếu |
| ODT, ODS, ODP | Đọc nội dung chữ từ tài liệu OpenDocument |
| TXT, Markdown, CSV/TSV, JSON, log, YAML, XML/HTML, mã nguồn, SRT/VTT | Xem văn bản, chọn/sao chép chữ; tối đa 256 KiB đầu |
| Ảnh | Phóng to; cắt/xoay và lưu bản sao |
| Video, âm thanh | Phát theo phần, tua, tốc độ; video có tốc độ, phụ đề nếu có và Thông tin tệp |
| DOC/XLS/PPT nhị phân cũ, ZIP và định dạng khác | Chưa có trình xem tích hợp; tải xuống để dùng ứng dụng phù hợp |

Office là **xem nội dung với bố cục giản lược**, không phải bản in nguyên trang. Chưa dựng hình ảnh, biểu đồ, SmartArt, công thức toán, căn lề/phông hoặc định dạng ô Excel như bản gốc. Không tính lại công thức, chạy macro, mở liên kết hoặc tải nội dung nhúng từ Internet. Tài liệu có mật khẩu hoặc định dạng không phù hợp có thể không xem được.

Office cần đọc tệp ZIP vào cache riêng của app để mở, tối đa 32 MiB; tệp tạm được xóa khi thao tác mở hoàn tất/thất bại. Mỗi XML tối đa 2 MiB, tổng XML đọc 8 MiB, tối đa 5.000 thành phần; nội dung hiển thị tối đa 256 Ki ký tự. Giới hạn trang chiếu 100, trang tính 20 và 1.000 dòng/trang tính. Nội dung dài được đánh dấu **Đã rút gọn**; giới hạn cấu trúc bị vượt thì báo lỗi. Tệp gốc trên NAS giữ nguyên.

PDF/Office được xử lý trên điện thoại qua phiên SMB đã đăng nhập và HTTP loopback có token; không gửi tài liệu lên dịch vụ xem trực tuyến bên ngoài. Codec ảnh/âm thanh/video phụ thuộc Android. Tệp bị lỗi hoặc không được hỗ trợ có thông báo để chọn tải xuống nếu cần.

[Hướng dẫn video và phát nền](ANDROID-VIDEO.md) · [Sao lưu điện thoại lên NAS](ANDROID-BACKUP.md) · [Kiểm thử mới](../reports/2026-12-01-samsung-buffering/README.md).
