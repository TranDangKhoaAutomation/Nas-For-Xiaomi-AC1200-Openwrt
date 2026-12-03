# Khoa NAS 2.4.16 — sao lưu liên tục

Đã cài lên Samsung A15, giữ dữ liệu cũ. Hiện bật tự quét cả ảnh và video trong thư viện được cấp quyền, dùng Tailscale nhúng và đích **DANGKHOA/Anh-sao-luu**; chỉ mạng không tính phí. Thời gian tắt màn hình đã trả lại 30 giây sau kiểm thử.

## Thay đổi

Thêm **Toàn bộ ảnh và video / Thư mục tự chọn**, cùng **Liên tục / Theo lịch** trong Sao lưu. Nguồn toàn bộ dùng MediaStore và quyền ảnh/video Android; tệp mới tự được đưa vào hàng đợi. Không duyệt dữ liệu riêng của ứng dụng khác, Android/data hoặc Android/obb. Quyền một phần được hiển thị đúng phạm vi. Bật tự động rồi lưu để khởi chạy dịch vụ có thông báo. Hồ sơ cũ giữ nguồn thư mục và chế độ theo lịch cho đến khi người dùng chọn đổi; cấu hình mới vẫn tắt tự động mặc định.

Phiên SMB sao lưu độc lập với trình duyệt tệp. Mất mạng tự thử lại có giãn thời gian; kết nối hợp lệ được kiểm tra định kỳ. Nội dung thay đổi đánh thức lượt quét, có kiểm tra bù khi nhà cung cấp thư mục không gửi sự kiện. Tệp gửi dở tiếp tục qua `.part`; tệp hoàn tất được ghi chỉ mục. Hết thời gian một lượt thì tiếp tục lượt sau, không kết thúc dịch vụ.

Mật khẩu sao lưu lưu mã hóa bằng Android Keystore. Chỉ dùng lại đăng nhập NAS đã nhớ khi IP, tài khoản và chế độ LAN/Tailscale trùng khớp. Không gửi mật khẩu qua liên kết hoặc đưa vào báo cáo.

Giao diện bốn tab dùng chung Material 3, có sáng/tối theo hệ thống, bố cục danh sách và thanh công cụ. Trang Sao lưu dùng một công tắc chính, mục thiết lập gọn; lưới tệp liền mạch và chọn NAS bằng hộp thoại tiêu chuẩn. Máy thử đang ở chế độ tối; bố cục sáng được kiểm tra trong widget tests.

## Kiểm chứng mã và bản dựng

| Kiểm tra | Kết quả |
|---|---|
| `flutter analyze --no-pub lib test` | Đạt, không có vấn đề |
| `flutter test --no-pub` | 55 kiểm thử đạt |
| `:app:testDebugUnitTest` | 16 kiểm thử đạt, 0 lỗi |
| `go test ./nasnet` | Đạt; có gửi tiếp sau gián đoạn và phát hiện phiên đã đóng |
| Gomobile AAR arm64/x86_64 | Đã dựng lại với `BackupPing` |

Kiểm thử giao diện xác minh hồ sơ cũ không tự đổi sang liên tục, lưu cấu hình trước khi bắt đầu dịch vụ, và nút Dừng gọi hủy sao lưu. Kiểm thử mật khẩu ngăn dùng lại khi đổi máy chủ, tài khoản hoặc tuyến mạng. Kiểm thử native xác minh phiên sao lưu đã đóng báo lỗi và không tác động phiên xem tệp.

Kiểm thử Quay lại đi qua `Album/Day → Album → /`, đóng hộp thoại trước khi lùi thư mục và chặn yêu cầu trùng khi bấm liên tiếp trong lúc đang chờ NAS. Trong thư mục con, app giữ nguyên khi truy cập thư mục chưa hoàn tất; ở gốc mới cho Android xử lý việc thoát.

## Kiểm thử Samsung A15 và NAS thật

Cơ chế nền được thử qua Tailscale nhúng trong app bằng ba bản sao của ảnh logo công khai, mỗi tệp 88.395 byte, nằm trong thư mục thử riêng. Ảnh thứ ba được thêm sau khi bấm Home; không bấm Sao lưu ngay. App tự phát hiện và chuyển lên NAS. Cả ba bản NAS khớp SHA-256 `09495b465e5e48d2e8274824f46c5caef8aa07df601237fbcc9e1fbf411c07ad` với nguồn. Kiểm tra Android xác nhận dịch vụ `dataSync` đang foreground trong lúc giao diện app ở nền.

