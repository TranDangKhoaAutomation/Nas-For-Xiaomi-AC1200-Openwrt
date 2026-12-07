# Mất kết nối NAS kèm khởi động lại bất thường — 07/12/2026

**Cập nhật 07:52 GMT+7:** [phép thử AES phần mềm đã hoàn tất](software-aes-verification.md). Đã khôi phục RW cả hai phân vùng, kiểm tra SMB khớp hash và reboot sạch sau ghi; hai volume tự gắn lại RW. Phần RO và kế hoạch chưa áp dụng bên dưới mô tả giai đoạn trước phép thử.

## Trạng thái trước phép thử AES

**Khoảng 07:24 GMT+7:** SSH và dịch vụ Tailscale/SMB đã hoạt động trở lại, nhưng **DANGKHOA và BitLocker đều chỉ đọc** sau các lần khởi động lại. Chưa khôi phục ghi thành công trong lượt tiếp theo này. Kết quả RW lúc 06:36 trong [báo cáo bảo trì trước](../2026-12-07-remote-ntfs-repair/README.md) là lịch sử, không phải trạng thái sau reboot.

Người dùng xác nhận không có ai chủ động thao tác router trong khoảng sự cố; đồng thời xác nhận dữ liệu của cả hai phân vùng có bản gốc/bản sao độc lập đầy đủ. Điều đó cho phép cân nhắc sửa metadata có kiểm soát, nhưng không xác định được nguyên nhân reset.

## Kiểm tra đường kết nối

- Khi mất kết nối, SSH 22, HTTP 80, SMB 445 và PeerAPI đều timeout; ping Tailscale cũng không trả lời. NAS vẫn được control plane báo online. Không dùng nhãn online để kết luận NAS đang phục vụ được.
- Internet phía Windows hoạt động; `netcheck` nhận UDP, không phát hiện captive portal. Đã kết nối thành công qua IPv4 tới ba node relay Hong Kong. Lỗi IPv6 của phép thử relay phù hợp với việc mạng PC không có IPv6 hoạt động, không chứng minh nguyên nhân NAS mất kết nối.
- Đã thử rebind/restun và làm mới kết nối relay trên PC. Thử ưu tiên Hong Kong tạm thời không khôi phục truy cập; đã trả lựa chọn relay về tự động. Không đổi đăng nhập, ACL, firewall hoặc IP NAS.
- Lần kiểm tra lại lúc **07:02:55** nhận TSMP pong và TCP 22/80/445 thành công, cho phép đọc nhật ký router.

## Hai lần khởi động lại được xác nhận

| Lần | Quan sát | Kết luận có giới hạn |
|---|---|---|
| Khoảng 06:58:42 | Trước sự cố uptime hơn 2 ngày; lúc 07:04:25 uptime 343 giây, boot ID `45b446eb-8d37-4cff-a216-0b1cbe4870d6` | Router đã khởi động lại trong khoảng mất kết nối |
| Khoảng 07:14:37 | Lúc 07:17:23 uptime 166 giây; boot ID đổi thành `b6c02d1d-4ef7-453f-b112-22b9a9449bd6` | Có thêm một lần khởi động lại, không chỉ lỗi ánh xạ ổ Z |

Thời gian boot xấp xỉ được tính từ đồng hồ đã đồng bộ trừ uptime. Các dòng đầu boot mang thời gian cũ 06:32 hoặc 07:07; sau đó đồng hồ được chỉnh lại. Dòng Tailscale `time jump detected` trong bối cảnh này không chứng minh thiết bị đã ngủ 27 phút.

Sau reboot, kernel từ chối gắn ghi cả NTFS thường và NTFS trong BitLocker vì dirty, rồi manager gắn chỉ đọc. RAM trong các ảnh chụp sau boot vẫn còn trống; không suy ra phiên trước không từng thiếu RAM. Watchdog đang chạy với timeout 30 giây; `panic=3`, `panic_on_oops=1`. Các thiết lập này **không chứng minh watchdog hoặc panic đã gây reset**. Không thu được crash dump/panic/OOM đủ để xác định nguyên nhân; pstore và bootstatus qua sysfs không sẵn có trong lượt kiểm tra.

## Lượt khôi phục sau reboot bị gián đoạn

