# Khôi phục ghi NTFS từ xa và quyền thư mục Downloads — 07/12/2026

**Cập nhật sau đó:** router khởi động lại bất thường hai lần, hai volume trở về RO; [lượt AES phần mềm bổ sung](../2026-12-07-router-reboot/software-aes-verification.md) đã khôi phục RW và qua kiểm tra SMB/reboot sạch. Kết quả 06:36 bên dưới là lịch sử. Xem [diễn biến sự cố](../2026-12-07-router-reboot/README.md).

## Kết quả lượt sửa 06:36

Đến khoảng **06:36 GMT+7 ngày 07/12/2026**, cả DANGKHOA và BITLOCKER đang gắn **đọc/ghi**, KSMBD đang chạy, hai share có `read_only=no`. Đã kiểm tra qua SMB trên Windows bằng dữ liệu mẫu riêng, rồi xóa mẫu. Không cần chuyển ổ sang Windows trong lượt này; không reboot hoặc rút USB để thử.

Đây là hai lỗi khác nhau: BitLocker bị giữ chỉ đọc vì NTFS chưa sạch; `DANGKHOA/HDD/Downloads` thiếu quyền ghi ở riêng thư mục. Phân vùng vật lý 100 GiB vẫn có TYPE **BitLocker** và UUID cũ. Không format, không giải mã vĩnh viễn, không thay mật khẩu hoặc khóa tự mở.

## Khôi phục BitLocker từ xa

Trước sửa, mapper trỏ đúng `/dev/sdb3`, source signature `8:19:14`; NTFS3 gắn `/mnt/bitlocker` chỉ đọc. Bản ghi `$Volume` trong MFT và mirror giống nhau, flags đều `0x0001`. Kiểm tra `ntfsfix --no-action` khi filesystem chỉ đọc qua được MFT/MFTMirr và boot sector dự phòng; không phát sinh thêm lỗi I/O trong lượt kiểm tra. Đây là kiểm tra cơ bản, không phải kiểm tra toàn bộ NTFS hoặc bề mặt ổ.

Người dùng xác nhận bản sao độc lập của phân vùng 100 GB vẫn đầy đủ trước khi sửa metadata. Quy trình đã thực hiện:

1. Xác minh UUID BitLocker bên ngoài, UUID NTFS bên trong, dependency và diskseq; xác nhận đang gắn đúng volume và không có bảo trì khác.
2. Chuẩn bị `ntfs-3g-utils` **2022.10.3-r1** từ kho OpenWrt **25.12.6**, xác minh bằng khóa gói hệ thống, trong cây RAM riêng. Tắt scripts/commit hooks; không cài vào hệ thống đang chạy hoặc nạp module kernel. Cây thử được dọn sau tác vụ.
3. Chạy tác vụ bảo trì độc lập với phiên SSH, có log và cơ chế khôi phục chỉ đọc khi thất bại. Tạm dừng reconcile riêng volume bằng marker và khóa; dừng SMB ngắn để đóng các handle rồi tháo mount bình thường, không force/lazy unmount.
4. Lưu boot 4 KiB và bốn bản ghi đầu MFT/MFTMirr: tổng 12 KiB, directory root-only 0700, files 0600. Đây **không phải bản sao toàn volume hoặc journal**. Dữ liệu metadata không đưa vào Git. Bản sao này được giữ tại `/root/mynas-ntfs-repair-20261207.phAjIf/` trên router, kèm checksum và log bảo trì.
5. Kiểm tra không ghi lần nữa khi volume đã tháo gắn. Chạy `ntfsfix --clear-dirty` trên mapper chưa mount; kiểm tra không ghi sau sửa đạt exit 0. Không dùng mount `force` hoặc sửa byte dirty thủ công.
6. Gắn lại RW bằng manager hiện có; tạo/đọc/xóa tệp mẫu riêng thành công. Tháo mount sạch, chạy kiểm tra không ghi lần hai đạt exit 0, rồi gắn lại RW.
7. Khởi động lại SMB, bỏ marker và khóa bảo trì. Tác vụ kết thúc **exit 0**, `REPAIR_VERIFIED=1`, khoảng **06:31:54–06:32:12 GMT+7**. Chạy lại reconcile và kiểm tra tiếp sau đó vẫn RW, đúng source; tự xử lý mỗi phút vẫn bật, thiết lập yêu cầu ghi vẫn giữ nguyên.

