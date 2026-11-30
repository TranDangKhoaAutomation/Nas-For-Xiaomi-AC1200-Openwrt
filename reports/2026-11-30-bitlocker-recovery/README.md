# Khôi phục BitLocker sau khi USB đổi thiết bị — 30/11/2026

## Kết quả hiện tại

**Đã khôi phục đọc/ghi từ xa trong lượt bổ sung ngày 30/11.** Sau khi người dùng xác nhận có bản sao dữ liệu độc lập, đã sửa lỗi NTFS giới hạn bằng `ntfsfix`, kiểm tra hai lần và thử tạo/đọc/xóa tệp riêng thành công. Cả MFT chính và mirror hiện có VolumeInformation flags **0x0000**, không còn dirty hoặc khác biệt trong bản ghi 3. Mount NTFS3 đang **rw**, KSMBD hoạt động, share BITLOCKER có `read_only=no`, tự kiểm tra mỗi phút vẫn bật.

Giai đoạn đầu chỉ sửa mapper nên giữ chỉ đọc vì NTFS còn dirty và router ở xa. Kết quả mới không yêu cầu chuyển ổ sang Windows để tiếp tục dùng ghi; CHKDSK vẫn là bước kiểm tra sâu nên làm khi thuận tiện, do `ntfsfix` chỉ xử lý một số lỗi cơ bản và không thay thế CHKDSK đầy đủ.

Mã hóa BitLocker vẫn còn trên phân vùng vật lý. Việc mở mapper chỉ cung cấp thiết bị giải mã khi router đang mở khóa; không giải mã vĩnh viễn ổ, không format và không xóa bảo vệ BitLocker. Khóa tự mở vẫn ở router, không đưa vào Git hoặc báo cáo.

## Nguyên nhân đã xác nhận

| Quan sát | Kết quả |
|---|---|
| USB sau kết nối lại | Đổi từ `/dev/sda` sang `/dev/sdb` |
| Phân vùng hiện tại | `/dev/sdb3`, BitLocker UUID `1a518101-853b-45d0-ae99-beac1d47c63a`, 100 GiB |
| Mapper cũ | Dependency `(8,3)` của sda3 đã biến mất; mount vẫn còn nên phần mềm cũ bỏ qua |
| Thiết bị đúng | sdb3, dependency `(8,19)`, source signature `8:19:14` tại thời điểm kiểm tra |
| Sau khôi phục | Mapper trỏ `(8,19)`; liệt kê thư mục thành công; NTFS3 mount ro |
| NTFS trước sửa filesystem | Đọc metadata `$Volume` theo boot sector/MFT, flags `0x81`, bit dirty `0x0001` đang bật |
| SMART qua USB SAT | PASSED; reallocated/pending/offline-uncorrectable/CRC đều 0; 56.729 giờ hoạt động |

Lỗi phần mềm là bỏ qua mount đang tồn tại dù mapper còn giữ thiết bị cũ. Cờ dirty là tình trạng filesystem riêng, được xử lý trong lượt bổ sung bên dưới. Có lỗi I/O trong nhật ký; chưa xác định chắc nguyên nhân phần cứng ban đầu. SMART hiện tại không chứng minh ổ/cáp/nguồn luôn ổn định. Không chạy self-test dài trong lượt này.

