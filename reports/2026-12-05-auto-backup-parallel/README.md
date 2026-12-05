# My Nas 2.4.28 — tự kết nối, sao lưu bù và truyền song song

Ngày 05/12/2026. © Trần Đăng Khoa. Thiết bị thử: Samsung Galaxy A15 và NAS OpenWrt Xiaomi MT7621, RAM khả dụng tổng 248.560 kB. Không dùng giả lập.

## Cách sử dụng

### Mở app và tự kết nối

Vào **ảnh đại diện → Kết nối NAS**, bật **Nhớ đăng nhập** khi kết nối đúng NAS. Lần mở tiếp theo app tự dùng cấu hình đó; với từ xa, chờ Tailscale sẵn sàng rồi mới đăng nhập SMB. Không cần bấm Kết nối NAS mỗi lần. Thiếu thông tin hoặc Tailscale đã đăng xuất thì giữ màn thiết lập. Chủ động hủy/ngắt kết nối được tôn trọng trong phiên mở hiện tại; đổi IP/tài khoản không tự gửi mật khẩu cũ sang đích khác.

Đã cài đè trên Samsung, giữ dữ liệu và xác nhận tự kết nối mà không chạm nút Kết nối NAS. Mật khẩu không xuất hiện trong báo cáo, URL, ảnh chụp hoặc nhật ký công khai.

### Đã xóa bản trên NAS và muốn sao lưu lại

Bản gốc phải còn trên điện thoại. Mở **ảnh đại diện → Sao lưu → Sao lưu lại từ đầu → Kiểm tra và sao lưu lại**. Chờ lượt gửi hiện tại kết thúc trước khi dùng.

<img src="images/phone-recheck-confirmation.png" width="360" alt="Hộp xác nhận Sao lưu lại từ đầu trên Samsung">

App kiểm tra lại các phiên bản nguồn đã chọn, dùng lại bản NAS đúng đường dẫn phiên bản/kích thước và gửi bù bản thiếu. Giữ các bản đã có, lịch sử và ảnh gốc. **Hủy** không đổi chỉ mục và không bắt đầu quét lại. Không xóa lịch sử để ép gửi toàn bộ lần nữa.

Nếu bản gốc cũng đã xóa trên điện thoại, chức năng này không tái tạo được ảnh. Kiểm tra lại dựa trên đường dẫn phiên bản và kích thước, không quét hash toàn NAS. Bản đã đổi tên/chuyển đi nơi khác có thể được xem là thiếu tại đích dự kiến. Mã phiên bản vẫn giữ cách nhận dạng cũ bằng URI/kích thước/ngày sửa; URI khác là tệp khác, không phải khử trùng lặp bằng nội dung/pixel.

**Giới hạn kiểm thử:** chỉ mở rồi Hủy hộp xác nhận trên hồ sơ thật. Không chạy sao lưu lại toàn bộ ảnh cá nhân. Luồng xác nhận, checkpoint chỉ mục và giữ 700 biên nhận được kiểm tra bằng bài thử riêng; bộ gửi qua SMB thật được thử bằng dữ liệu QA.

### Thông báo chỉ khi có việc cần xử lý

Bật **Tự động sao lưu**, chọn **Khi có ảnh mới**. Khi không có phiên bản cần xử lý, không giữ phiên SMB sao lưu hoặc thông báo chờ thường trực. Khi đã kết nối và có tệp cần gửi/kiểm tra, thông báo **My Nas • Đang sao lưu ảnh và video** hiện tiến trình; xong hoặc hủy thì tự biến mất. **Dừng lượt này** chỉ hủy lượt hiện tại, lịch tự động vẫn bật. Tắt công tắc trong Sao lưu mới tắt tự sao lưu.

![Sơ đồ sao lưu và gửi bù](images/backup-flow.svg)

WorkManager nhận thay đổi thư viện và có lịch kiểm tra bù 15 phút. Sự kiện tới giữa một lượt gửi được ghi nhận để chạy lượt tiếp theo; không bỏ qua vì lượt hiện tại đang bận. Lượt quét thường dùng lại một kết nối đọc chỉ mục cho các ảnh đã hoàn tất, chỉ mở tài nguyên truyền cho bản còn thiếu. Ngắt kết nối duyệt NAS không tắt lịch sao lưu.