Tiếp tục kiểm tra nguồn toàn bộ thư viện: thêm ảnh PNG và video MP4 vào Pictures rồi để app ở nền, không chọn từng tệp hay bấm Sao lưu ngay. Bốn tệp mẫu đã được đối chiếu trên NAS; PNG khớp hash ở trên, MP4 2.429.896 byte khớp `c78f3f9d3e4834a91e83a0fb0fd005348354329ea58443f4156407b5f6d80413`. Tệp bổ sung trên bản giao diện cuối cũng tự chuyển thành công. Hàng đợi ưu tiên tệp mới sau tệp đang truyền; tệp lớn và đường truyền có thể làm tăng thời gian chờ.

Đã dọn 7 tệp mẫu xác minh trên NAS và 4 tệp mẫu trong thư viện điện thoại bằng đúng đường dẫn thử. Sao lưu thật vẫn bật và dịch vụ nền vẫn chạy. Chi tiết phiên bản, checksum và phạm vi: [validation.json](validation.json).

Đây là bằng chứng gửi nền với dữ liệu thử, không phải phép đo tốc độ hay xác minh toàn bộ ảnh cá nhân đã sao lưu. Không mô phỏng mất mạng thật; không đăng nhập quản trị hay thực hiện thay đổi ổ đĩa trong đợt này. Android có thể che metadata vị trí ảnh khi không có quyền metadata; bản này không xin quyền đó. [Giới hạn về dữ liệu ảnh](../../docs/ANDROID-BACKUP.md).

## Hướng dẫn và ảnh trên Samsung

1. Mở **Kết nối**, đăng nhập Tailscale, chọn NAS và nhập SMB nếu chưa nhớ đăng nhập.
2. Trong **Sao lưu**, chọn **Toàn bộ ảnh và video** và cấp quyền tất cả qua Android. Chọn Ảnh/Video theo nhu cầu.
3. Mở **Thiết lập sao lưu** để đặt share, thư mục đích, kết nối và điều kiện mạng/sạc. Lưu khi mới thiết lập hoặc đã sửa.
4. Dùng công tắc **Tự động sao lưu** để bật/tắt ngay với cấu hình đã lưu. Tắt trước nếu cần sửa thông số khi đang truyền.
5. Đưa app xuống nền; tệp mới tự được quét và thêm vào hàng đợi. **Bật kết nối nền** xuất hiện khi Android đã tạm dừng dịch vụ.

| Kết nối | Nguồn ảnh/video và nơi lưu |
|---|---|
| <img src="images/connection.png" width="300" alt="Kết nối trên Samsung"> | <img src="images/backup-source.png" width="300" alt="Nguồn toàn bộ thư viện"> |

| Lưới tệp | Quay lại thư mục cha |
|---|---|
| <img src="images/files.png" width="300" alt="Lưới với tệp mẫu"> | <img src="images/back-parent.png" width="300" alt="Thư mục cha sau Quay lại"> |

Ảnh trong lưới là logo công khai dùng thử. Ảnh cấu hình không chứa ảnh cá nhân hoặc mật khẩu. Những mục bị mờ đang được khóa trong lúc truyền; công tắc chính vẫn có thể tắt sao lưu.

## Giới hạn cần hiểu

[Android 15+ giới hạn dịch vụ nền `dataSync` tổng 6 giờ mỗi 24 giờ](https://developer.android.com/develop/background-work/services/fgs/timeout). Dịch vụ xử lý `onTimeout`, đóng phiên và dừng; cấu hình, chỉ mục, tác vụ theo thay đổi và lịch dự phòng 15 phút vẫn được giữ. Mở lại app để tiếp tục phiên liên tục khi Android cho phép. Force-stop dừng lịch cho đến khi mở lại app.

Không coi kiểm thử tự động là bằng chứng sao lưu chạy liên tục 24 giờ trên Samsung hoặc qua 4G. Độ trễ sự kiện, trạng thái pin và hạn chế One UI ảnh hưởng thời gian gửi. Chi tiết thiết lập: [Hướng dẫn sao lưu](../../docs/ANDROID-BACKUP.md).
