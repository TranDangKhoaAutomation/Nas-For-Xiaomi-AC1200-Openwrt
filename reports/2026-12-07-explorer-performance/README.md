# Tăng tốc Windows File Explorer / ổ mạng Z:

Kiểm tra ngày **07/12/2026, GMT+7**, trên Windows đang truy cập NAS qua Tailscale. Đã áp dụng cấu hình SMB client cho toàn Windows; File Explorer và ổ mạng dùng cấu hình này mà không cần mở ứng dụng My Nas.

**08/12/2026:** [đã thử chuyển Tailscale sang direct](../2026-12-08-tailscale-direct/README.md). Ánh xạ thử trên TP-Link vẫn chưa vượt lớp NAT phía trước; cần quyền quản trị modem để kiểm tra WAN. Hiện vẫn relay, chưa xác nhận tăng băng thông do đường trực tiếp.

**Cập nhật buổi tối:** [đã kiểm thử lại, phát hiện lỗi gửi SMB và thử giới hạn I/O 256 KiB](repeat-verification.md). Các lượt 4/16 MiB sau điều chỉnh khớp hash, 78 kiểm tra cổng đạt; router giữ cùng phiên khởi động. Nội dung bên dưới là phép đo trước điều chỉnh NAS.

## Duyệt thư mục

Đo liệt kê cùng thư mục `DANGKHOA/HDD/Downloads`, có **421 mục**, bằng API tệp Windows qua đường UNC. Không ghi lại tên các tệp cá nhân.

| Lượt đo | Trước tối ưu | Sau tối ưu |
|---|---:|---:|
| Lần liệt kê đầu của lượt | 3,8928 giây | 0,6631 giây |
| Lặp lại lần 2 | 2,5117 giây | 0,0008 giây |
| Lặp lại lần 3 | 2,4362 giây | 0,0006 giây |
| Lượt mới sau 412,4 giây | Không đo | 1,0722 giây; lặp lại 0,0008 giây |

Kết quả xác nhận liệt kê lại thư mục hưởng lợi từ cache. Lượt sau 412,4 giây vượt thời gian cache thư mục 10 giây, nhưng cache phía ổ đĩa/NAS và tình trạng mạng có thể khác ban đầu. Đây là thời gian liệt kê bằng API, chưa phải phép đo thời gian vẽ cửa sổ hoặc tải thumbnail của Explorer. Lượt kiểm tra giao diện Explorer chưa hoàn tất vì máy tính đang được người dùng sử dụng.

## Sao chép tệp

Một tệp mẫu ngẫu nhiên **4 MiB**, sao chép bằng Windows `CopyFileW` tới NAS rồi đọc về, so SHA-256 và xóa đúng dữ liệu mẫu.

| Hướng | Trước tối ưu | Sau tối ưu |
|---|---:|---:|
| Windows → NAS | 14,2529 giây; 0,281 MiB/s | 10,4199 giây; 0,384 MiB/s |
| NAS → Windows | 6,5937 giây; 0,607 MiB/s | 8,1023 giây; 0,494 MiB/s |
| SHA-256 | Khớp | Khớp |
| Dọn mẫu | Đạt | Đạt |

**Chưa chứng minh tăng tốc sao chép tệp lớn:** đây chỉ là một lượt trước/sau với tệp nhỏ; chiều tải về còn chậm hơn trong lượt sau. Không suy diễn kết quả cache thành tăng băng thông hoặc hết gián đoạn.

## Cấu hình Windows đã áp dụng

| Thuộc tính SMB client | Trước | Sau |
|---|---:|---:|
| EnableBandwidthThrottling | True | False |
| FileInfoCacheEntriesMax | 64 | 4096 |
| DirectoryCacheEntriesMax | 16 | 128 |
| DirectoryCacheEntrySizeMax | 65536 byte | 262144 byte |

Giữ nguyên thời gian cache file/thư mục/mục không tồn tại là **10/10/5 giây**, Large MTU và SMB multichannel đang bật. Không đổi yêu cầu/chế độ ký SMB, không đổi execution policy, không khởi động lại dịch vụ, Windows hoặc NAS. Thay đổi có phạm vi toàn bộ SMB client của máy Windows, không chỉ ổ Z:.

