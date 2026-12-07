# Kiểm tra lại Explorer và điều chỉnh SMB trên NAS

Kiểm thử tối **07/12/2026, GMT+7**, trên Windows và NAS thật qua Tailscale. Kết quả dưới đây là API tệp Windows dùng cùng đường SMB với File Explorer; không đo thời gian vẽ giao diện hoặc thumbnail.

## Đăng nhập và kết nối lại

Windows đã đăng nhập qua tên **`openwrt`**, trong khi truy cập bằng IP vẫn báo lỗi 1326. DNS của `openwrt` được kiểm tra và trỏ đúng `100.114.53.95`; không thử trên máy khác hoặc thay mật khẩu NAS. Tên máy và địa chỉ IP có kết quả xác thực khác nhau trong phiên Windows hiện tại.

Đường dùng để kiểm thử là `\\openwrt\DANGKHOA` và `\\openwrt\BITLOCKER`. Sau khi khởi động lại riêng dịch vụ KSMBD, Windows kết nối lại qua tên này và truyền tệp được mà không nhập lại mật khẩu. Chưa kiểm thử đăng xuất/khởi động lại Windows hoặc xác nhận lưu mật khẩu qua lần đăng nhập Windows mới. Khi mở NAS, dùng nhất quán tên đã đăng nhập.

## Lỗi phát hiện trước điều chỉnh

Lượt đầu với giới hạn đọc/ghi 1 MiB tải lên tệp 4 MiB mất **41,1109 giây**, sau đó tải về lỗi **WinError 59**. Kiểm tra TCP 445 có **3/24 lần timeout**. Router vẫn cùng boot ID, hai phân vùng vẫn RW và không có lỗi storage mới trong log đã kiểm tra.