Định nghĩa cờ dirty được đối chiếu [mã nguồn NTFS3 Linux 6.12](https://github.com/torvalds/linux/blob/v6.12/fs/ntfs3/ntfs.h), cấu trúc `VOLUME_INFO`, thuộc tính 0x70 và `VOLUME_FLAG_DIRTY`.

## Bản sửa ngăn tái diễn lỗi mapper

- Tìm phân vùng theo UUID và xác minh lại UUID trước thao tác.
- Kiểm tra dependency trong sysfs và diskseq, kể cả khi mount vẫn còn; phát hiện USB biến mất hoặc số thiết bị được dùng lại.
- Tìm dm-N bằng tên trong sysfs, hỗ trợ `/dev/mapper/name` là block node trực tiếp trên OpenWrt.
- Mapper khỏe được giữ nguyên. Mapper cũ chỉ đóng sau khi tháo mount thành công; nếu bận hoặc mount thuộc nguồn khác thì dừng, không dùng force/lazy unmount.
- Khi khôi phục mapper cũ, mở và gắn chỉ đọc. Lần gắn mới thông thường vẫn theo thiết lập người dùng; NTFS từ chối ghi thì thử chỉ đọc.
- Chỉ khởi động lại SMB khi cấu hình quyền đọc thực sự thay đổi, tránh ngắt phiên mỗi phút.

Bản vá thử đầu nhận diện nhầm block node trực tiếp và thử mở lại mapper khỏe. Đã phát hiện qua nhật ký, tạm dừng tự xử lý riêng phân vùng, sửa cách tìm sysfs và thêm bài hồi quy. Sau đó triển khai bản sửa cuối và bật lại tự xử lý. Hash bản cuối trên router và nguồn khớp:

`2d29c6c4f67c48f26ac7444ed0c8999a699f5f78bdb41198a6314f9063797896`

SMB đã được tạm dừng một lần để đóng phiên giữ mount cũ, rồi khởi động lại. Không reboot router hoặc Tailscale. Bản sửa cuối qua các lượt cron tiếp theo và một lượt reconcile trực tiếp: dependency đúng, thư mục đọc được, không tiếp tục mở lại mapper khỏe. Không thử rút USB thật hoặc reboot từ xa trong lượt này.

## Kiểm thử hồi quy

Các chương trình test trích hàm từ manager thật, thay mount/cryptsetup/service bằng fixture và chạy trong thư mục RAM riêng. Đã đạt trên OpenWrt ash:

| Nhóm | Tình huống |
|---|---|
| Luồng mount | Mapper khỏe, stale, chạy lại không đổi trạng thái, mount khác, mount bận, UUID mất, stale chưa mount, giữ chế độ RW yêu cầu cho mount mới |
| Dependency | Symlink thiết bị cũ bị đứt, thiết bị hiện tại, mapper block node trực tiếp, số thiết bị tái sử dụng với diskseq khác, dependency ngoài dự kiến |
| Reconcile | Volume đang mount vẫn được kiểm tra |
| Cú pháp | `sh -n` đạt |

Trên Windows đã chạy đủ **8 bài đạt** bằng Git POSIX shell; khi thiếu shell thì 4 bài POSIX được bỏ qua rõ ràng. Workflow phát hành Linux cũng chạy đủ 8 bài trước khi xuất bản. Fixture không gọi thao tác mount, khóa hoặc dịch vụ thật.

## Sửa NTFS từ xa và kết quả bổ sung

1. Kiểm tra gói công cụ chính thức OpenWrt 25.12.6, dùng `ntfs-3g-utils` 2022.10.3-r1 trong cây riêng dưới `/tmp`. Xác minh chữ ký gói bằng khóa gói hệ thống; tắt scripts/commit hooks, không sửa database gói đang chạy hoặc nạp module mới. Tổng phụ thuộc khoảng 3 MiB; đã dọn sau kiểm tra.
2. Chạy `ntfsfix --no-action` trên mapper có cờ read-only của kernel. Phát hiện MFTMirr record 3 không khớp MFT. Đọc và áp dụng USA fixup trong bộ nhớ: chỉ lệch byte 48 (USA) và byte 346 (cờ volume), main 0x81 so với mirror 0x80. Lượt này không ghi metadata.
3. Người dùng xác nhận đã có bản sao dữ liệu ở nơi khác. Tạm dừng SMB và auto xử lý riêng volume, tháo mount bình thường. Lưu boot 4 KiB và bốn bản ghi đầu MFT/mirror vào thư mục root-only `/root/nas-ntfs-metadata-20261130.*`; đây không phải ảnh toàn ổ hay bản sao journal.
4. Mở lại mapper cho phép ghi trên đúng UUID, trong khi filesystem chưa mount; chạy `ntfsfix --clear-dirty`. Công cụ sửa mirror và xử lý journal. Đây là sửa metadata bằng công cụ chuyên dụng sau chẩn đoán/sao lưu, không dùng `mount force` hoặc ghi byte cờ dirty thủ công.
5. Phiên SSH bị reset trước khi trả đủ đầu ra. Kiểm tra lại không còn tiến trình sửa chạy, SMB vẫn dừng và volume vẫn tạm pause. Dùng tác vụ xác minh tách khỏi kết nối SSH, lưu log root-only để việc kiểm tra không phụ thuộc phiên điều khiển.
6. `ntfsfix --no-action` sau tháo mount: mount kiểm tra OK, MFT/MFTMirr OK, alternate boot sector OK, NTFS 3.1, exit 0. Gắn rw, tạo/đọc/xóa tệp trong thư mục test riêng; tháo mount sạch rồi chạy kiểm tra chỉ đọc lần hai, exit 0. Gắn lại rw, mở SMB và bỏ marker pause; tác vụ kết thúc exit 0.

Kiểm tra cuối: record 3 chính và mirror không có byte khác nhau, flags đều **0x0000**; dependency `(8,19)`; BitLocker vật lý giữ UUID cũ và TYPE BitLocker; KSMBD running, cả hai share `read_only=no`. Không còn thư mục test. Không ghi nhận dòng lỗi I/O/NTFS mới trong dmesg ở lượt kiểm tra sau sửa. Không reboot hoặc rút USB thật để thử trong lượt này; chưa thử ghi từ app Samsung sau sửa.

Theo [tài liệu ntfsfix của Tuxera](https://github.com/tuxera/ntfs-3g/blob/edge/ntfsprogs/ntfsfix.8.in), công cụ sửa một số bất nhất cơ bản, đặt lại journal và có chế độ no-action; không phải bản CHKDSK đầy đủ trên Linux. Khôi phục ghi hiện đã đạt, nhưng không suy ra mọi cấu trúc NTFS hoặc phần cứng đã được kiểm tra toàn diện.

## Kiểm tra sâu trên Windows khi thuận tiện

1. Đóng file/ứng dụng đang dùng NAS. Trong trang Ổ đĩa, tháo gắn từng phân vùng và xác nhận BitLocker đã khóa, rồi mới rút USB.
2. Cắm vào Windows. Nếu Windows đề nghị format, hủy. Mở khóa BitLocker trực tiếp trên Windows bằng mật khẩu của bạn; không gửi mật khẩu vào chat.
3. Xác định đúng phân vùng 100 GiB trong Disk Management và chữ cái ổ hiện tại. Chữ cái có thể thay đổi; ví dụ `X:` dưới đây phải thay bằng ổ đã xác nhận.
4. Ưu tiên sao chép dữ liệu quan trọng còn đọc được sang nơi khác. Mở Terminal với quyền quản trị, chạy `chkdsk X: /f`. Đóng các ứng dụng dùng ổ; nếu công cụ yêu cầu tháo volume, chỉ đồng ý sau khi xác nhận đúng ổ và không còn tác vụ ghi.
5. Lưu kết quả kiểm tra, xác nhận không còn lỗi/dirty. Nếu phát hiện lỗi vật lý hoặc đọc lỗi tiếp, kiểm tra cáp USB/nguồn và cân nhắc thay ổ sau khi bảo toàn dữ liệu.
6. Dùng Tháo phần cứng an toàn trên Windows, cắm lại router. Kiểm tra lại UUID, mapper, mount và SMB; chỉ thử tạo/đọc/xóa một tệp riêng khi filesystem sạch và mount ghi được.

Không xóa cờ dirty thủ công hoặc ép NTFS ghi khi chưa sửa. Bản sửa xử lý lỗi mapper đã xác nhận; lượt ntfsfix bổ sung đã khôi phục ghi hiện tại. An toàn về sau còn phụ thuộc filesystem sạch, tháo ổ đúng cách, nguồn và cáp ổn định.

[Trạng thái hiện hành](../../docs/CURRENT-STATE.md) · [Hướng dẫn kết nối](../../docs/REMOTE-ACCESS.md) · [Nguồn manager](../../router/luci-disk-manager/nas-disks-manager) · [Test hồi quy](../../distribution/test_mapper_recovery.py).
