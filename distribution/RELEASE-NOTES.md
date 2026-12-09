**My Nas 2026.12.09.1 — Windows 1.3.1: NAS, sao lưu và Tailscale trong một ứng dụng.**

- Một EXE Qt 6 với bốn mục Tệp tin, Sao lưu, Kết nối và Cài đặt; không cần cài Tailscale riêng để dùng My Nas.
- Cửa sổ giấy phép tích hợp hiển thị thông tin Qt, Go/Tailscale và toàn văn GPL/LGPL ngay trong My Nas.
- Duyệt share, tìm tệp, tải lên/xuống, xem ảnh, văn bản, PDF và phát âm thanh/video trong app. File Explorer vẫn dùng đường mạng của Windows.
- Sao lưu tăng dần từ thư mục Windows, chọn 1/2/4 luồng; tệp đã gửi được đối chiếu lại, bản thiếu trên NAS được gửi bù. Lịch tự động chạy khi My Nas còn mở và đã kết nối; không ghi đè hoặc xóa tệp nguồn.
- Nhớ mật khẩu tùy chọn bằng Windows Credential Manager, tách theo danh tính Tailscale; giữ lựa chọn khởi động Windows và danh sách IP cũ khi cập nhật.
- 79 kiểm thử Windows và hai gói Go đạt; EXE đã kiểm tra mã nhúng, PDF, Qt Multimedia và vòng đời engine riêng. Kết nối private tailnet thật đang chờ người dùng đăng nhập. [Ảnh, hướng dẫn và giới hạn kiểm chứng](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-08-windows-integrated/README.md).
- Android giữ bản 2.4.29. Hồ sơ router Samba/AES phần mềm vẫn đang qua gate 30 giờ; chưa kết luận ổn định dài hạn từ các phép thử ngắn.

**My Nas 2026.12.08.1 — hồ sơ SMB ngoài kernel và giữ cấu hình khi cập nhật.**

- Router đã chọn Samba giữ backend, tài khoản/quyền share, UUID và khóa BitLocker khi chạy lại bộ cài. Không dỡ KSMBD đang chạy hoặc tự di chuyển máy đang dùng backend cũ.
- Samba dùng UID riêng cho từng tài khoản, force-user không đặc quyền cho dữ liệu hiện có, ghi qua fsync trước xác nhận và lắng nghe LAN/Tailscale hiện tại. Giới hạn 32 SMB credits để giữ cửa sổ yêu cầu đang chờ gọn trên router nhỏ.
- Guard kiểm tra socket Tailscale cục bộ, xác nhận cùng PID/địa chỉ, có cooldown và giới hạn; không restart do mạng/DERP chậm hoặc khi người dùng Stop.
- Giữ AES phần mềm. Đây là biện pháp cô lập sau RCU stall trên MT7621, kernel vẫn 6.12.112. [Kết quả thực tế và giới hạn](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-08-userspace-smb/README.md).
- Android 2.4.29 và Windows 1.2.0 giữ nguyên các tệp đã xác minh trước đó; không cần cài lại app cho thay đổi router này.
- Hai lượt tải trước/sau reboot đạt 64/64 cặp tệp và 684/684 probe. Gate xác minh dài hạn 30 giờ còn chờ; chưa phát hành nhãn ổn định từ các lượt ngắn.

**My Nas 2026.12.06.1 — Windows 1.2.0: giao diện chuẩn Windows.**

- Qt Windows 11 style, màu hệ thống, Kết nối / Chung / Giới thiệu và Chi tiết thu gọn.
- My Nas, © Trần Đăng Khoa và logo GitHub. Giữ IP, lựa chọn khởi động và một phiên ứng dụng.
- 17 kiểm thử đạt; đã cài/kiểm tra trên Windows 11. Mã nhúng trong EXE khớp mã nguồn. [Ảnh và kiểm thử](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-06-windows-native/README.md).
- Android giữ bản 2.4.29.

**My Nas 2026.12.05.4 — Android 2.4.29: nhiều luồng trong một tệp.**

