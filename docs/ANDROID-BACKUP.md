# Ảnh, video và sao lưu trong My Nas 2.4.32

## Chọn nơi lấy ảnh trên NAS

Trong **Bộ sưu tập**, mở **Chọn ổ hoặc thư mục NAS / Nguồn NAS**, chọn **Thêm thư mục NAS**, rồi chọn ổ chia sẻ và thư mục chứa ảnh. Có thể chọn nhiều nguồn ở DANGKHOA, BITLOCKER hoặc ổ chia sẻ khác mà tài khoản được phép đọc. Ổ BitLocker cần được mở khóa và gắn trước.

**Ảnh trên NAS** gom ảnh/video từ các nguồn này để xem; không chép hoặc di chuyển dữ liệu. App tự kiểm tra mục mới khi đang mở và kết nối, đồng thời có nút Làm mới. Thiết lập nguồn được lưu riêng theo NAS và tài khoản. Đây là nơi lấy ảnh để xem, độc lập với nguồn ảnh điện thoại và thư mục đích của tác vụ sao lưu.

Mỗi lượt duyệt có giới hạn 300 thư mục, 5.000 ảnh/video, 12 cấp thư mục và 200 trang; trang thư mục tối đa 500 mục. Khi đạt giới hạn, app thông báo để chọn nguồn cụ thể hơn. Không tự quét mọi ổ hoặc dữ liệu riêng của ứng dụng khác.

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
5. Chọn **Khi có ảnh mới** để Android tự lên lịch kiểm tra khi thư viện thay đổi. **Theo lịch** dành cho lượt kiểm tra 15 phút / 1 giờ / 6 giờ / 1 ngày. Chọn điều kiện Wi-Fi không tính phí và đang sạc theo nhu cầu. Mặc định chỉ mạng không tính phí, yêu cầu pin không yếu, tự sao lưu **tắt**; hồ sơ cũ giữ chế độ theo lịch cho đến khi bạn đổi và lưu.
6. Bật **Tự động sao lưu** và bấm **Lưu thiết lập**. Cho phép thông báo để xem tiến trình khi có tệp cần gửi; không có thông báo sao lưu thường trực lúc chờ. Hoặc giữ tự động tắt rồi bấm **Sao lưu ngay** sau khi lưu để chạy một lượt.

Nút **Sao lưu ngay** vẫn tuân theo điều kiện mạng/sạc/pin. Khi vừa sửa thiết lập, lưu trước khi chạy. **Bật sao lưu tự động** khôi phục lịch theo dõi. Tắt công tắc **Tự động sao lưu** hủy các lượt đang chờ/chạy. Nút **Dừng lượt này** trên thông báo chỉ hủy lượt hiện tại; lịch tự động vẫn được giữ.

## Tự kết nối khi mở app

Ở **ảnh đại diện → Kết nối NAS**, bật **Nhớ đăng nhập** khi kết nối thành công. Lần mở tiếp theo app tự kết nối đúng NAS/tài khoản/chế độ đã nhớ. Từ xa chờ Tailscale sẵn sàng; LAN kết nối trực tiếp. Thiếu mật khẩu hoặc chưa đăng nhập Tailscale thì giữ màn thiết lập. Đổi địa chỉ/tài khoản không tự gửi mật khẩu cũ sang nơi mới. Sau khi chủ động ngắt kết nối hoặc hủy, app không tự nối lại ngay trong cùng phiên mở.

## Sao lưu lại ảnh đã xóa trên NAS

Nếu bản gốc **vẫn còn trên điện thoại**, mở **ảnh đại diện → Sao lưu → Sao lưu lại từ đầu → Kiểm tra và sao lưu lại**. App kiểm tra lại các phiên bản nguồn, nhận lại bản có sẵn theo đường dẫn phiên bản/kích thước và gửi bù bản thiếu. Giữ lịch sử, không xóa ảnh NAS hoặc ảnh điện thoại. Hãy chờ lượt gửi hiện tại kết thúc trước khi dùng. Nút **Hủy** không thay đổi chỉ mục hoặc khởi động quét lại.

