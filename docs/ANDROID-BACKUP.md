# Ảnh, video và sao lưu trong My Nas 2.4.26

**Trạng thái từng ảnh (2.4.26):** mở **Ảnh trên điện thoại** trong màn Ảnh/Sao lưu để thấy Đã sao lưu, Chưa sao lưu hoặc Đang gửi. Cùng dùng chỉ mục của bộ sao lưu; bản đã hoàn tất không gửi lại khi quét. [Hướng dẫn](../reports/2026-12-05-backup-badges/README.md).

Từ **2.4.25**, mở **ảnh đại diện → Sao lưu**, hoặc **Bộ sưu tập → Sao lưu điện thoại**. Lịch sử có tìm kiếm toàn bộ chỉ mục và Xem thêm; giao diện ảnh mới không thay đổi thiết lập sao lưu đã lưu.

## Xem ảnh và video

Mở **Tệp**, chọn chia sẻ và thư mục trên NAS. Chọn **Lưới** để xem hình thu nhỏ hoặc **Danh sách** để duyệt nhanh. Video có nhãn thời lượng khi thiết bị đọc được metadata. Chạm ảnh để phóng to; chạm video để phát, tạm dừng hoặc tua trực tiếp. Nút tải xuống vẫn có sẵn khi cần giữ tệp trên điện thoại.

Ảnh/video truyền qua phiên SMB đã đăng nhập và HTTP loopback riêng trong app. Không tạo liên kết công khai. Hình thu nhỏ có bộ nhớ đệm giới hạn; lần đầu cần đọc dữ liệu qua mạng nên có thể chậm. Codec như HEVC/HEIC/MKV phụ thuộc Android và phần cứng. Định dạng không hỗ trợ sẽ báo lỗi và cho tải xuống. Xem ảnh vẫn cần truyền dữ liệu ảnh; “xem trực tiếp” không có nghĩa là không dùng lưu lượng mạng.

## Cắt và xoay ảnh

1. Mở ảnh trên NAS, bấm biểu tượng bút **Cắt và xoay ảnh**.
2. Chờ lấy ảnh vào vùng tạm riêng của ứng dụng. Chỉnh khung cắt, xoay hoặc chọn tỉ lệ trong trình sửa.
3. Xác nhận rồi chọn **Lưu bản sao**. App tạo tệp `ten-anh_da-sua_<thoi-diem>.jpg` trong cùng thư mục NAS, giữ ảnh gốc.

Bản chỉnh sửa là JPEG chất lượng 95; ảnh có thể mất độ trong suốt/ảnh động và một số metadata. Nếu hủy, không gửi bản sửa lên NAS. Cần quyền ghi SMB. Không sửa video trong phiên bản này.

## Bật tự sao lưu

Tab **Sao lưu** hiển thị **Điện thoại → NAS · Giữ bản gốc**. Đây là sao lưu một chiều, không đồng bộ xóa hai chiều.