- Chia một tệp thành các đoạn đọc/ghi song song qua SMB. Chọn **ảnh đại diện → Sao lưu → Luồng truyền dữ liệu → 1–4 luồng**, mặc định 2. Dùng chung giới hạn giữa các tệp và các lượt sao lưu/tải lên/tải xuống; không nhân thành 16 luồng khi chọn 4 tệp.
- Sao lưu có mốc tiếp tục được ghi sau khi dữ liệu đã đồng bộ. Bỏ đoạn dở chưa xác nhận, tiếp nhận tệp tuần tự dở từ bản cũ; tên tệp hoàn tất chỉ xuất hiện sau khi truyền đủ. Tải thủ công chưa tiếp tục sau khi khởi động lại app.
- Bộ chọn Android không hỗ trợ ghi theo vị trí dùng tải tuần tự. Tệp nhỏ dùng ít luồng hơn; không tạo các bản chất lượng khác nhau trên NAS.
- Cài đè giữ tài khoản, Tailscale và hồ sơ sao lưu. Hiệu quả phụ thuộc NAS/mạng, không cam kết nhanh gấp bốn. [Cách dùng, ảnh và kiểm thử](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-05-single-file-ranges/README.md).

**My Nas 2026.12.05.3 — Android 2.4.28: tự kết nối và truyền nhiều tệp song song.**

- Mở app tự kết nối đúng NAS đã nhớ; chờ Tailscale sẵn sàng, tôn trọng ngắt kết nối/hủy và đăng xuất.
- **Sao lưu lại từ đầu** có xác nhận để kiểm tra và gửi bù bản thiếu khi ảnh gốc còn trên điện thoại; giữ lịch sử và các bản NAS đã có.
- Theo dõi ảnh mới bằng WorkManager, lịch kiểm tra bù 15 phút; không giữ dịch vụ/thông báo sao lưu khi chờ. Thông báo tiến trình chỉ hiện lúc có phiên bản cần xử lý rồi tự biến mất.
- Chọn 1–4 tệp cùng lúc cho sao lưu, tải lên nhiều tệp và tải xuống hàng loạt. Bỏ khóa SMB toàn lượt; tổng tiến trình và hủy áp dụng cả hàng đợi. Tải lên thủ công qua tệp tạm và đổi tên khi hoàn tất, không ghi đè bản có sẵn.
- Cài đè giữ dữ liệu và tài khoản. [Hướng dẫn, ảnh và kết quả thử](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-05-auto-backup-parallel/README.md).

**My Nas 2026.12.05.2 — Android 2.4.26: trạng thái sao lưu từng ảnh.**

- Thư viện ảnh điện thoại có Đã sao lưu / Chưa sao lưu / Đang gửi trên từng ô, bộ lọc, tìm tên và xem ảnh tại máy; đọc trạng thái khi NAS ngoại tuyến. Nguồn/quyền chưa xác minh không gán dấu xanh.
- Cùng dùng mã phiên bản với bộ gửi, giữ khóa cũ và lịch sử khi nâng chỉ mục; phiên bản đã xong không gửi lại. Giữ theo dõi ảnh mới, tự gửi và tiếp tục tệp dở theo thiết lập sao lưu.
- Kiểm tra lại phiên bản MediaStore theo lô, nhận thay đổi/xóa ngoài trang đầu. Ảnh NAS đối chiếu biên nhận theo tài khoản/đường dẫn/kích thước/ngày sửa; tệp NAS khác ghi Trên NAS.
- Giữ màn hình sáng khi My Nas ở phía trước; chuyển sang app khác trả lại chính sách màn hình của Android.
- Cài đè giữ dữ liệu. [Hướng dẫn và kiểm thử](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-05-backup-badges/README.md).

**My Nas 2026.12.05.1 — Android 2.4.25: thiết kế lại giao diện ảnh.**

