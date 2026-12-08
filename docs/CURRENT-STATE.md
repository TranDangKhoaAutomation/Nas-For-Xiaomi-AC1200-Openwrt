# Trạng thái hệ thống — 08/12/2026

**08/12/2026, buổi sáng:** người dùng xác nhận không có quyền quản trị modem. [Đã thử hướng không cần quyền modem và so sánh relay Hong Kong/Singapore](../reports/2026-12-08-tailscale-direct/no-modem-access.md). Tệp 4 MiB qua Hong Kong mất 4,5–5,2 giây mỗi chiều, qua Singapore 5,6–8,0 giây; mọi cặp khớp hash, 25/25 kiểm tra cổng đạt. Đã trả cả Windows/NAS về tự chọn, hiện dùng Hong Kong; **chưa có direct hoặc tăng tốc mới được xác nhận**. Tailnet chưa có peer relay riêng. Đang cần thông tin có mạng khác ở đầu khách để thử NAT/direct. NAS vẫn cùng boot ID, uptime khoảng 23 giờ 20 phút, cả hai phân vùng RW.

**08/12/2026, đầu ngày:** [đã thử tạo đường Tailscale trực tiếp](../reports/2026-12-08-tailscale-direct/README.md), **chưa đạt**. Hai đầu báo mapping thay đổi theo đích; NAS nằm sau TP-Link WAN `192.168.1.3` và một thiết bị upstream. Đã thử lease UDP 41641 trên TP-Link, restun và 15 ping nhưng vẫn DERP Hong Kong; ánh xạ thử đã gỡ. Đã tiếp cận upstream `192.168.1.1` qua WAN, nhận trang Login HTTP 401; chưa xác minh WAN modem có IP công cộng hay CGNAT, đang cần thông tin quyền quản trị modem. Các thiết lập chẩn đoán tạm đã hoàn tác, công cụ tạm đã dọn; NAS giữ cùng boot ID, hai phân vùng RW, KSMBD 256 KiB giữ nguyên. Không có thay đổi modem hoặc cải thiện băng thông trực tiếp được xác nhận trong lượt này.

**Tối 07/12/2026:** [đã kiểm thử lại Explorer qua kết nối `openwrt` và điều chỉnh KSMBD](../reports/2026-12-07-explorer-performance/repeat-verification.md). Tên máy trỏ đúng NAS; IP vẫn từ chối thông tin đăng nhập trong phiên Windows hiện tại. Lượt đầu gặp WinError 59 và lỗi gửi SMB, router không reboot. Giảm đọc/ghi từ 1 MiB xuống 256 KiB, giữ transaction 1 MiB; sau restart riêng SMB, Windows kết nối lại và 3 vòng 4 MiB trên cả hai share đều khớp hash, 45/45 kiểm tra cổng đạt. Thư mục 421 mục liệt kê đầu vòng 0,51–0,67 giây, mở lại dưới 0,02 giây; tốc độ truyền vẫn dao động. Cấu hình đã lưu trong init trên router và mã nguồn bộ cài main, có backup/hoàn tác. Chưa bảo đảm ổn định lâu dài hoặc đường Tailscale trực tiếp; các gói release cũ chưa đổi theo mã nguồn mới.

Lượt 16 MiB lúc 21:50–21:51 cũng đạt trên cả hai share, gửi/đọc khoảng 16–17,5 giây mỗi hướng, 33/33 kiểm tra cổng đạt. Tổng sau chỉnh: **8/8 cặp truyền khớp hash, 78/78 kiểm tra cổng đạt**. Kiểm tra cuối cùng boot ID, hai phân vùng RW, không thêm lỗi gửi SMB hoặc lỗi storage trong phần log đã kiểm tra.

**07/12/2026, khoảng 19:40 GMT+7:** [kiểm tra lại sau gần 12 giờ](../reports/2026-12-07-explorer-performance/follow-up.md): Windows giữ nguyên cấu hình cache, NAS vẫn cùng phiên khởi động, cả hai phân vùng RW và không thấy lỗi storage mới trong phần log kiểm tra. Tailscale vẫn qua DERP Hong Kong (ba ping 56–76 ms). **Chưa đo lại tốc độ hoặc xác minh tự đăng nhập lại:** Windows không có phiên SMB mở; thông tin `nas` đã lưu bị NAS từ chối với mã 1326. Đang chờ người dùng đăng nhập trực tiếp trong Explorer bằng mật khẩu SMB hiện tại. Không tự đổi mật khẩu hoặc tắt bảo vệ SMB.

