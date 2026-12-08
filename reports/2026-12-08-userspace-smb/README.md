# Cô lập đường kernel SMB và kiểm tra hai phân vùng — 08/12/2026

**Reboot sạch và hai lượt thử 20 phút đã đạt; xác minh dài hạn còn chờ.** Hai phân vùng hiện đọc/ghi. Các kết quả dưới đây mô tả đúng phạm vi và những lỗi đã gặp; chưa chứng minh nguyên nhân gốc của RCU/reset hoặc ổn định vô hạn.

## Bằng chứng và lựa chọn

Phiên KSMBD trước ghi nhận lỗi buffer/ACL, RCU stall CPU 3, timer của RCU không được đánh thức rồi router khởi động lại ngoài dự kiến. Stack được đối chiếu với vmlinux đúng OpenWrt 25.12.6: các khung RCU/scheduler/idle, không có stack KSMBD trực tiếp. Không đủ bằng chứng kết luận duy nhất KSMBD, nguồn điện, USB hay EIP93 gây ra reset. [Nhật ký sự cố trước](../2026-12-08-stability/README.md).

Đã kiểm tra bản ổn định chính thức: vẫn OpenWrt 25.12.6, kernel 6.12.112. Không flash firmware, đổi bootloader/bootargs hoặc hạ bảo vệ SMB. Giữ AES phần mềm; loại KSMBD khỏi autoload và chuyển xử lý giao thức SMB sang Samba 4.22.7. Việc này là cô lập đường code nghi vấn, không phải bản vá mã nguồn kernel đã chứng minh nguyên nhân gốc. [Cách đọc cảnh báo RCU của Linux](https://docs.kernel.org/RCU/stallwarn.html).

```mermaid
flowchart LR
  W[Windows / My Nas] --> T[Tailscale]
  T --> S[Samba ngoài kernel]
  S --> N[NTFS3]
  N --> D[DANGKHOA]
  N --> A[AES phần mềm / mapper BitLocker]
  A --> B[Phân vùng BitLocker mã hóa]
```

Gói lấy từ kho APK chính thức có chữ ký, không dùng `--allow-untrusted` cho Samba hoặc công cụ NTFS. Dùng `--no-scripts` khi chuẩn bị để tránh dịch vụ mặc định tự chạy. Gói dm-zero riêng đã có từ trước không thay đổi. Tài khoản/khóa không được xuất vào báo cáo; backup rollback nằm root-only trên NAS.

## Khôi phục NTFS có giới hạn

Người dùng đã xác nhận bản sao đầy đủ độc lập của cả hai phân vùng. Mỗi lượt sửa giữ khóa/pause, dừng SMB, unmount bình thường, xác minh UUID/dependency/diskseq và boot ID, lưu metadata đầu volume riêng trên NAS. Không force unmount, không ép mount ghi.

BitLocker: sai khác record 3 chỉ ở USA và cờ dirty. Sau `ntfsfix --clear-dirty`, kiểm tra `--no-action`, tạo/đọc/xóa mẫu, clean unmount, kiểm tra `--no-action` lần hai đều đạt; gắn lại RW. Lớp mã hóa ngoài và khóa tự mở được giữ nguyên.

DANGKHOA: gate ban đầu dừng vì còn sai khác record 0. Bản sao MFT cũ hơn bảng chính 768 cluster = 3.145.728 byte = 3.072 record. Phân tích chỉ đọc xác nhận các run cũ không đổi, phần mở rộng liên tục đúng giới hạn, tất cả record mới qua USA, cờ dùng record khớp MFT bitmap và 768 cluster được đánh dấu đã cấp phát trong bitmap volume. Có 2.215 record đang dùng ở phần mở rộng. Chỉ các trường tăng kích thước/cập nhật bitmap và USA trong record 0 khác nhau; record 1/2 giống nhau; record 3 chỉ khác cờ dirty/USA.

Công cụ kiểm tra được sửa để phân biệt header NTFS cũ 0x2A và mới 0x30. Kernel NTFS3 đúng phiên bản mặc định dùng header 0x2A hợp lệ; offset 0x2C khi đó thuộc USA, không phải số record. Không bỏ qua lỗi metadata tùy tiện. [Định nghĩa và chú thích của NTFS3 6.12.112](https://github.com/gregkh/linux/blob/v6.12.112/fs/ntfs3/ntfs.h).

Hash metadata của bằng chứng chỉ đọc được kiểm lại sau unmount trước khi cho phép sửa. Mã ntfsfix 2022.10.3 xác nhận trường hợp primary hợp lệ sẽ đồng bộ primary sang mirror, không chép ngược bản cũ. Sau sửa, hai kiểm tra `--no-action` cách nhau một lần clean unmount và thử tạo/đọc/xóa mẫu đều đạt. Cả hai mount RW lúc 13:38 GMT+7. Đây không phải CHKDSK toàn bộ volume; bản metadata riêng chỉ là một phần nhỏ, không phải bản sao đầy đủ hoặc bản sao journal. [Mã ntfsfix đúng phiên bản](https://github.com/tuxera/ntfs-3g/blob/2022.10.3/ntfsprogs/ntfsfix.c).

## Tích hợp Samba

Giữ cơ sở dữ liệu share/account LuCI; mỗi danh tính SMB có UID riêng, dùng non-root force-user để giữ chủ dữ liệu hiện tại. Đã kiểm tra 7 trường hợp quyền, bao gồm tài khoản chỉ được phép DANGKHOA bị từ chối BITLOCKER và người dùng không tồn tại bị từ chối. Tạo tài khoản mẫu, đổi mật khẩu, thử quyền ghi/đọc/xóa và từ chối mật khẩu cũ đạt; cleanup khôi phục passwd/shadow/credential DB cũ byte-for-byte.

Lần cold boot triển khai thành công dùng địa chỉ Tailscale thật để Samba nhận TUN; KSMBD/EIP93 đều không được nạp. Hai lần thử trước đó không được tính thành công: một thiếu thư mục ncalrpc, một chỉ bind LAN/loopback; đã sửa và dùng cơ chế rollback trước khi chốt hồ sơ. Một lần thao tác KSMBD trực tiếp trước cold boot có reset không đủ trace xác nhận nguyên nhân; không lặp lại live unload.

Helper start và guard xử lý Tailscale xuất hiện muộn, không mở wildcard/WAN. Guard xác nhận cùng PID và địa chỉ để tránh restart chen vào cập nhật tài khoản. Native procd quản lý respawn của Samba. Đọc/ghi tối đa 256 KiB, transaction 1 MiB, không multichannel, AIO/sendfile tắt. [Hướng dẫn vận hành](../../docs/SMB-USERSPACE.md).

## Thử truyền tệp — chưa kết luận

13:41–13:44, bốn luồng Windows CopyFileW, ba vòng 8 MiB mỗi tệp: 10 cặp khớp hash; một tệp DANGKHOA sai hash nên worker đó dừng trước vòng cuối. 57 probe TCP 22/80/445 đạt; boot không đổi, không thấy RCU/storage error mới. Mẫu lỗi đã bị quy trình cũ dọn nên không đủ dữ liệu xác định sai ở ghi, đọc hay client cache.

Lượt chẩn đoán tiếp thêm hash tại NAS trước tải về: 11 cặp khớp cả ba vị trí, một worker BITLOCKER gặp WinError 59 ở thao tác SMB. 63 probe cổng đạt, kernel/boot vẫn không đổi. Không tính hai lượt này là ổn định hoặc quy lỗi cho DERP khi chưa có bằng chứng.

## Kiểm thử độ bền và cấu hình hiện tại

Ba lượt thử 20 phút dùng bốn luồng Windows `CopyFileW`, mỗi tệp 8 MiB, luân phiên hai share; mỗi lượt gồm upload, download, đối chiếu SHA-256 tệp gốc với tệp đọc lại, rename và delete. Boot ID giữ nguyên trong từng lượt; không thấy lỗi kernel mới trong các mẫu giám sát. Tailscale vẫn đi qua DERP Hong Kong; các phép đo này không chứng minh kết nối trực tiếp hay tăng tốc đường truyền.

| Cấu hình | Tệp | TCP probe | Kết quả | Diễn giải |
|---|---:|---:|---|---|
| `sync always` + `strict sync`, credits mặc định 8192 | 32/32 hash khớp | 336, có 2 timeout 8 giây | **Không đạt hoàn toàn** | Ghi/đọc mẫu đúng nhưng một số probe cổng quản trị bị timeout; không gán nguyên nhân khi chưa có bằng chứng. |
| Cùng chế độ đồng bộ, giới hạn credits 32 | 32/32 hash khớp | 342/342 đạt | **Đạt lượt tiền reboot** | 20 phút, mục tiêu đủ; không có reboot trong lượt. Có thao tác cập nhật bộ cài và thử SMB local xen giữa, nên không gọi đây là soak nhàn rỗi. |
| Cùng hồ sơ credits 32 sau reboot sạch | 32/32 hash khớp | 342/342 đạt | **Đạt lượt sau reboot** | 1.201,20 giây, truyền kết thúc ở giây 593,47 rồi tiếp tục quan sát; cùng boot trong cả lượt, không ghi nhận lỗi kernel/storage mới. |

Lượt credits 32 kết thúc sau 1.201 giây. Cả 32 lượt đều ghi/đọc đủ 8 MiB, hash khớp, rename và delete thành công. Tải truyền kết thúc sau khoảng 593 giây; quan sát cổng tiếp tục đến hết khoảng thời gian mục tiêu. Bộ đếm chỉ đọc trong chính lượt này ghi nhận 654 mẫu/1.354 giây, khoảng cách lớn nhất 2,18 giây, RAM khả dụng thấp nhất 104.096 KiB và timer/RCU softirq tăng trên cả bốn CPU. Đây chỉ là bằng chứng tiến triển trong lần thử đó, không chứng minh rằng thử tải gây ra hoặc ngăn được reset ở lượt khác.

Sau đó, kiểm thử phục hồi đã tái hiện native procd respawn trong 8 giây và tình huống Tailscale bind đến muộn; guard phục hồi binding trong 10 giây. Mười bốn assertion quyền qua hai pha đạt, gồm hai tài khoản share riêng, từ chối share không được cấp và từ chối tài khoản lạ. Thử dùng init/helper fixture trong thư mục tạm riêng; không sửa init/helper sản xuất, cấu hình, tài khoản, khóa hay mount RW. Helper tạm đã được dọn.

Các kiểm tra thành phần bổ sung: 24 kiểm tra bảo vệ credentials/cấu hình SMB; 15 fixture hành vi shell và kiểm tra cú pháp; kiểm thử tích hợp account tạo/đọc/ghi/xóa, đổi mật khẩu mẫu và khôi phục database danh tính cũ byte-for-byte. Kiểm tra range song song bằng fork Go mà app sử dụng đã ghi/sync/đọc lại bốn range 1 MiB trên mỗi share; đây là kết nối loopback NAS, không phải xác minh UI Samsung hoặc đường truyền từ xa. Bộ cài public đầy đủ cũng chạy trên router đang dùng Samba, không thiếu gói, giữ nguyên PID SMB/Tailscale và cài đặt/tài khoản/khóa; điều này không xác minh migration tự động trên router mới hoặc router còn KSMBD.

## Reboot sạch và xác minh sau khởi động

Reboot có kiểm soát hoàn tất từ boot `af5fcc51…` sang boot `19890a3c…`. Trước reboot, cả hai phân vùng được clean-unmount bình thường; `ntfsfix --no-action` chạy đạt trên cả hai volume đã tháo gắn; mapper BitLocker được đóng và không còn mount dữ liệu. Không dùng force unmount. Router khôi phục các cổng quản trị và SMB sau **103,95 giây**.

Sau reboot, tự mở khóa BitLocker, cả hai mount RW, AES phần mềm, KSMBD/EIP93 vắng, Samba giới hạn 32 credits và Tailscale binding đúng. Hash cấu hình/danh tính/khóa được giữ nguyên. Hai tệp kiểm chứng riêng 1 MiB (một trên mỗi share) được ghi trước reboot, đọc lại sau reboot và hash khớp; fixture đã xóa. Kiểm tra không ghi nhận lỗi kernel/storage mới. Harness có hai lỗi tương thích môi trường (đọc tệp hỗ trợ UTF-8 bằng encoding mặc định Windows; sau đó dùng lệnh `stat` không có trên OpenWrt); cả hai được sửa trong harness và việc xác minh tiếp tục trên cùng boot, không phải lỗi NAS và không phát sinh reboot bổ sung.

### Bằng chứng QA đã lọc

Các tệp trong [`evidence/`](evidence/) chỉ chứa dữ liệu kiểm thử đã lọc, không chứa thông tin đăng nhập, khóa riêng, đường dẫn công việc riêng trên router hoặc metadata riêng thô. Bảng tổng hợp có [JSON bằng chứng](evidence/qa-evidence-sanitized.json); log thành phần gốc đã lọc gồm [24 kiểm tra cấu hình SMB](evidence/logs/userspace-smb-credits-tests.log), [15 fixture shell](evidence/logs/userspace-ash-regressions.log), [tích hợp tài khoản](evidence/logs/userspace-smb-account-integration.log), [đọc/ghi range song song](evidence/logs/userspace-smb-native-range-integration.log), [procd respawn và phục hồi bind](evidence/logs/userspace-smb-real-recovery-tests.log), và [cài đặt đầy đủ giữ trạng thái](evidence/logs/userspace-installer-full.log). JSON giữ hash của fixture QA để đối chiếu, nhưng không kèm dữ liệu fixture.

## Còn chờ

Lượt sau reboot kết thúc lúc 15:06:46 GMT+7, đạt 32/32 cặp tệp 8 MiB và 342/342 probe TCP. Tổng hai lượt với hồ sơ cuối là **64/64 cặp tệp, 684/684 probe**, cùng hai phép kiểm chứng dữ liệu qua reboot. Các mẫu đều được dọn sau kiểm tra.

Lỗi RCU cũ từng tái xuất hiện sau khoảng 27,6 giờ. Hai cửa sổ 20 phút không đủ chứng minh đã khắc phục ổn định dài hạn. Việc xác minh chưa hoàn tất; gate tiếp theo là tối thiểu **30 giờ cùng phiên khởi động**, không RCU/Oops/lockup/OOM/I/O/USB reset, hai phân vùng giữ RW, SMB và binding Tailscale được kiểm tra định kỳ. Cần đối chiếu thêm lượt mở lại và đọc/ghi dữ liệu sau quãng nghỉ dài trước khi phát hành nhãn ổn định. Chưa đạt gate này tại thời điểm ghi báo cáo. Tiến trình độc lập trên NAS đã bắt đầu lúc **15:40 ngày 08/12 GMT+7**, kiểm tra mỗi 300 giây, cửa sổ yêu cầu 108.000 giây. Mẫu đầu đã đạt và PID được xác nhận đang chạy; thời điểm kết thúc dự kiến khoảng **21:45 ngày 09/12 GMT+7**. Đây là kiểm tra trạng thái cục bộ định kỳ, không phải đo kết nối Internet liên tục. Sau quãng nghỉ dài còn phải mở lại và thử đọc/ghi qua Windows trước khi chốt.

Bộ giám sát chỉ đọc có [mã nguồn tái sử dụng](../../router/luci-disk-manager/tests/stability-monitor.sh) và [12 fixture kiểm tra](../../distribution/test_stability_monitor.py), bao gồm boot thay đổi, RO, RCU/USB/NTFS errors, khoảng cách mẫu quá lớn, thời gian đảo và lỗi ghi trạng thái. [Smoke 5 giây trên NAS thật](evidence/logs/stability-monitor-smoke.log) đạt; đây không phải kết quả 30 giờ.

Giải pháp hiện tại vẫn là cô lập KSMBD khỏi đường xử lý SMB, giữ kernel chính thức 6.12.112 và AES phần mềm. Không có bản vá kernel hay chứng cứ root cause; kết quả tiền reboot không loại trừ lỗi phần cứng, nguồn/USB, driver hoặc scheduler khác. Strict sync và credits 32 là lựa chọn ưu tiên độ đúng và giới hạn tải, có thể chậm hơn. Tailscale hiện còn relay DERP, nên độ trễ/throughput từ xa vẫn chịu ảnh hưởng của tuyến đó.