- Sau khi dùng Google Photos trực tiếp trên Samsung: bố cục Ảnh · Bộ sưu tập · Tạo, thanh điều hướng nổi, tìm kiếm riêng, lưới bốn cột, chọn nhiều và thao tác phía dưới. Quản trị NAS/Tailscale/sao lưu từ ảnh đại diện.
- Trình xem ảnh nền đen: vuốt, phóng to, yêu thích, tải xuống, chỉnh sửa, thông tin, xóa; chạm ẩn/hiện điều khiển. Đổi thư mục nguồn trong Bộ sưu tập; thư mục nguồn cũ mất sẽ mở về gốc NAS với giải thích rõ.
- Thùng rác/Hoàn tác/Khôi phục trên đúng share, xác nhận riêng khi xóa vĩnh viễn; từ chối ghi đè mục trùng tên. Giữ bản gốc trên điện thoại.
- Tìm toàn bộ lịch sử sao lưu, phân trang và giữ chỉ mục cũ. Khóa bộ lọc khi chọn; nối lại một lần cho lệnh đọc hết hạn, không tự lặp lệnh ghi/xóa.
- Cài đè giữ dữ liệu và tài khoản. [Hướng dẫn, phạm vi và kiểm thử](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-google-photos-design/README.md).

**My Nas 2026.12.04.6 — an toàn trình tự dừng/khởi động NAS.**

- Chặn cron/hotplug và gắn trực tiếp khi dịch vụ đang tháo ổ để tắt máy; chờ thao tác gắn đang giữ khóa tối đa 15 lần, mỗi lần một giây; báo lỗi ổ bận thay vì bỏ qua. Khởi động dịch vụ cho phép tự gắn trở lại.
- Đã kiểm thử reboot router thật: tự mở BitLocker, cả hai phân vùng đọc/ghi, nội dung tệp mẫu giữ nguyên và ghi tiếp được; SSH/LuCI/SMB qua Tailscale hoạt động lại. Có thử đổi tên thiết bị USB từ sdb sang sda qua reboot.
- Android giữ bản 2.4.23, Windows giữ 1.1.0. Đây là cập nhật phía router. [Báo cáo và giới hạn khi mất điện đột ngột](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-nas-boot/README.md).

**My Nas 2026.12.04.5 — Android 2.4.23: giải phóng phiên SMB sau sao lưu.**

- Dừng sao lưu và hết hạn phiên đều gửi TREE_DISCONNECT/LOGOFF bằng ngữ cảnh dọn dẹp riêng, có hạn chờ 3 giây, rồi đóng TCP. Tránh chỉ đóng socket trong khi NAS vẫn giữ phiên/tệp cũ.
- Xóa phiên hết hạn khỏi danh sách; dừng đồng thời hoặc dừng lặp chỉ dọn một lần. Vẫn thử LOGOFF nếu đóng thư mục chia sẻ báo lỗi.
- Kiểm thử máy chủ SMB dùng một lần: 20 lượt dừng/hết hạn đều nhận xác nhận đóng phiên. Kiểm thử Samsung/NAS dùng dữ liệu mẫu riêng; xem kết quả trong báo cáo.
- Cài đè giữ dữ liệu và thiết lập. [Báo cáo](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-smb-session-cleanup/README.md).

**My Nas 2026.12.04.4 — Android 2.4.22: thông báo nổi và sửa xóa sau xem trước.**

- Thông báo Material nổi trên thanh điều hướng, gọn hai dòng, tự ẩn và có nút Chi tiết. Bỏ dải lỗi đỏ chiếm nội dung ở Tệp/Kết nối/Sao lưu. Hỗ trợ đọc đầy đủ trong hộp thoại có cuộn.
- Sửa đóng handle SMB sau khi yêu cầu ảnh/video bị hủy: CLOSE dùng ngữ cảnh dọn dẹp riêng có hạn chờ. Trước xóa/đổi tên, hủy URL/yêu cầu xem trước của đúng mục và chờ đóng tệp; giữ các luồng không liên quan.
- Bảo vệ đường dẫn đang nhận sao lưu, gồm tệp tạm và bố cục cũ: hướng dẫn dừng/chờ gửi xong thay vì cố xóa khi dữ liệu đang ghi. Không đổi quyền SMB hay tắt sao lưu tự động.
- Cài đè giữ thiết lập. [Báo cáo và ảnh](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-floating-notices-delete/README.md).

