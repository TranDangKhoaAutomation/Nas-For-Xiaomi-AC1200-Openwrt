# Thử AES phần mềm, reboot an toàn và kiểm tra hai phân vùng

**Kết quả xác minh lúc 07:52 GMT+7 ngày 07/12/2026:** DANGKHOA và BITLOCKER đang đọc/ghi, tự gắn lại RW sau reboot sạch. SSH, SMB và trang đăng nhập LuCI trả lời. Giữ AES phần mềm trên router hiện tại; EIP93 không được nạp. BitLocker vẫn mã hóa, không đổi key hoặc thuật toán của volume.

## Thay đổi đã áp dụng

Người dùng phê duyệt thử AES phần mềm và reboot an toàn. Trên Xiaomi Mi Router 3G/MT7621, đã sao lưu autoload EIP93 và checksum, xác minh AES phần mềm sẵn có, rồi đổi `/etc/modules.d/09-crypto-hw-eip93` thành dòng chú thích. Bản gốc root-only ở `/root/nas-software-aes-trial-20261207.cgOjgC/autoload.original`; [nội dung cấu hình đang dùng](09-crypto-hw-eip93.software-aes).

Đã dừng SMB, tháo gắn hai volume và khóa mapper bình thường bằng manager, xác nhận không còn mount rồi mới reboot. Không force unmount, không đổi firewall, IP, đăng nhập hoặc mật khẩu. Sau boot, không có module `crypto_hw_eip93`; `cbc(aes)` dùng **`cbc(ecb(aes-generic))`**, priority 100.

BitLocker vẫn là `aes-cbc-eboiv`, khóa 128 bit. Boot NTFS giải mã 4 KiB có SHA-256 giống nhau trước và sau đổi backend:

`7032b52424bb358092923096ea3cc1de68f9ac3fb7ef03c3688477f409ec3824`

Đây là hash metadata kiểm chứng giải mã, không phải key hoặc mật khẩu. Không đưa key, dữ liệu người dùng hay log mạng đầy đủ vào Git.

## Khôi phục ghi và kiểm tra NTFS

Sau reboot đầu, hai filesystem còn dirty từ sự cố trước nên vẫn RO. Sau xác nhận bản sao độc lập của cả hai phân vùng, đã sửa lần lượt bằng `ntfsfix` trên volume tháo gắn bình thường. Lưu bản sao metadata giới hạn root-only trước thao tác; đây không phải bản sao toàn filesystem/journal. Công cụ chạy trong cây RAM riêng, có chữ ký gói, không cài gói hoặc nạp module lên hệ thống đang chạy. Tác vụ độc lập với SSH, có log và phương án giữ RO khi lỗi.

MFT/mirror record 3 trước sửa chỉ khác update-sequence counter và/hoặc cờ trạng thái đã đối chiếu. `--no-action` mô phỏng sửa nhưng không thể làm bản sửa tồn tại qua remount, nên có thể báo mismatch/I/O error trong phần mô phỏng; **không ghi nhận đó là kiểm tra đạt hoặc lỗi I/O phần cứng mới**. Chỉ các kiểm tra sau khi sửa thật và tháo gắn sạch mới được tính đạt.

| Kiểm tra | BITLOCKER | DANGKHOA |
|---|---|---|
| Tác vụ sửa giới hạn | Exit 0 | Exit 0 |
| Kiểm tra không ghi sau sửa | Exit 0 | Exit 0 |
| Tạo/đọc/xóa tệp riêng trên mount | Đạt | Đạt |
| Kiểm tra không ghi sau clean unmount | Exit 0 | Exit 0 |
| Gắn lại RW | Đạt | Đạt |

[Log BitLocker](software-aes-bitlocker-maintenance.log) · [Log DANGKHOA](software-aes-dangkhoa-maintenance.log).

## Kiểm tra SMB và kết nối