Đây là kiểm tra theo mã phiên bản và kích thước, không phải đối chiếu hash toàn bộ ảnh NAS. Tệp đã đổi tên/chuyển sang nơi khác có thể được xem là thiếu tại đường dẫn dự kiến. Nếu bản gốc cũng đã bị xóa khỏi điện thoại, cần khôi phục từ nơi khác trước.

## Truyền nhiều đoạn của một tệp

Mở **ảnh đại diện → Sao lưu → Luồng truyền dữ liệu**, chọn **1–4 luồng**; mặc định **2 luồng**. Thiết lập áp dụng cho lượt truyền tiếp theo của sao lưu, tải lên và tải xuống, kể cả khi chỉ chọn **một tệp**. Tải lên vẫn cho phép chọn nhiều tệp trong bộ chọn Android.

App đọc/ghi các đoạn ở những vị trí khác nhau trong cùng tệp. Tổng số đoạn truyền dữ liệu cùng lúc của tất cả tệp được giới hạn ở mức đã chọn; chọn 4 không nhân thành 16 khi gửi 4 tệp. Đoạn lớn nhất 1 MiB; tệp nhỏ dùng ít luồng hơn. Không tạo nhiều bản ảnh/video trên NAS. Đích Android không hỗ trợ ghi theo vị trí, chẳng hạn một số nhà cung cấp tài liệu dạng luồng, được tải tuần tự.

Sao lưu ghi nhận tiến độ bền vững sau từng cửa sổ tối đa 16 MiB. Sau gián đoạn, app chỉ gửi tiếp từ phần đã xác nhận; đoạn dở có thể được gửi lại. Không dùng kích thước tệp tạm làm bằng chứng đã nhận đủ vì các đoạn có thể đến không theo thứ tự. Tệp dở tuần tự từ bản cũ được tiếp nhận. Tải lên/tải xuống thủ công chưa hỗ trợ tiếp tục sau khi khởi động lại app.

Tệp tải lên chỉ xuất hiện ở tên đích khi các đoạn đã xong, đồng bộ và đổi tên thành công; không ghi đè tên đã có. Tải xuống giữ tên riêng khi trùng. Hủy dừng hàng đợi và các lượt đang truyền. Nhiều luồng không làm tăng giới hạn CPU/USB, tốc độ Internet hoặc đường relay Tailscale; giảm về 1–2 nếu router quá tải. [Ảnh hướng dẫn và kết quả đo Samsung](../reports/2026-12-05-single-file-ranges/README.md).

## Cách lưu dữ liệu