**07/12/2026, khoảng 08:31 GMT+7:** [đã tối ưu SMB client của Windows cho File Explorer/ổ Z:](../reports/2026-12-07-explorer-performance/README.md). Thư mục 421 mục liệt kê đầu lượt khoảng 0,66–1,07 giây sau thay đổi, lặp lại trong cache khoảng 0,001 giây; trước đó 2,44–3,89 giây. Đây là phép đo API tệp Windows, chưa đo thời gian vẽ giao diện/thumbnail. Tăng dung lượng cache, tắt bandwidth throttling; giữ thời gian cache và bảo vệ SMB. Có script áp dụng/hoàn tác kèm bản sao cấu hình gốc. **Chưa chứng minh tăng tốc chép tệp lớn:** đường PC → NAS vẫn DERP Hong Kong, phía NAS có hai lớp NAT; chưa thay cấu hình modem/router phía trước. NAS vẫn cùng phiên khởi động, hai phân vùng RW, không thấy lỗi storage mới trong lượt kiểm tra.

**07/12/2026, khoảng 07:52 GMT+7:** [phép thử AES phần mềm đã đạt trên router thật](../reports/2026-12-07-router-reboot/software-aes-verification.md). Đã vô hiệu hóa autoload EIP93, giữ `aes-cbc-eboiv`/BitLocker và khôi phục NTFS giới hạn sau xác nhận bản sao dữ liệu. **DANGKHOA và BITLOCKER hiện RW, tự gắn lại RW sau reboot sạch**. Windows ghi/đọc 4 × 8 MiB song song khớp hash; 147 kiểm tra cổng trong lượt truyền không lỗi. Sau reboot cuối, mỗi share tiếp tục qua thử 1 MiB và Downloads tạo/ghi/đọc/xóa được. Có một SSH timeout ngắn khi xử lý journal, không reboot; chưa chứng minh ổn định lâu dài hoặc nguyên nhân duy nhất của reset. Cấu hình AES phần mềm và log root-only được giữ trên router. Các trạng thái RO bên dưới là lịch sử.

**07/12/2026, khoảng 07:24 GMT+7:** [đã ghi nhận hai lần router khởi động lại bất thường](../reports/2026-12-07-router-reboot/README.md), khoảng 06:58:42 và 07:14:37, kèm mất đường Tailscale/SSH/SMB. Sau khi truy cập lại, **DANGKHOA và BitLocker đều RO vì NTFS dirty**; lượt khôi phục BitLocker tiếp theo bị ngắt ở bước đặt lại journal, chưa kiểm tra thành công. Đã bật log xoay vòng root-only trong bộ nhớ router để giữ bằng chứng qua reboot; chưa có log đủ xác nhận lỗi nguồn, watchdog, panic hay driver. Bản thử AES phần mềm lúc đó đang chờ xác nhận; kết quả áp dụng được ghi trong mục 07:52 bên trên. Kết quả RW 06:36 bên dưới là lịch sử.

**07/12/2026, khoảng 06:36 GMT+7:** [đã khôi phục ghi BitLocker từ xa bằng ntfsfix và sửa quyền riêng thư mục Downloads](../reports/2026-12-07-remote-ntfs-repair/README.md). Người dùng xác nhận bản sao độc lập trước sửa; hai kiểm tra sau sửa/clean unmount đạt, Windows SMB gửi/đọc lại 1 MiB khớp hash và xóa mẫu thành công. `DANGKHOA/HDD/Downloads` thiếu quyền ghi cho owner (0500); đã đổi riêng thư mục thành 0700, tạo/ghi/đọc/xóa mẫu qua Windows đạt. **Cả DANGKHOA và BitLocker hiện RW**, share cho phép ghi, SMB và reconcile mỗi phút hoạt động; không ghi nhận lỗi storage mới trong lượt sửa/kiểm tra. BitLocker vẫn mã hóa. Không reboot, không kiểm tra toàn bộ NTFS hoặc phần cứng; ntfsfix có phạm vi giới hạn. Trạng thái chỉ đọc ngày 06/12 bên dưới là lịch sử.

**06/12/2026:** [kiểm thử 2.4.29 trên Samsung và NAS thật](../reports/2026-12-05-single-file-ranges/follow-up-2026-12-06.md): tải lên/tải xuống khớp hash; một tệp 8 MiB ở 1/4 luồng mất 16,391/16,266 giây, chưa tăng tốc đáng kể. Đã bật lại sao lưu Albums và dọn mẫu. Ảnh mới giữa lượt gửi nhiều video có thể chờ lâu; mẫu lên sau khi khởi động lại lượt. **DANGKHOA đang đọc/ghi; BitLocker chỉ đọc vì NTFS3 báo dirty và yêu cầu CHKDSK**. Kết quả đọc/ghi BitLocker ngày 30/11 bên dưới là lịch sử.