**My Nas 2026.12.04.3 — Android 2.4.21: thông báo dễ hiểu trong toàn app.**

- Phân loại lỗi tiếng Việt cho kết nối, thao tác tệp, tải lên/xuống, xem tài liệu/ảnh/video, phụ đề, ổ đĩa và sao lưu nền. Nói rõ bước xử lý; không hiện nguyên văn lỗi hệ thống hoặc đường dẫn kỹ thuật.
- Tệp đang được dùng: hướng dẫn đóng phần xem trước/ứng dụng đang mở tệp rồi thử lại. Xóa thư mục dở báo số mục hoàn tất và khả năng một số tệp con đã bị xóa. Tải nhiều dở giữ số tệp đã lưu.
- Phân biệt thiếu quyền, ổ chỉ đọc, hết dung lượng, lỗi đọc/ghi, lỗi tài khoản và mất mạng. Lỗi chưa biết nói rõ chưa xác định nguyên nhân.
- PDF/Office giữ nguyên nhân đã biết như quá 32 MiB, tài liệu khóa, quá giới hạn xử lý hoặc kết nối. Mục Ổ đĩa hiển thị kết quả lỗi của tác vụ router.
- Cài đè giữ dữ liệu và thiết lập. [Báo cáo có ảnh](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-friendly-errors/README.md).

**My Nas 2026.12.04.2 — Android 2.4.20: hoàn tất giao diện chọn nhiều.**

- Bàn phím không mở lại khi chọn nhiều mục từ menu hoặc nhấn giữ. Trong chế độ chọn, ô tìm tạm chỉ đọc; bỏ chọn để sửa từ tìm kiếm. Bộ lọc và các thao tác vẫn dùng được.
- Giữ tìm không dấu, lọc loại tệp, tải nhiều vào một thư mục Android, tránh ghi đè tệp đã có, xóa nhiều/xóa thư mục có xác nhận và thử lại kết nối SMB.
- Cài đè lên bản hiện có, giữ thiết lập. [Báo cáo và ảnh Samsung](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-file-tools/README.md).

**My Nas 2026.12.04.1 — Android 2.4.19: tìm, lọc và chọn nhiều tệp.**

- Tìm tên ngay trong thư mục hiện tại, không phân biệt dấu và chữ hoa; lọc Ảnh, Video, Âm thanh, Tài liệu, Thư mục.
- Nhấn giữ hoặc chọn Chọn nhiều trong menu ⋮. Chọn tất cả chỉ áp dụng các mục đang hiển thị. Quay lại bỏ chế độ chọn trước khi lùi thư mục.
- Tải nhiều tệp với một lần chọn thư mục Android, truyền trực tiếp theo từng khối. Tự thêm số khi trùng tên, giữ tệp đã có; có Hủy truyền tệp.
- Xóa nhiều mục và xóa thư mục có nội dung sau xác nhận rõ. Chặn xóa gốc chia sẻ/đường dẫn vượt thư mục; báo số mục đã xóa nếu bị gián đoạn.
- Một lần thử lại kết nối mới khi lỗi mạng tạm thời, giữ giới hạn chờ và hủy. Không tự thử lại lỗi tài khoản/mật khẩu. Sửa phân loại lỗi transport SMB và các thông báo lỗi tiếng Việt.
- [Hướng dẫn và kiểm thử trên Samsung](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-04-file-tools/README.md). Cài đè Android, không cần cài lại router.

**My Nas 2026.12.03.2 — Android 2.4.18: hoàn thiện giao diện toàn app.**

- Sao lưu mới lưu phẳng trong thư mục đích, không tạo năm/tháng; giữ thời gian sửa nguồn. Mục Đã sao lưu có lịch sử và ngày chụp/quay khi Android cung cấp, nếu thiếu ghi rõ ngày sửa. Nâng cấp chỉ mục tại chỗ, nhận lại tệp cũ/gửi dở để tránh sao lưu trùng khi đổi bố cục.
- Sửa mở chỉ mục sao lưu trên Android 8/9 và nhận diện mã SMB “không tìm thấy tệp” khi tạo bản sao mới.
- Nút Sao lưu ngay thử lại lượt đang chờ lịch lùi sau lỗi; giữ lượt truyền đang chạy và các điều kiện mạng/pin đã chọn.