Từ Windows, truyền đồng thời **4 tệp × 8 MiB**, hai tệp trên mỗi share. Tổng ghi 32 MiB, đọc lại đủ 32 MiB và so SHA-256: **4/4 khớp**. Mỗi tệp hoàn tất ghi khoảng 57 giây; cả ghi và đọc lại khoảng 102–105 giây trong cùng lượt song song. Đây không phải phép so sánh tốc độ tương đương trước/sau đổi driver.

Trong lượt truyền, 49 mẫu kiểm tra TCP tới SSH 22, HTTP 80 và SMB 445: **147/147 kết nối được**, không có timeout; boot ID giữ nguyên. Đã xóa toàn bộ tệp và thư mục mẫu. Khi sửa journal trước lượt truyền, có **một lần SSH timeout ngắn**; tác vụ vẫn hoàn tất và router không reboot. Vì vậy, không khẳng định mọi tác vụ nặng đều phản hồi tức thì.

## Reboot sạch sau khi ghi dữ liệu

Sau phép thử ghi, đã kiểm tra thêm một lượt reboot có chủ đích: dừng SMB, tháo gắn và khóa hai volume bình thường, rồi reboot. [Log xác nhận tháo gắn](software-aes-postwrite-reboot.log).

- Boot AES phần mềm đầu: `67664f6b-d8fb-448f-b60d-d4249ceb3d50`.
- Boot sau thử ghi: `612162d3-db23-4eec-ad07-fc5ef0df728e`.
- Cả hai volume **tự gắn RW**, không cần chạy lại ntfsfix; share có `read_only=no`.
- EIP93 vẫn không được nạp; hash boot giải mã giữ nguyên; UUID/TYPE BitLocker bên ngoài giữ nguyên.
- Windows tiếp tục gửi/đọc lại **1 MiB trên mỗi share**, hash đều khớp; mẫu được xóa.
- `DANGKHOA/HDD/Downloads` tạo thư mục, ghi/đọc/xóa tệp mẫu qua Windows thành công.
- SSH xác thực bằng key thành công; SMB chạy; LuCI trả HTTP 403 kèm đủ form đăng nhập khi chưa có phiên đăng nhập. Đây là phản hồi xác thực, không phải timeout mạng.
- Không ghi nhận lỗi I/O, USB disconnect/reset hoặc NTFS dirty/error trong kernel của boot xác minh cuối. Không còn marker pause/lock/stopping của bảo trì.

Tổng cộng **2 reboot có chủ đích** trong phép thử AES phần mềm, **không quan sát reboot bất thường** trong các bước kiểm tra trên. Các lần mất kết nối do reboot được tách khỏi kiểm tra kết nối khi truyền tệp.

## Mức độ kết luận và cấu hình giữ lại

Với workload đã thử, AES phần mềm hoàn tất thao tác journal từng bị gián đoạn khi EIP93 còn được nạp, và tiếp tục qua kiểm tra SMB/khởi động lại. Đây là **cấu hình thử đã xác minh hoạt động trên router này**, chưa chứng minh EIP93 là nguyên nhân duy nhất của mọi lần reset. Nguồn điện, USB/HDD, các lỗi kernel khác hoặc ổn định nhiều ngày chưa được loại trừ/kiểm chứng toàn diện.

Không cắt điện thật, không chạy CHKDSK đầy đủ, không kiểm tra mọi tệp người dùng hoặc thử lại Samsung trong lượt này. `ntfsfix` có phạm vi sửa giới hạn. Không bảo đảm NTFS sẽ không dirty khi mất nguồn đột ngột.

Giữ autoload EIP93 đã vô hiệu hóa và log xoay vòng root-only trên router; chưa bật tự chạy ntfsfix hoặc tự reboot theo lịch. Cài lại/nâng cấp gói crypto có thể tạo lại autoload, nên cần đối chiếu cấu hình sau thay đổi đó. Lượt này không đổi mặc định firmware cho mọi thiết bị và không phát hành APK/EXE mới.

[Dữ liệu kiểm thử](software-aes-verification.json) · [Diễn biến trước phép thử](README.md) · [Trạng thái hệ thống](../../docs/CURRENT-STATE.md).