### Kiểm thử BitLocker

| Kiểm tra | Kết quả |
|---|---|
| `ntfsfix --no-action` sau sửa | Exit 0 |
| Tạo/đọc/xóa tệp riêng trực tiếp trên mount | Đạt |
| Kiểm tra không ghi sau tháo mount sạch | Exit 0 |
| Windows SMB: tạo thư mục riêng, gửi/đọc lại 1 MiB | SHA-256 khớp |
| Windows SMB: xóa tệp và thư mục mẫu | Đạt |
| Reconcile sau bảo trì | Hai mount vẫn RW, source đúng |
| Lỗi storage mới trong bảo trì và lượt kiểm tra tiếp | Không ghi nhận theo bộ lọc I/O/USB disconnect/reset/NTFS error |
| BitLocker bên ngoài | TYPE/UUID giữ nguyên |

Không suy ra volume lỗi chỉ từ cờ dirty hoặc khác biệt MFT/mirror đọc thô **trong lúc đang gắn RW và có thao tác ghi**: đó không phải ảnh chụp filesystem đã tháo gắn sạch. Kết luận ở đây dựa trên kiểm tra sau clean unmount và phép thử SMB, không tuyên bố mọi cấu trúc NTFS đều sạch.

## Khắc phục tạo thư mục DANGKHOA/HDD/Downloads

Ảnh người dùng cung cấp chỉ tới share DANGKHOA, đường dẫn `HDD/Downloads`. Khi tái hiện, Windows không tạo được thư mục mẫu, kernel KSMBD báo `mkdir(HDD/Downloads/New folder): creation failed (err:-13)`.

Filesystem DANGKHOA đã RW và share cho phép ghi. Tuy nhiên, riêng `/mnt/dangkhoa/HDD/Downloads` có mode **0500**, owner/group **1000:1000 (nas)**; tài khoản sở hữu cũng thiếu quyền ghi. `/mnt/dangkhoa/HDD` có mode 0700. Chưa xác định nguồn gốc lịch sử của việc thư mục mất quyền ghi.

Đã xác minh đường dẫn thực, cấp thêm **quyền ghi cho owner riêng thư mục Downloads**, đổi từ 0500 thành **0700**. Không đổi owner, không cấp quyền rộng cho mọi tài khoản, không sửa đệ quy thư mục con. Sau đó dùng Windows SMB tạo thư mục mẫu ngay trong Downloads, ghi/đọc tệp rồi xóa cả tệp và thư mục mẫu: **đạt**. Không cần khởi động lại SMB cho thay đổi này.

## Giới hạn và xử lý về sau

Theo [tài liệu ntfsfix của dự án NTFS-3G](https://github.com/tuxera/ntfs-3g/blob/edge/ntfsprogs/ntfsfix.8.in), công cụ chỉ sửa một số bất nhất NTFS cơ bản, có thể đặt lại journal, và không thay thế CHKDSK đầy đủ. Lượt này khôi phục được ghi từ xa; không chứng minh lỗi sâu hoặc phần cứng sẽ không tái diễn. Không chạy sửa metadata tự động sau mỗi lần khởi động, và không thêm nút sửa filesystem vào LuCI trong lượt này.

Nếu lỗi lặp lại, kiểm tra log mới, source UUID/diskseq, nguồn/cáp USB và trạng thái mount trước khi sửa. Không ép ghi khi có lỗi đọc mới. Luôn tháo gắn an toàn trước khi rút USB hoặc tắt nguồn. Lỗi NTFS ngoài khả năng công cụ vẫn có thể cần CHKDSK trên Windows khi thuận tiện. [NTFS3 cũng không khuyến nghị mount force](https://docs.kernel.org/filesystems/ntfs3.html).

Không kiểm tra toàn bộ dữ liệu người dùng, không chạy SMART self-test dài, không thử mất điện thật, và chưa kiểm thử lại trên Samsung trong lượt này. Không sửa mã app/router hoặc đổi phiên bản phát hành; thay đổi hệ thống là bảo trì NTFS và quyền của đúng một thư mục.

[Trạng thái hiện hành](../../docs/CURRENT-STATE.md) · [Sự cố mapper và lượt sửa 30/11](../2026-11-30-bitlocker-recovery/README.md) · [Kết quả kiểm thử có cấu trúc](verification.json) · [Log bảo trì](maintenance.log).