- Đổi tên hiển thị, màn khởi động, thông báo sao lưu và trình phát thành My Nas; Giới thiệu ghi © Trần Đăng Khoa.
- Thanh đường dẫn bấm được, nút Quay lại trên tiêu đề; vào thư mục mới từ đầu, quay lại giữ vị trí cuộn.
- Một nút Lưới/Danh sách, tạo thư mục và tải lên trong menu ba chấm; giữ chạm để mở/xem trực tiếp.
- Ổ đĩa dùng danh sách Material, bấm để xem thông tin phân vùng, menu thao tác theo trạng thái và UUID. Giữ xác nhận trước khi tháo gắn.
- Kết nối dùng hàng trạng thái và bộ chọn NAS thống nhất; giữ một nút Kết nối/Ngắt kết nối. Hộp thoại và thành phần hệ thống trong app dùng tiếng Việt.
- Giữ sao lưu liên tục và trình phát hiện có. [Ảnh và phạm vi kiểm thử](../reports/2026-12-03-app-interface/README.md). Chỉ cập nhật Android không cần cài lại router.

**Khoa NAS 2026.12.03.1 — Android 2.4.16: sao lưu liên tục và tự nối lại.**

- Thống nhất Material 3 sáng/tối theo hệ thống ở cả bốn tab: bố cục danh sách gọn, ít thẻ lớn, lưới tệp liền mạch và hộp thoại chọn NAS chuẩn. Sao lưu có một công tắc chính; cấu hình đã lưu áp dụng bật/tắt ngay.
- Tự quét toàn bộ thư viện ảnh/video được cấp quyền qua Android, tự thêm tệp mới; không đọc Android/data hoặc Android/obb. Vẫn có nguồn thư mục tự chọn. Hiển thị rõ khi chỉ được cấp quyền một số ảnh.
- Nút/cử chỉ Quay lại lùi một cấp thư mục, không thoát app ngay khi đang trong thư mục con; bấm liên tiếp không tạo yêu cầu trùng.
- Chọn Liên tục trong Sao lưu, bật tự động rồi lưu: có thông báo nền, tự theo dõi ảnh/video mới, tự nối lại và gửi tiếp khi mất mạng. Có lịch dự phòng 15 phút khi Android tạm dừng dịch vụ.
- Phiên SMB riêng: Ngắt kết nối NAS ở trang Kết nối không tắt sao lưu. Dừng trong Sao lưu hoặc thông báo mới tắt tự động.
- Chỉ dùng lại mật khẩu NAS đã nhớ khi đúng IP/tài khoản/chế độ LAN hoặc Tailscale. Hồ sơ cũ giữ Theo lịch cho đến khi người dùng chọn đổi.
- Tôn trọng điều kiện Wi-Fi, sạc, pin và giới hạn dịch vụ dataSync Android; không cam kết socket 24/7. [Hướng dẫn](../docs/ANDROID-BACKUP.md) · [Kiểm thử](../reports/2026-12-03-continuous-backup/README.md).

**Khoa NAS 2026.12.02.8 — Android 2.4.13: trả lại hướng màn hình và chạm hiện điều khiển.**