**2.4.29:** chia một tệp thành các đoạn truyền song song, dùng chung giới hạn 1–4 luồng cho sao lưu, tải lên và tải xuống. [Cách dùng và kiểm thử](../reports/2026-12-05-single-file-ranges/README.md).

**05/12/2026 — 2.4.26:** [trạng thái sao lưu từng ảnh điện thoại, tự gửi tệp mới, dùng lại khóa chỉ mục cũ](../reports/2026-12-05-backup-badges/README.md).

**05/12/2026:** Android **My Nas 2.4.25** đã cài và kiểm tra trên Samsung: giao diện Ảnh · Bộ sưu tập · Tạo theo tham chiếu Google Photos, thùng rác/khôi phục, yêu thích, tìm lịch sử sao lưu. [Hướng dẫn và phạm vi](../reports/2026-12-04-google-photos-design/README.md).

Trong bản **2.4.13** trước đó, Samsung A15 đã xác minh khôi phục trang duyệt tệp dọc/ngang sau khi xoay và đóng video, bỏ khóa tạm khi thay đổi thiết lập xoay Android, chạm lần đầu chỉ hiện nút và lần sau mới phát, cùng vòng kết nối/ngắt/kết nối lại dùng một nút. 27 kiểm thử trình phát/kết nối và analyzer đạt. [Ảnh và kết quả](../reports/2026-12-02-orientation-and-connection/README.md). Giữ timeout HTTP Range Media3 60 giây; [phép thử đệm 2.4.10](../reports/2026-12-02-video-buffering/README.md) chỉ xác nhận clip mẫu. Không cam kết mọi mạng đều hết đệm.

Android **2.4.7** thêm tự ẩn điều khiển toàn màn hình 3 giây và chạm một/đúp để phát-tạm dừng/tua ±10 giây. Bản 2.4.6 bỏ chọn Chất lượng sau phép thử chuyển mã trên router không đạt; thay bằng **Thông tin tệp** và bảng cài đặt nổi trên video. Không có phụ thuộc Windows. Bảng thông tin dùng metadata sẵn có, không tải lại video hay tạo lại player. Samsung đã cài đè 2.4.7, xác minh menu/thông tin dọc và ngang, quay lại và đổi tốc độ; APK đã cài khớp SHA-256 bản phát hành. 47 ca Flutter, analyze và 9 kiểm thử đóng gói/mapper đạt; các lớp truyền SMB/Go, phát nền và đọc tài liệu giữ nguyên từ 2.4.5. [Thử nghiệm router và giao diện mới](../reports/2026-12-02-hls-transcoding/README.md). [Lượt 2.4.5 trên Samsung](../reports/2026-12-01-samsung-buffering/README.md) đã xác minh Home/tắt màn hình/Phát/Tạm dừng/Dừng, sao lưu lõi SMB và đọc tài liệu. Sao lưu một chiều điện thoại → NAS, chưa bật lịch ảnh cá nhân thay người dùng. Không cam kết hết đệm khi mạng không đủ bitrate. [Định dạng](ANDROID-FILES.md) · [Video](ANDROID-VIDEO.md).

SSH qua Tailscale ngày 30/11 đạt. Phép thử FFmpeg cô lập trên RAM xác nhận H.264 phần cứng không có thiết bị, MPEG-4/scale 1080p → 360p một luồng ưu tiên thấp khoảng 1,2 fps. Chưa có chuyển mã HLS thời gian thực trên router; cây thử đã dọn, không ghi ổ USB.

Kết quả đọc TXT/PDF/WAV trên Samsung 2.3.2 ngày 28/11 là lịch sử, xem [báo cáo xem trước](../reports/2026-11-28-file-preview/README.md).

**BitLocker ngày 30/11, sau lượt sửa bổ sung từ xa:** đã sửa mapper còn trỏ USB cũ khi tên đổi sda → sdb; kiểm tra UUID/dependency/diskseq ngăn giữ nhầm mapper. Sau khi người dùng xác nhận có bản sao dữ liệu độc lập, đã sửa lỗi MFT/MFTMirr bằng ntfsfix trên volume tháo mount. Hai lượt kiểm tra chỉ đọc và thử tạo/đọc/xóa tệp riêng đạt; flags MFT/mirror đều **0x0000**, mount **rw**, SMB đang chạy và share cho phép ghi. BitLocker vẫn mã hóa, UUID và khóa tự mở giữ nguyên; cron vẫn bật. Không cần chờ chuyển sang Windows để dùng ghi hiện tại; CHKDSK khi thuận tiện vẫn giúp kiểm tra sâu hơn vì ntfsfix có phạm vi giới hạn. [Báo cáo nguyên nhân, sửa từ xa và kiểm thử](../reports/2026-11-30-bitlocker-recovery/README.md).