1. Mở **ảnh đại diện → Sao lưu**, chọn **Toàn bộ ảnh và video** rồi **Cấp quyền ảnh và video**. Chọn cho phép tất cả trong Android để quét toàn bộ thư viện, gồm ảnh chụp, ảnh màn hình và video trên bộ nhớ chung được Android lập chỉ mục. Không đọc dữ liệu riêng của app khác, `Android/data` hoặc `Android/obb`. Ảnh/video mới tự được thêm vào hàng đợi, không cần chọn lại từng tệp. Nếu chỉ cấp quyền một số mục, app hiển thị rõ và chỉ đọc những mục đó. [Quyền truy cập thư viện Android](https://developer.android.com/about/versions/14/changes/partial-photo-video-access).
   Nếu chỉ muốn một số thư mục, chọn **Thư mục tự chọn**, bấm thêm và cấp quyền Camera/Screenshots hoặc thư mục mong muốn. Tối đa 16 thư mục, gồm thư mục con. Hồ sơ cũ giữ nguồn thư mục cho tới khi đổi và lưu.
2. Chọn **Ảnh**, **Video** hoặc cả hai.
3. Mở **Thiết lập sao lưu**, nhập IP router, tên chia sẻ SMB, thư mục đích và tài khoản SMB. Có thể để trống mật khẩu nếu app đã nhớ đăng nhập đúng IP, tài khoản và chế độ LAN/Tailscale đó; nếu chưa, nhập mật khẩu SMB. Thông số chỉ lưu khi bạn bấm **Lưu thiết lập**.
4. Chọn kết nối từ xa qua Tailscale hoặc LAN. Với từ xa, đăng nhập Tailscale trong **ảnh đại diện → Kết nối NAS** trước.
5. Chọn **Liên tục** để giữ phiên sao lưu nền và nhận thay đổi ảnh/video. **Theo lịch** dành cho lượt kiểm tra 15 phút / 1 giờ / 6 giờ / 1 ngày. Chọn điều kiện Wi-Fi không tính phí và đang sạc theo nhu cầu. Mặc định chỉ mạng không tính phí, yêu cầu pin không yếu, tự sao lưu **tắt**; hồ sơ cũ giữ chế độ theo lịch cho đến khi bạn đổi và lưu.
6. Bật **Tự động sao lưu** và bấm **Lưu thiết lập**. Ở chế độ liên tục, cho phép thông báo để thấy trạng thái kết nối nền. Hoặc giữ tự động tắt rồi bấm **Sao lưu ngay** sau khi lưu để chạy một lượt.

Nút **Sao lưu ngay** vẫn tuân theo điều kiện mạng/sạc/pin. Khi vừa sửa thiết lập, lưu trước khi chạy. **Bật kết nối nền** xuất hiện nếu chế độ liên tục đang bật nhưng dịch vụ chưa chạy. Tắt công tắc **Tự động sao lưu**, hoặc **Dừng sao lưu** trên thông báo, hủy công việc đang chờ/chạy. Với cấu hình đã lưu, công tắc bật/tắt áp dụng ngay; nguồn hoặc nơi lưu vừa sửa cần bấm **Lưu thiết lập**.

## Cách lưu dữ liệu

- Một chiều từ thư mục được chọn trên điện thoại lên NAS; không xóa ảnh điện thoại và không đồng bộ thao tác xóa từ NAS về điện thoại.
- Bản sao mới lưu thẳng tại `<thu-muc-dich>/<ten>_<ma-phien-ban>.<duoi>`, không tạo thư mục thiết bị/năm/tháng. Mã phiên bản tránh trùng tên giữa tệp hoặc thiết bị.
- Phiên bản được nhận bằng URI, kích thước và thời điểm sửa; provider thiếu thời điểm sửa dùng hash nội dung. Chỉnh sửa ảnh tại nguồn được sao lưu thành phiên bản mới khi metadata phản ánh thay đổi. Provider báo sai metadata có thể cần chọn nguồn từ bộ nhớ máy để hoạt động chính xác.
- Chỉ ghi hoàn tất sau khi đã gửi đủ, lưu thời gian sửa và đổi tên tệp tạm thành công. Lượt sau bỏ qua các phiên bản đã có trong chỉ mục, tiếp tục tệp chưa hoàn tất; cài đè giữ chỉ mục cũ. Nếu bạn xóa bản sao trên NAS, chỉ mục không tự phát hiện việc xóa để tải lại. Đổi thư mục đích sẽ tạo tập sao lưu mới.
- **Đã sao lưu** hiển thị số phiên bản đã ghi nhận tại nơi lưu hiện tại và 50 mục hoàn tất gần nhất. Bấm một mục để xem tên, đường dẫn, dung lượng và ngày. Ngày chụp/quay lấy từ MediaStore nếu có; nếu thiếu thì ghi rõ **Sửa**, không coi ngày gửi lên là ngày chụp. Bản sao mới giữ thời gian sửa nguồn trên hệ thống tệp NAS; metadata nằm trong ảnh/video được truyền theo dữ liệu nguồn mà Android cho phép đọc.
- Cấu trúc năm/tháng cũ được giữ nguyên. Khi quét lại, app bổ sung thông tin lịch sử cho chỉ mục cũ; không gửi lại chỉ vì đổi bố cục. Nếu còn bản cũ/gửi dở đúng phiên bản trên NAS, app nhận lại đường dẫn đó để hoàn tất. Không tự di chuyển hoặc xóa dữ liệu cũ.
- Tệp gửi dở nằm ở tên ẩn `.khoanas-*.part` rồi đổi tên khi hoàn tất. Sau mất mạng, lượt sau có thể gửi tiếp. Nếu đổi nguồn/đích, tệp tạm cũ có thể còn lại; chỉ xóa khi chắc không có lượt sao lưu đang dùng.
- Không nén lại hoặc giảm độ phân giải ảnh/video trong sao lưu. Android có thể ẩn metadata vị trí ảnh khi app chưa được cấp quyền đọc metadata đó; bản hiện tại không xin quyền vị trí ảnh. Kiểm thử hash trong báo cáo áp dụng cho các tệp mẫu đã nêu, không khẳng định mọi ảnh cá nhân giữ nguyên EXIF. [Cách Android xử lý metadata ảnh](https://developer.android.com/training/data-storage/shared/media#location-info-photos). Bản sửa từ trình cắt ảnh là JPEG riêng. NAS BitLocker vẫn được mã hóa ở lớp ổ đĩa.

## Sao lưu liên tục

Khi chọn **Liên tục**, app dùng dịch vụ nền có thông báo **My Nas • Sao lưu liên tục** và một phiên SMB riêng. Đưa app xuống nền hoặc bấm **Ngắt kết nối NAS** ở trang Kết nối không tắt phiên sao lưu. Không cần giữ màn hình mở hoặc cài Tailscale riêng; từ xa vẫn cần đăng nhập Tailscale trong My Nas.

- Có thông báo thay đổi từ Android thì đợi khoảng 2 giây để gom thay đổi rồi kiểm tra thư mục được chọn. Không phải mọi nhà cung cấp thư mục đều gửi sự kiện; app kiểm tra bù khoảng mỗi phút khi dịch vụ đang chạy. Thời gian thực tế còn phụ thuộc Android và thời gian hoàn tất ghi ảnh/video.
- Kiểm tra phiên SMB khoảng 30 giây khi thiết bị cho phép chạy. Mất mạng hoặc phiên lỗi thì tự thử lại sau 5, 10, 20, 40 rồi tối đa 60 giây; không yêu cầu bấm Kết nối lại. Đổi mạng đánh thức bộ kiểm tra.
- Chỉ nối khi đủ điều kiện mạng/sạc/pin đã chọn. Chờ Wi-Fi hoặc sạc là trạng thái dự kiến, không phải lỗi. Không giữ CPU sáng liên tục khi chỉ đang chờ.
- Mỗi lượt quét có giới hạn thời gian. Nhiều tệp thì nối lại và tiếp tục lượt sau; chỉ mục và tệp `.part` giúp tránh gửi lại phần đã hoàn tất.
- Gửi tệp giữ nguyên chất lượng; đây là sao lưu một chiều. Xóa ảnh ở một bên không tự xóa bản ở bên kia.
- Quét toàn bộ thư viện dùng MediaStore, ưu tiên tệp mới trong mỗi loại ảnh/video; không yêu cầu quyền quản lý mọi tệp hoặc root. Ảnh bị ẩn bằng `.nomedia` hoặc chưa được Android lập chỉ mục có thể chưa xuất hiện; dùng nguồn thư mục tự chọn nếu cần sao lưu các thư mục đó.

“Liên tục” nghĩa là tự theo dõi và nối lại trong giới hạn Android; không bảo đảm một socket tồn tại 24/7. [Android 15 trở lên giới hạn dịch vụ `dataSync` chạy nền tổng cộng 6 giờ trong 24 giờ](https://developer.android.com/develop/background-work/services/fgs/timeout). Khi hệ thống báo hết thời gian, app đóng phiên và thông báo tạm dừng; vẫn giữ cấu hình, chỉ mục, tác vụ theo thay đổi nội dung và lịch dự phòng 15 phút. Mở app để tiếp tục phiên nền khi Android cho phép. Không tự khởi động lặp để né giới hạn.

## Chạy nền và xử lý lỗi

Lịch dự phòng và chế độ Theo lịch dùng [Android WorkManager](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work), vì vậy Android có thể hoãn theo pin/mạng/Doze. Khởi động lại điện thoại khôi phục tác vụ đã lên lịch; mở app để bật lại phiên liên tục. Buộc dừng app sẽ ngừng cả dịch vụ và lịch cho đến khi mở lại. Gỡ app/xóa dữ liệu làm mất thiết lập và chỉ mục, nhưng không xóa dữ liệu đã lưu trên NAS.

Nếu Samsung hạn chế chạy nền, kiểm tra **Cài đặt → Ứng dụng → My Nas → Pin**, quyền thông báo và danh sách ứng dụng ngủ. Tên mục phụ thuộc One UI. Chỉ bật điều kiện chạy nền phù hợp nhu cầu và dung lượng pin; việc này không bỏ giới hạn `dataSync` của Android.

Thiết lập/mật khẩu sao lưu mã hóa bằng khóa Android Keystore và chỉ dùng trong app. Không hiện mật khẩu đã lưu, không đưa vào URL/log/Git. Chọn lại thư mục nếu quyền đọc bị thu hồi. Sau khi đổi mật khẩu SMB, cập nhật mật khẩu trong thiết lập sao lưu.

Nếu chậm, kiểm tra LAN hay từ xa, đường Tailscale direct hay relay, tốc độ upload Internet phía NAS và tải CPU/USB router. Đường Windows → router trong lần đo 30/10 đi DERP Hong Kong khoảng 49–57 ms; chưa xác minh đường Samsung. Không suy ra tốc độ mới từ số liệu đó. [Giải thích đường truyền của Tailscale](https://tailscale.com/docs/reference/connection-types).

**Phạm vi kiểm thử 2.3:** kiểm thử UI/đường dẫn/range video và gửi tiếp có kết quả trong [báo cáo](../reports/2026-10-30-android-2.3/README.md). Chưa xác minh sao lưu nền qua router thật/4G khi router đang mất truy cập quản trị.