- Lưu hướng dọc/ngang của trang trước khi vào toàn màn hình, giữ bản lưu khi dùng nút xoay, và khôi phục khi thoát toàn màn hình. Đóng video khôi phục hướng duyệt tệp theo chế độ khóa/tự xoay Android; xử lý Samsung thay đổi hướng khóa khi xoay video. App chỉ điều chỉnh hướng Activity, không ghi thiết lập xoay hệ thống.
- Khi điều khiển đang ẩn, chạm một lần chỉ hiện giao diện, giữ nguyên phát/tạm dừng. Chạm tiếp khi nút đang hiện mới đổi trạng thái. Chạm đúp vùng trái/phải vẫn tua ±10 giây.
- Gộp nút kết nối/ngắt NAS thành một nút theo trạng thái. Ngắt NAS không đăng xuất Tailscale.
- 27 kiểm thử trình phát và kết nối đạt; analyzer không có lỗi. Samsung A15 xác minh dọc/ngang sau khi thoát, thay đổi chế độ xoay hệ thống, thao tác chạm và vòng kết nối/ngắt/kết nối lại. [Ảnh và kết quả](../reports/2026-12-02-orientation-and-connection/README.md).

**Khoa NAS 2026.12.02.7 — Android 2.4.12: tự ẩn cả khi video đã kết thúc.**

- Sửa trường hợp người dùng đang thấy: video đã ở cuối (0:36/0:36) vẫn giữ thanh điều khiển và nút xoay hiện do điều kiện `isCompleted`. Bỏ điều kiện này khỏi bộ đếm và điều kiện hiển thị toàn màn hình.
- Sau 3 giây không thao tác, điều khiển tự ẩn khi phát, tạm dừng và đã hết video; chạm để hiện lại. Menu mở, kéo thanh tua hoặc đang đệm giữ điều khiển hiện.
- 21 kiểm thử player đạt; analyzer không có lỗi. Đã cài 2.4.12 lên Samsung A15 và xác minh bằng ảnh trước/sau ở ba trạng thái: tạm dừng, phát đến hết, vào toàn màn hình khi clip đã hết. [Kết quả và ảnh](../reports/2026-12-02-fullscreen-autohide/README.md).

**Khoa NAS 2026.12.02.6 — Android 2.4.11: tự ẩn điều khiển cả khi tạm dừng.**

- Ở toàn màn hình, bộ đếm 3 giây tiếp tục chạy sau khi tạm dừng. Khi hết giờ, thanh điều khiển và nút xoay ẩn; chạm video để hiện lại.
- Menu đang mở, thao tác kéo thanh tua và trạng thái đệm vẫn giữ điều khiển hiện. Kết thúc video cũng giữ nút Phát hiện để dễ phát lại.
- Kiểm tra Flutter tập trung: ca phát/tạm dừng/toàn màn hình đạt; analyzer không báo lỗi.

**Khoa NAS 2026.12.02.5 — Android 2.4.10: tăng thời gian chờ phản hồi HTTP khi phát video NAS.**

- Bản 2.4.9 đã tăng thời gian chờ của Flutter, nhưng Media3 vẫn dùng timeout đọc HTTP mặc định khoảng 8 giây; khi NAS trả Range chậm qua SMB/Tailscale, player nhận `SocketTimeoutException`. Bản 2.4.10 đặt timeout đọc HTTP Media3 thành 60 giây.
- Đã cài đè trên Samsung A15 và phát clip kiểm tra 30 giây từ NAS đến hết. Ảnh chụp giữa lượt phát ghi nhận 0:23/0:30 ở mốc 10 giây và clip đã hết ở mốc 20 giây; logcat không ghi `SocketTimeoutException` hoặc lỗi phát.
- Phép thử xác nhận clip kiểm tra, không bảo đảm mọi video/mạng đều hết đệm. Nếu tốc độ mạng thấp hơn bitrate video, app vẫn có thể phải đệm; timeout dài hơn cũng có thể khiến lỗi mạng chậm hiện hơn. Không chuyển mã hay tạo bản chất lượng thấp trên MT7621.

**Khoa NAS 2026.12.02.4 — Android 2.4.9: giảm khựng khi phát video.**

- SMB bắt đầu đọc 64 KiB để giữ thời gian mở thấp; sau 256 KiB dữ liệu đã gửi, bộ đệm tăng dần tối đa 1 MiB để giảm số lượt đọc nhỏ qua mạng. Khi tua, bộ đệm trở lại 64 KiB. Tối đa ba yêu cầu media hoạt động đồng thời, giới hạn khoảng 3 MiB bộ đệm.
- Video từ xa được tối đa 60 giây khởi tạo metadata và tối đa 60 giây nạp đủ đệm trước khi báo lỗi; màn hình vẫn hiện tiến trình mở/đệm.
- Giữ các điều khiển video 2.4.7: toàn màn hình tự ẩn sau 3 giây, chạm phát/tạm dừng, chạm đúp tua ±10 giây và bảng cài đặt trên video.