- Một chiều từ thư mục được chọn trên điện thoại lên NAS; không xóa ảnh điện thoại và không đồng bộ thao tác xóa từ NAS về điện thoại.
- Bản sao mới giữ tên tệp và thư mục nguồn: `<thu-muc-dich>/<thu-muc-nguon>/<ten-goc>`, không tự tạo thư mục năm/tháng. Ví dụ `DCIM/Camera/IMG_0001.jpg` được sao lưu thành `Albums/DCIM/Camera/IMG_0001.jpg`. Ký tự mà hệ thống tệp không hỗ trợ được thay bằng ký tự an toàn; tên gốc vẫn được lưu trong metadata.
- Khi cùng đường dẫn đã có tệp khác nội dung, app giữ cả hai: phiên bản sau nằm trong `MyNas-versions/<ma-noi-dung>/<ten-goc>`. Tên ảnh không bị thêm mã hash hoặc số thứ tự; không ghi đè bản đã có. Nếu nội dung đã giống nhau, app nhận lại bản đó thay vì gửi thêm.
- Phiên bản được nhận bằng URI, kích thước và thời điểm sửa; provider thiếu thời điểm sửa dùng hash nội dung. Chỉnh sửa ảnh tại nguồn được sao lưu thành phiên bản mới khi metadata phản ánh thay đổi. Provider báo sai metadata có thể cần chọn nguồn từ bộ nhớ máy để hoạt động chính xác.
- Chỉ ghi hoàn tất sau khi đã gửi đủ, lưu thời gian sửa và đổi tên tệp tạm thành công. Lượt sau bỏ qua các phiên bản đã có trong chỉ mục, tiếp tục tệp chưa hoàn tất; cài đè giữ chỉ mục cũ. Nếu bạn xóa bản sao trên NAS, quét thường không tự tải lại. Dùng **Sao lưu lại từ đầu** để chủ động kiểm tra và gửi bù. Đổi thư mục đích sẽ tạo tập sao lưu mới.
- **Đã sao lưu** hiển thị số phiên bản đã ghi nhận tại nơi lưu hiện tại và 50 mục hoàn tất gần nhất. Bấm một mục để xem tên, đường dẫn, dung lượng và ngày. Ngày chụp/quay lấy từ MediaStore nếu có; nếu Android không cung cấp thì JSON ghi `takenMillis: 0` và giao diện ghi rõ **Sửa**, không coi ngày gửi lên là ngày chụp. Ngày chụp nhúng trong EXIF vẫn nằm trong dữ liệu gốc. Bản sao mới giữ thời gian sửa nguồn trên hệ thống tệp NAS; metadata nằm trong ảnh/video được truyền theo dữ liệu nguồn mà Android cho phép đọc.
- Cấu trúc năm/tháng cũ được giữ nguyên. Khi quét lại, app bổ sung thông tin lịch sử cho chỉ mục cũ; không gửi lại chỉ vì đổi bố cục. Nếu còn bản cũ/gửi dở đúng phiên bản trên NAS, app nhận lại đường dẫn đó để hoàn tất. Không tự di chuyển hoặc xóa dữ liệu cũ.
- Tệp gửi dở nằm ở tên ẩn `.khoanas-*.part` rồi đổi tên khi hoàn tất. Sau mất mạng, lượt sau có thể gửi tiếp. Nếu đổi nguồn/đích, tệp tạm cũ có thể còn lại; chỉ xóa khi chắc không có lượt sao lưu đang dùng.
- Sao lưu truyền dữ liệu gốc, không nén lại hoặc giảm độ phân giải. EXIF, XMP, hồ sơ màu và metadata nằm trong video được giữ theo các byte mà Android cho phép đọc. Với ảnh trong thư viện Android 10 trở lên, **Giữ metadata gốc** yêu cầu quyền đọc vị trí ảnh để đọc bản chưa bị Android ẩn GPS; app hiển thị trạng thái quyền. Nếu chưa cấp quyền, không nên coi bản sao là đã giữ đầy đủ GPS. [Cách Android xử lý metadata ảnh](https://developer.android.com/training/data-storage/shared/media#location-info-photos). Bản sửa từ trình cắt ảnh là JPEG riêng. NAS BitLocker vẫn được mã hóa ở lớp ổ đĩa.
- Ngày chụp/quay, MIME, tên và thư mục gốc, kích thước, thời gian sửa và SHA-256 còn được ghi vào tệp JSON trong thư mục ẩn `.mynas-metadata` cạnh bản sao. Thông tin này không chỉ nằm trong cơ sở dữ liệu của điện thoại; khi sao chép cả bộ sao lưu sang ổ khác, hãy giữ thư mục ẩn này. Dữ liệu ảnh/video gốc không phụ thuộc tệp JSON để mở được.
- Tải xuống gợi ý tên gốc khi có metadata tương ứng; nội dung ảnh/video vẫn được truyền nguyên vẹn. Android hoặc nơi lưu có thể đặt thời gian tạo/sửa của hệ thống tệp theo lúc tải; ngày chụp được nhúng trong ảnh vẫn giữ nguyên. Các bản sao cũ giữ đường dẫn và chỉ mục cũ để tránh gửi trùng; không tự đổi tên hàng loạt hoặc đọc hash toàn bộ thư viện khi mở app.

## Theo dõi ảnh mới và thông báo

**Khi có ảnh mới** dùng WorkManager nhận thay đổi MediaStore/thư mục, gom thay đổi rồi chạy quét; lịch dự phòng kiểm tra khoảng mỗi 15 phút. Ảnh/video đã có biên nhận hợp lệ được bỏ qua. Lúc không có bản cần xử lý, không mở phiên SMB sao lưu và không giữ thông báo nền thường trực. Ngắt kết nối duyệt NAS không tắt lịch sao lưu.

Khi tìm thấy phiên bản cần gửi/kiểm tra và đã kết nối NAS, thông báo **My Nas • Đang sao lưu ảnh và video** hiện tên/tiến trình. Nhiều tệp có thể truyền cùng lúc theo thiết lập. Kết thúc hoặc hủy thì thông báo biến mất. App không tắt kênh thông báo toàn hệ thống để che dịch vụ.

Thời điểm chạy phụ thuộc mạng/sạc/pin, quyền đọc, Doze và lịch Android; đây không phải cam kết nhận ảnh ngay lập tức hoặc giữ socket 24/7. Provider thư mục có thể không phát sự kiện đầy đủ, khi đó lịch dự phòng kiểm tra bù. Mỗi lượt có giới hạn thời gian, giữ chỉ mục và tệp dở để tiếp tục. Ảnh/video có `.nomedia` hoặc chưa được MediaStore lập chỉ mục có thể cần nguồn thư mục tự chọn.

Tác vụ dài đang truyền dùng foreground worker kèm thông báo theo [tài liệu Android](https://developer.android.com/develop/background-work/background-tasks/persistent/how-to/long-running). Android 16 có thể giới hạn quota của các job này; không bảo đảm sao lưu tức thì khi hệ thống hạn chế nền. [Cơ chế content trigger và thời gian gom thay đổi](https://developer.android.com/reference/androidx/work/Constraints.Builder).

## Chạy nền và xử lý lỗi

Lịch dự phòng và chế độ Theo lịch dùng [Android WorkManager](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work), vì vậy Android có thể hoãn theo pin/mạng/Doze. Khởi động lại điện thoại khôi phục tác vụ đã lên lịch; mở app sẽ đăng ký lại lịch theo dõi nếu đã bật. Buộc dừng app sẽ ngừng lịch cho đến khi mở lại. Gỡ app/xóa dữ liệu làm mất thiết lập và chỉ mục, nhưng không xóa dữ liệu đã lưu trên NAS.

Nếu Samsung hạn chế chạy nền, kiểm tra **Cài đặt → Ứng dụng → My Nas → Pin**, quyền thông báo và danh sách ứng dụng ngủ. Tên mục phụ thuộc One UI. Chỉ bật điều kiện chạy nền phù hợp nhu cầu và dung lượng pin; việc này không bỏ giới hạn chạy nền của Android.

Thiết lập/mật khẩu sao lưu mã hóa bằng khóa Android Keystore và chỉ dùng trong app. Không hiện mật khẩu đã lưu, không đưa vào URL/log/Git. Chọn lại thư mục nếu quyền đọc bị thu hồi. Sau khi đổi mật khẩu SMB, cập nhật mật khẩu trong thiết lập sao lưu.

Nếu chậm, kiểm tra LAN hay từ xa, đường Tailscale direct hay relay, tốc độ upload Internet phía NAS và tải CPU/USB router. Đường Windows → router trong lần đo 30/10 đi DERP Hong Kong khoảng 49–57 ms; chưa xác minh đường Samsung. Không suy ra tốc độ mới từ số liệu đó. [Giải thích đường truyền của Tailscale](https://tailscale.com/docs/reference/connection-types).

**Phạm vi kiểm thử 2.3:** kiểm thử UI/đường dẫn/range video và gửi tiếp có kết quả trong [báo cáo](../reports/2026-10-30-android-2.3/README.md). Chưa xác minh sao lưu nền qua router thật/4G khi router đang mất truy cập quản trị.

**Kiểm thử hiện tại 2.4.29:** xem [truyền nhiều đoạn trong một tệp, khôi phục tệp dở và kiểm thử Samsung](../reports/2026-12-05-single-file-ranges/README.md).