## Lịch sử sự cố và trạng thái trước đó

Kiểm tra bổ sung **31/10/2026, khoảng 10:08 GMT+7**: TSMP và PeerAPI vẫn trả lời, nhưng SSH/HTTP qua IPv4 vẫn timeout. Đã thử cấp IP tạm qua trang quản trị và hoàn nguyên về **100.114.53.95**, chưa khôi phục dịch vụ. Xem [kết quả thử khôi phục](../reports/2026-10-31-router-recovery/README.md), [công cụ dành cho khi có LAN](RECOVER-TAILSCALE.md) và [bản sửa chờ kết nối Android](../reports/2026-10-31-android-connection/README.md).

**Trạng thái cuối phiên:** router trả lời ping Tailscale qua DERP Hong Kong nhưng SSH 22/HTTP 80 không truy cập được sau chạy thử installer. Chưa thể phục hồi vì router ở xa. Bảng bên dưới là quan sát trước sự cố, không phải xác nhận dịch vụ đang hoạt động. Xem [báo cáo bổ sung](../reports/2026-10-30-android-2.3/README.md).

| Thành phần | Trạng thái |
|---|---|
| Router | Xiaomi Mi Router 3G, MT7621, OpenWrt 25.12.6, kernel 6.12.112 |
| Địa chỉ | LAN 192.168.1.1; Tailscale 100.114.53.95, tên openwrt |
| Quản lý storage | Các dịch vụ → NAS → Ổ đĩa; mã generic theo UUID trong router/luci-disk-manager |
| Ổ USB | Khoảng 1 TB; bridge nhận dạng Generic External |
| Vùng 16 MiB | Chưa nhận dạng filesystem/UUID; không mount |
| DangKhoa 831.5 GiB | NTFS, UUID A8E46416E463E4D2, đã gắn đọc/ghi sau CHKDSK trên Windows |
| Data-DangKhoa 100 GiB | BitLocker UUID 1a518101-853b-45d0-ae99-beac1d47c63a, đã kiểm chứng tự mở sau reboot ngày 29/10; hiện NTFS3 đọc/ghi tại /mnt/bitlocker sau kiểm tra Windows ngày 30/10 |
| SMB | BITLOCKER và DANGKHOA đọc/ghi, user nas, không guest; thử tạo/đọc/xóa tệp từ Windows thành công trên cả hai share |
| Khóa tự mở | Root-only tại /etc/nas-disks/keys; không xuất khóa vào repo |
| Dịch vụ | nas-disks S96, hotplug, cron mỗi phút; KSMBD, Tailscale, RPC và uHTTPd hoạt động |
| Remote SMB | Windows TCP 445 qua interface Tailscale và Test-Path tới BITLOCKER=True |
| Firewall | Tailnet cho quản trị/SMB; WAN không mở 22/80/445; fw4 check đạt |
| Giao diện | Việt/Anh theo LuCI; Material sidebar không còn che nội dung |

Reboot tự mở đã kiểm chứng ngày 29/10. Ngày 30/10 đã tháo ổ an toàn sang Windows, CHKDSK /f E: và F: đều exit 0 và NOT Dirty, rồi cắm lại router. Cả hai mount RW và SMB ghi được; chưa reboot lại sau khi chuyển RW. Android 2.0 đã thử SMB nội bộ trên LDPlayer; các tính năng 2.3 có kiểm thử tự động nhưng chưa kiểm chứng trọn luồng với NAS thật. Chưa thử 4G/5G độc lập hoặc thay bằng ổ khác. Lỗi I/O từng xuất hiện trước lần tháo/cắm; giữ bản sao lưu và theo dõi nếu lỗi lặp lại.

Truy cập: [Windows/Android từ xa](REMOTE-ACCESS.md). Chi tiết: [báo cáo triển khai](../reports/2026-10-29-disk-manager/README.md).

Các báo cáo ngày 25–26/09 và 12/10, snapshot router/current hoặc UUID NAS1/NAS2/PRIVATE là lịch sử. Không restore trực tiếp chúng cho cấu hình hiện tại.