Android có thể hoãn theo mạng/pin/sạc/Doze và quota; không cam kết nhận ảnh ngay lập tức hoặc giữ socket 24/7. Foreground worker đang truyền vẫn phải có thông báo; đây là thay đổi cách lên lịch khi chờ, không phải tắt kênh thông báo để che dịch vụ. Xem [tác vụ dài và quota Android 16](https://developer.android.com/develop/background-work/background-tasks/persistent/how-to/long-running), [content trigger](https://developer.android.com/reference/androidx/work/Constraints.Builder).

### Chọn số tệp truyền cùng lúc

Mở **ảnh đại diện → Sao lưu**, cuộn tới **Truyền tệp song song** và chọn **1–4 tệp**. Thiết lập áp dụng cho lượt tiếp theo của sao lưu, tải lên nhiều tệp và tải xuống các tệp đã chọn. Không cần sửa tài khoản. Mặc định khi cài mới là 2; máy Samsung thử được đặt 4 theo lần đo dưới đây. Tải lên cho phép chọn nhiều tệp trong bộ chọn Android; tải xuống hàng loạt chỉ chọn thư mục đích một lần.

<img src="images/phone-settings.png" width="360" alt="Thiết lập truyền 4 tệp cùng lúc trên Samsung">

Các tệp khác nhau truyền cùng lúc. Mỗi tệp sao lưu ghi tuần tự để phần gửi dở vẫn là tiền tố liên tục, có thể gửi tiếp sau mất mạng. Không ghi các đoạn lệch thứ tự rồi suy ra phần đã hoàn tất bằng kích thước tệp. Tải lên thủ công ghi tệp tạm trong đúng thư mục, đồng bộ dữ liệu rồi đổi tên, không ghi đè đích đã có. Hủy dừng cả lượt đang chạy và hàng đợi; tiến trình tính tổng các tệp. Tải xuống giữ tài liệu có sẵn, chọn tên khác khi trùng và chỉ dọn tệp mới chưa hoàn tất.

Đây là truyền song song nhiều tệp, không chia một video đơn lẻ thành bốn lượt gửi hoặc tạo các bản chất lượng thấp. Giữ nguyên chất lượng nguồn và phiên SMB có ký, Tailscale có mã hóa.

## Đo trên Samsung và router

Mỗi lượt dùng 4 JPEG QA mới, mỗi tệp 8.460.153 byte; tổng 33.840.612 byte ≈ 32,3 MiB. Tính từ lúc công bố ảnh vào thư viện đến khi thấy đủ bốn tên đích cuối trên NAS; không tính thời gian đẩy tệp thử từ PC vào vùng tạm điện thoại. Kiểm tra hash một lần sau khi xong, không vừa truyền vừa đọc lại toàn bộ ảnh. Đây là thời gian đầu cuối gồm lập chỉ mục/lên lịch/kết nối, không phải tốc độ đường truyền thuần.

| Số tệp cùng lúc | Thời gian | Tốc độ đầu cuối |
|---:|---:|---:|
| 1 | 55,110 giây | 0,586 MiB/s |
| 2 | 57,078 giây | 0,565 MiB/s |
| 4 | 45,406 giây | 0,711 MiB/s |

Trong các mẫu này, mức 4 giảm khoảng 18% thời gian so với mức 1; mức 2 không nhanh hơn mức 1. Không suy ra tăng tốc tuyến tính theo số luồng. Một mẫu đo 2 giây ở mức 4 thấy CPU NAS bận 84,6% và Tailscale nhận 1,903 MiB; mức tải/băng thông phía router còn giới hạn kết quả. Mỗi mức mới có một mẫu so sánh, chưa phải thống kê nhiều mạng/thiết bị. Tất cả ảnh thử khớp SHA-256 nguồn. Một lượt đầu vừa truyền vừa hash có thêm tải router nên bị loại khỏi bảng.

Phép đo dùng bản đóng gói lõi truyền 2.4.28 có hash ghi trong validation.json. Bản chốt bổ sung nối lượt quét khi ảnh tới giữa lúc gửi và giảm chi phí đọc chỉ mục của ảnh đã có; kết quả trên không được gán là phép đo lại toàn bộ APK chốt. Kiểm tra riêng APK chốt và checksum cài đặt được ghi bên dưới.

## Kiểm thử tự động

| Phạm vi | Kết quả |
|---|---|
| Flutter | 132 bài toàn bộ lúc chạy, thêm 1 bài thiết lập song song đạt |
| Phân tích mã app `lib test` | Không có vấn đề |
| JVM ứng dụng `:app:testDebugUnitTest` | 32 bài đạt |
| SQLite | 5 bài đạt; checkpoint, giữ khóa/timestamp và 700 biên nhận mẫu |
| Go/SMB | 41 bài đạt; 1 bài riêng cần fixture router bỏ qua |
| Gửi/tải SMB thật qua máy chủ loopback dùng tài khoản QA | 8 tệp × 4 luồng, tải lên rồi tải lại khớp từng byte; tổng tiến trình đúng, không ghi đè, tệp chưa bắt đầu tôn trọng hủy |
| Hàng đợi Android | Giới hạn số lượt chạy, chờ kết thúc trước trả kết quả, lỗi/hủy giải phóng lượt khác |
| Đóng thông báo | Ticker không đăng lại sau khi thông báo đã đóng |
| Bộ đóng gói | 5 bài đạt, 9 bài cần môi trường riêng bỏ qua |

Phạm vi phân tích app là `lib test`. Lệnh phân tích từ gốc còn đi vào trình sinh Pigeon của plugin video vendored, thiếu gói dev `pigeon` trong package app nên có 7 lỗi của trình sinh; không sửa plugin đó trong bản này. Không coi đó là kết quả đạt của toàn bộ thư mục phụ. Chi tiết máy đọc được: [validation.json](validation.json).


## APK chốt trên Samsung

Đã cài đè bản cuối, hash ARM64 **`20b63414300a0f38b0e4cb552f38828f3b6510c59f4ec5692ef81f64c0a97aef`**, tự kết nối NAS và giữ đăng nhập. Bản này dùng đúng nguồn đã lưu; nơi sao lưu hiện tại được đổi sang **Albums** trong thời gian kiểm thử, nên số biên nhận được tính theo nơi lưu mới. Không đổi lại thư mục cũ.

Hai JPEG mẫu được thêm lúc một lượt sao lưu vào Albums đang chạy, rồi app đưa xuống nền. Cả hai tự lên Albums và khớp hash nguồn, không bấm Sao lưu ngay để gửi chúng. Đợt đầu đang có video lớn, nên việc nhận ảnh mới không đồng nghĩa ảnh đó được gửi tức thì trước các lượt đang chạy.

Thông báo tiến trình còn hiện sau hai ảnh mẫu vì vẫn đang sao lưu các video khác. Một kiểm tra ban đầu đòi thông báo bằng 0 vào thời điểm đó là giả định sai của bộ thử, không phải trạng thái rảnh của app. Đã tạm tắt tự sao lưu để xác nhận thông báo biến mất, mở rồi Hủy hộp Sao lưu lại từ đầu, chụp thiết lập 4 tệp, sau đó **bật lại tự sao lưu** với nguồn và đích Albums đã lưu. Ảnh hướng dẫn phía trên được chụp trong khoảng tạm dừng này; chúng không phản ánh công tắc sau khi khôi phục.

Bộ kiểm thử JVM được chạy lại trên đúng nguồn cuối và đạt 32/32. Kiểm thử tải lên/tải xuống nhiều tệp được xác minh ở lớp SMB qua máy chủ dùng tài khoản QA; chưa chạy trọn bộ chọn tệp Android và bộ chọn thư mục tải xuống của chức năng mới trên Samsung trong lượt này. Tự sao lưu nhiều tệp và nhận ảnh mới có kiểm chứng trên Samsung/NAS thật.


## Dọn dữ liệu thử

Đã xóa đúng các ảnh QA còn hoạt động trên điện thoại và hai bản cuối trong Albums, sau khi đối chiếu hash; dọn thư mục/tệp tạm do bộ thử tạo và thư mục thử truyền chưa dùng. Không xóa ảnh/video cá nhân. Nhóm sao lưu cũ đã được chuyển vào thùng rác trong thời gian kiểm thử, nên giữ nguyên nhóm thùng rác đó, gồm những ảnh QA cũ bên trong; không tự xóa vĩnh viễn hoặc sửa cấu trúc thùng rác của người dùng. Biên nhận các lượt thử đã hoàn tất vẫn là lịch sử truyền.

Sao lưu tự động được bật lại với nguồn/đích hiện tại và mức 4 tệp; thời gian tắt màn hình Android trả về **30 giây**. Cờ giữ sáng khi đang xem trong My Nas được giữ theo chức năng đã có. APK, hướng dẫn và cấu hình phát hành đã được ghim checksum trong `distribution/release.json`.


## Phát hành

Đã cập nhật main và phát hành [2026.12.05.3 — My Nas 2.4.28](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.05.3). [GitHub Actions](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/actions/runs/47481828803) thành công; đủ bảy tệp, bản này là latest. Digest công bố khớp SHA256SUMS; các tệp ngoài ZIP khớp bytes/checksum bộ đã xác minh tại máy. APK base đang cài trên Samsung cũng được đọc hash trực tiếp và khớp APK ARM64 ghim phát hành.

ZIP được đối chiếu digest/checksum xuất từ CI, không tải lại toàn ZIP trong lượt này. Xem [bằng chứng phát hành](publication.json) và [kết quả kiểm thử](validation.json). Windows 1.1.0 giữ checksum bản đã phát hành; thay đổi của lượt này tập trung Android và tài liệu, không triển khai lại cấu hình router.