Kiểm thử: Go `go test ./nasnet` đã đạt ở lượt xây dựng bộ đệm 2.4.9; Flutter 47 bài, analyze và kiểm thử đóng gói đạt ở bản 2.4.10. Kiểm thử clip NAS trên Samsung xem báo cáo 2.4.10 bên trên.

**Khoa NAS 2026.12.02.2 — Android 2.4.7: tự ẩn điều khiển và cử chỉ video.**

- Toàn màn hình tự ẩn nút sau 3 giây không thao tác khi đang phát; hình không đổi kích thước. Tạm dừng, đệm, mở cài đặt hoặc kéo thanh tua giữ nút hiện.
- Chạm một lần vào video để phát/tạm dừng và hiện nút. Chạm đúp vùng trái/phải để lùi/tiến 10 giây, có phản hồi và không pause nhầm.


- Nút bánh răng mở bảng nổi ngay trên video, neo cạnh nút như cách bố trí YouTube; không còn BottomSheet/hiệu ứng trượt từ dưới lên. Menu tối, giá trị bên phải, menu con có nút quay lại; các mục ít dùng gom trong Cài đặt khác.
- Bỏ chọn Chất lượng. Thử chuyển mã 480p/360p thật trên MT7621 không tạo video kịp tốc độ xem; không đưa chế độ không đáp ứng vào app, không dùng Windows làm máy chuyển mã.
- Thêm Thông tin tệp: tên, vị trí trên NAS, loại, dung lượng, ngày sửa, thời lượng, độ phân giải; codec/fps/bitrate chỉ hiện khi đọc được. Mở thông tin không tạo lại player hoặc tải toàn bộ video, không hiện URL token/mật khẩu.
- Giữ xem trực tiếp theo Range, thumbnail/thời lượng, phát nền, tốc độ, phụ đề SRT/VTT, xoay, xem tài liệu và sao lưu một chiều điện thoại → NAS.

47 ca Flutter, analyze và 9 kiểm thử đóng gói/mapper đạt. Menu nổi/thông tin của 2.4.6 đã thử trên Samsung thật. [Kiểm thử cử chỉ 2.4.7](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-02-player-gestures/README.md). Phép thử router: đoạn 480p đầu 2 giây cần khoảng 31 giây; 360p cần khoảng 22 giây. H.264 phần mềm thiếu trong build chính thức, phần cứng không có thiết bị. Đã dọn môi trường RAM, giữ nguyên gói hệ thống, SMB, Tailscale và mount. [Báo cáo, số đo và ảnh](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/blob/main/reports/2026-12-02-hls-transcoding/README.md).

Phát bản gốc vẫn có thể đệm khi mạng không đủ bitrate. Không có chuyển mã HLS theo yêu cầu trong app đang dùng. Không phụ thuộc vào máy tính đang bật. Bộ thử nghiệm thủ công được giữ riêng trong mã nguồn, không được installer cài.

**Tải KhoaNAS-Ready.zip, giải nén và đọc BAT-DAU.txt.** Samsung dùng KhoaNAS-Android.apk; LDPlayer x86_64 dùng KhoaNAS-Android-x86_64.apk. Cài đè giữ dữ liệu, cùng chữ ký cũ. Windows giữ bản tiện ích mở NAS 1.1.0; không phải dịch vụ chuyển mã. Router giữ các bản sửa đã có; chỉ cập nhật Android thì không cần chạy lại installer router. Gói router dành riêng OpenWrt 25.12.6 / ramips/mt7621 / kernel 6.12.112, không dùng làm firmware Sysupgrade. Cài mới vẫn cần thông tin riêng; không đóng gói mật khẩu, khóa hoặc trạng thái Tailscale.