Đọc metadata khi RO cho thấy MFT/mirror record 3 chỉ khác update-sequence counter và bit dirty: BitLocker `0x0001/0x0000`, DANGKHOA `0x0081/0x0080`. Boot/record đọc được. Chưa kiểm tra toàn bộ filesystem.

Lần thử đầu chỉ chạy `ntfsfix --no-action`. Công cụ mô phỏng sửa mirror record 3 nhưng kiểm tra remount vẫn thấy dữ liệu cũ nên exit 1. Tác vụ đã giữ chỉ đọc và khởi động lại SMB; không coi đây là một phép kiểm tra đạt.

Sau khi đối chiếu sai khác đúng cờ trạng thái và xác nhận bản sao dữ liệu, đã thử sửa giới hạn BitLocker trên volume tháo gắn bình thường. Log đi tới bước `Going to empty the journal ($LogFile)... OK`, nhưng **không có kết quả kiểm tra sau sửa hoặc exit thành công**. Mất kết nối và boot ID thay đổi ngay trong lượt này. Vì vậy, không tuyên bố sửa thành công. Chưa chạy sửa DANGKHOA; sau khi router trở lại, hai volume vẫn RO. Không tiếp tục lặp thao tác ghi trên cấu hình hiện tại.

## Nhật ký được giữ qua reboot

Đã bật chức năng log file có sẵn của OpenWrt, không khởi động lại mạng, Tailscale hoặc router ở bước cấu hình log:

- `system.@system[0].log_file=/root/nas-diagnostics/system.log`
- `log_buffer_size=128`: giữ buffer RAM 128 KiB.
- `log_size=256`: file 256 KiB và một bản `.old`, khoảng 512 KiB cộng phần vượt của một dòng; ghi lên bộ nhớ trong router, không phụ thuộc HDD hoặc PC.
- Thư mục 0700 và log 0600. Đã thấy marker xác minh trong file; marker/log của boot trước còn sau lần reset thứ hai. Bản cấu hình cũ lưu root-only tại `/root/nas-diagnostics/system-before-20261207.uci`.

Cơ chế lấy từ [init script OpenWrt](https://raw.githubusercontent.com/openwrt/openwrt/openwrt-25.12/package/system/ubox/files/log.init) và [logread](https://raw.githubusercontent.com/openwrt/ubox/master/log/logread.c). File có xoay vòng, không phải nơi lưu lịch sử vô hạn. Mất nguồn hoặc treo bus vẫn có thể khiến thông báo cuối không được ghi. Log đầy đủ chứa thông tin mạng nên được giữ riêng, không đưa vào Git.

## Chuẩn bị trước khi thử AES phần mềm

Router có AES-CBC EIP93 ưu tiên 1500 và AES-CBC phần mềm ưu tiên 100; BitLocker dùng `aes-cbc-eboiv`, khóa 128 bit. Reset thứ hai xảy ra trong lúc ghi journal qua mapper BitLocker. Đây là lý do kiểm tra đường tăng tốc mã hóa, **chưa xác nhận EIP93 là nguyên nhân**; lỗi nguồn/USB/phần cứng hoặc lỗi kernel khác chưa được loại trừ.

Đã chuẩn bị bản thử có hoàn tác: sao lưu autoload EIP93 và checksum, xác minh AES phần mềm sẵn có, giữ hash boot sector giải mã để so sánh, kiểm tra cú pháp script. Bước áp dụng sẽ dừng SMB, tháo gắn/khóa ổ bình thường, tạm vô hiệu hóa autoload EIP93 rồi reboot có kiểm soát. Không thay key, thuật toán BitLocker, đăng nhập hoặc firewall. Nếu thao tác trước reboot thất bại, khôi phục autoload và chỉ mở SMB khi các mount đã trở lại.

**Sau đó người dùng đã phê duyệt và phép thử được thực hiện.** Đã giữ AES phần mềm trên router và xác minh hai volume RW, gồm lượt reboot sạch sau ghi. [Kết quả, số liệu và giới hạn](software-aes-verification.md).

[Trạng thái hệ thống](../../docs/CURRENT-STATE.md) · [Hướng dẫn khôi phục Tailscale qua LAN](../../docs/RECOVER-TAILSCALE.md).