KSMBD ghi lỗi gửi `-11` và `-131`. Trong [mã Linux đúng phiên bản](https://github.com/gregkh/linux/blob/v6.12.112/fs/smb/server/connection.c), thông báo này xuất phát từ thao tác gửi socket; [mã errno MIPS](https://github.com/gregkh/linux/blob/v6.12.112/arch/mips/include/uapi/asm/errno.h) xác định 131 là connection reset by peer. Không diễn giải mã này bằng bảng errno của x86.

Thông báo `Invalid Buffer Size Requested` cũng xuất hiện, nhưng [mã KSMBD](https://github.com/gregkh/linux/blob/v6.12.112/fs/smb/server/smb2pdu.c) cho thấy đó là kiểm tra kích thước bộ đệm của truy vấn metadata, không phải bằng chứng lỗi I/O ổ đĩa.

## Điều chỉnh trên NAS

- Giảm `smb2 max read` và `smb2 max write` từ **1M → 256K** trong nhánh RAM tương ứng của `/etc/init.d/ksmbd`.
- Giữ `smb2 max trans = 1M`, chế độ ký SMB và các cấu hình chia sẻ hiện có.
- Khởi động lại riêng KSMBD để thương lượng giới hạn mới; không reboot router hoặc tháo mount ổ đĩa.
- Lưu bản gốc root-only tại `/root/nas-diagnostics/ksmbd-init-explorer-20261207-before`.

[Giới hạn chờ gửi của KSMBD](https://github.com/gregkh/linux/blob/v6.12.112/fs/smb/server/connection.h) là 5 giây. Giảm kích thước mỗi phản hồi là phép thử để giảm áp lực gửi qua đường relay chậm. Kết quả sau thay đổi tốt hơn trong các lượt dưới đây, nhưng chưa tách riêng tác động của kích thước I/O, việc restart SMB và biến động mạng; chưa chứng minh đây là nguyên nhân duy nhất.

Đã sửa tệp init trên router để mỗi lần dịch vụ sinh cấu hình vẫn dùng giới hạn mới; không chỉ sửa tệp cấu hình tạm trong RAM. Chưa reboot router thêm lần nữa riêng cho cấu hình 256 KiB.

## Duyệt thư mục sau thời gian chờ

Cùng thư mục Downloads, **421 mục**, ba vòng; chờ thêm 12 giây giữa các vòng để vượt thời gian cache thư mục 10 giây.

| Vòng | Lần liệt kê đầu | Lặp lại lần 2 | Lặp lại lần 3 |
|---|---:|---:|---:|
| 1 | 0,5398 giây | 0,0007 giây | 0,0006 giây |
| 2 | 0,6748 giây | 0,0013 giây | 0,0119 giây |
| 3 | 0,5087 giây | 0,0017 giây | 0,0016 giây |

Các giá trị cache Windows đã áp dụng buổi sáng vẫn được giữ. Đây là kết quả quan sát sau thời gian chờ, không phải cam kết mọi thư mục hoặc mọi lần dùng đều có cùng tốc độ.

## Truyền tệp 4 MiB trên hai phân vùng

Mỗi ô là thời gian **gửi lên / đọc về**, bằng Windows `CopyFileW`. Mỗi cặp đối chiếu SHA-256, rồi xóa đúng tệp mẫu. Các thao tác đóng và mở lại handle tệp.

| Vòng | DANGKHOA | BITLOCKER |
|---|---:|---:|
| 1 | 4,7815 / 4,6623 giây | 5,7064 / 5,2706 giây |
| 2 | 11,6983 / 4,3445 giây | 5,3806 / 4,3256 giây |
| 3 | 5,4845 / 4,2201 giây | 4,8184 / 4,8128 giây |

**6/6 cặp truyền khớp hash**, dữ liệu mẫu đã dọn; **45/45 kiểm tra TCP 445 đạt** trong khoảng 21:40:39–21:42:13. Băng thông quan sát khoảng 0,34–0,95 MiB/s; vẫn có một lượt gửi chậm hơn rõ rệt.

## Truyền tệp 16 MiB

Lượt xác nhận bổ sung khoảng **21:50:06–21:51:16**, cùng API và cách kiểm tra hash:

| Phân vùng | Gửi lên | Đọc về | SHA-256 |
|---|---:|---:|---|
| DANGKHOA | 17,4938 giây | 16,0675 giây | Khớp |
| BITLOCKER | 17,4570 giây | 16,8897 giây | Khớp |

Cả hai cặp đạt, dữ liệu mẫu đã dọn; **33/33 kiểm tra TCP 445 đạt**, tốc độ khoảng **0,91–1,00 MiB/s**. Cộng với lượt 4 MiB: **8/8 cặp khớp hash, 78/78 kiểm tra cổng đạt** sau điều chỉnh. Đây vẫn là các lượt đo giới hạn, chưa thay thế thử tệp dung lượng rất lớn hoặc tải dài ngày.

## Trạng thái NAS sau kiểm thử

Router vẫn cùng phiên khởi động, uptime khoảng **14 giờ**; hai phân vùng RW. Kiểm tra cuối không thấy lỗi storage/OOM trong phần log đã lọc, và hai dòng lỗi gửi SMB cũ không tăng thêm sau các lượt điều chỉnh. Cấu hình runtime và init đều giữ giới hạn đọc/ghi 256 KiB. [Trạng thái được ghi lại](final-health.txt).

## Dùng lại cấu hình trong bộ cài

Mã nguồn [service-helper.sh](../../distribution/service-helper.sh) và [install.sh](../../distribution/install.sh) đã tích hợp giới hạn này cho mẫu init OpenWrt đã nhận diện. Bộ cài sao lưu init gốc, chỉ sửa hai giới hạn đọc/ghi, kiểm tra cú pháp trước khi thay tệp; nếu gặp mẫu tùy chỉnh thì giữ lại và báo bỏ qua. Chạy lại khi đã có giới hạn 256 KiB không sửa tiếp hoặc yêu cầu restart chỉ vì phép chỉnh này.

Sáu kiểm thử đóng gói/khởi động dịch vụ đạt, gồm kiểm tra nhánh RAM thấp và transaction/security được giữ, áp dụng lặp lại, mẫu tùy chỉnh và tệp lỗi cú pháp không bị ghi đè. Thử hàm trên bản init gốc bằng BusyBox của NAS tạo kết quả giống hệt init đang chạy; gọi lại trên init thật không thay đổi. Cú pháp installer kiểm tra trên BusyBox đạt. Không chạy lại toàn bộ installer trên NAS đang phục vụ.

Đây là cập nhật **mã nguồn main**; các gói release đã xuất trước đó không tự thay đổi. Cập nhật gói KSMBD của OpenWrt sau này có thể thay init, cần kiểm tra lại hoặc áp dụng từ bộ cài mới.

## Hoàn tác riêng điều chỉnh NAS

Trong SSH root trên đúng NAS đã thử, có thể trả về hai giá trị cũ rồi restart chia sẻ:

```sh
sed -i 's/smb2 max read = 256K/smb2 max read = 1M/;s/smb2 max write = 256K/smb2 max write = 1M/' /etc/init.d/ksmbd
sh -n /etc/init.d/ksmbd && /etc/init.d/ksmbd restart
```

Thao tác restart làm các phiên SMB kết nối lại. [Bản diff chính xác](ksmbd-256k.patch) và bản sao root-only cho phép đối chiếu trước khi hoàn tác. Cấu hình cache Windows có lệnh hoàn tác riêng trong [hướng dẫn ban đầu](README.md).

## Giới hạn còn lại

Tailscale vẫn qua DERP Hong Kong; đường trực tiếp chưa thiết lập. Không tăng được băng thông Internet bằng cache hoặc kích thước gói SMB. Kết quả hiện tại xác nhận các lượt thử đạt, không bảo đảm tốc độ cố định, mọi kích thước tệp đều đạt hoặc không còn gián đoạn lâu dài.

Bằng chứng: [lượt lỗi với giới hạn I/O 1 MiB](before-256k-failure.json), [ba vòng 4 MiB](repeat-4mib.json), [lượt 16 MiB](repeat-16mib.json), [cấu hình Windows](windows-client-profile.json). Bằng chứng chỉ chứa dữ liệu mẫu, thời gian và trạng thái; không chứa mật khẩu hoặc khóa BitLocker.