Microsoft giải thích tăng số mục cache có thể giảm lưu lượng truy vấn metadata; [hướng dẫn SMB client](https://learn.microsoft.com/en-us/windows-server/administration/performance-tuning/role/file-server/) và [xử lý sao chép SMB chậm](https://learn.microsoft.com/en-us/troubleshoot/windows-server/networking/slow-smb-file-transfer) là cơ sở cho các thay đổi này. Không tắt bảo vệ SMB để đổi lấy tốc độ.

### Dùng lại và hoàn tác

Tiện ích: [Optimize-NAS-Explorer.ps1](../../scripts/windows/Optimize-NAS-Explorer.ps1). Mở PowerShell 7 tại thư mục repo:

```powershell
# Chỉ xem, không cần quyền quản trị
.\scripts\windows\Optimize-NAS-Explorer.ps1 -Inspect

# Áp dụng trong PowerShell chạy bằng quyền quản trị
.\scripts\windows\Optimize-NAS-Explorer.ps1

# Trả lại bốn thuộc tính theo bản sao trước lần áp dụng đầu tiên
.\scripts\windows\Optimize-NAS-Explorer.ps1 -Restore
```

Mặc định lưu bản gốc tại `%LOCALAPPDATA%\MyNas\ExplorerSMB\before.json` và kết quả tại `result.json`. Nếu dùng `-StateDirectory`, phải dùng cùng thư mục khi hoàn tác. Script giữ bản sao đầu tiên, đối chiếu giá trị sau thay đổi và thử rollback nếu áp dụng lỗi. Không có bản sao thì lệnh Restore báo lỗi.

Trên máy đã thử, cấu hình được áp dụng bằng PowerShell 7 nâng quyền và bản gốc trước thay đổi được lưu lại. Kiểm tra `-Inspect` và chặn thay đổi khi thiếu quyền quản trị đạt; chưa thực thi Restore trên máy thật. Windows PowerShell 5 đã chặn lần chạy tệp đầu tiên theo execution policy hiện có, nên dùng PowerShell 7 đang có sẵn, không thay chính sách.

## Đường truyền từ xa còn hạn chế

- PC → NAS đang qua **DERP Hong Kong**, chưa có kết nối trực tiếp. Ba ping quan sát khoảng **94–153 ms**. Theo [Tailscale](https://tailscale.com/docs/reference/connection-types), kết nối trực tiếp thường cho độ trễ và băng thông tốt hơn relay.
- NAS có WAN 100 Mbps, nhưng tốc độ sao chép thực tế thấp hơn nhiều giới hạn đường nối này. Không thể quy toàn bộ chậm cho ổ cứng hoặc BitLocker.
- NAS nối qua **TP-Link TL-WR840N v6.0**; truy vấn UPnP chỉ đọc trả địa chỉ WAN riêng `192.168.1.3`, xác nhận còn một lớp NAT phía trước TP-Link. NAS netcheck báo UDP hoạt động nhưng mapping thay đổi theo đích. [NAT khó](https://tailscale.com/docs/reference/troubleshooting/network-configuration/hard-nat-issues) có thể ngăn đường trực tiếp.
- NAS đã có luật cho UDP 41641; thêm lại cùng luật trên NAS không xử lý lớp NAT phía trước. Chưa thay modem/router phía trước, port forwarding hoặc firewall trong lượt này. Không mở SMB 445 ra Internet.

Bước tiếp theo để tăng băng thông từ xa là xác định quyền quản trị và cấu hình lớp NAT phía trước. Người dùng đã được hỏi quyền quản trị modem/router đó; chưa có câu trả lời tại thời điểm lập báo cáo. Không phụ thuộc việc giữ máy Windows bật để NAS hoạt động.

## Trạng thái NAS khi kết thúc phép đo

Khoảng **08:31 GMT+7**, router vẫn cùng phiên khởi động sau phép thử AES phần mềm trước đó, uptime khoảng 43 phút; DANGKHOA và BITLOCKER đều `ntfs3 rw`. SMB/Tailscale đang chạy, RAM khả dụng khoảng 137 MiB; không thấy lỗi I/O/USB/NTFS mới trong phiên kiểm tra. EIP93 tiếp tục không autoload. Không đổi cấu hình NAS trong lượt tối ưu Explorer.

Phép thử này không thay thế theo dõi ổn định lâu dài. [Kết quả AES phần mềm và reboot sạch](../2026-12-07-router-reboot/software-aes-verification.md) được ghi riêng.

## Bằng chứng

- [Trước tối ưu](before.json)
- [Sau tối ưu](after.json)
- [Liệt kê lại sau khi hết thời gian cache](after-cache-expiry.json)
- [Cấu hình Windows trước/sau](client-profile.json)

Các tệp bằng chứng không chứa mật khẩu, khóa BitLocker, danh sách tệp cá nhân hoặc địa chỉ IP công cộng.
