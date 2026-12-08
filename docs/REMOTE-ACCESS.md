# Truy cập NAS từ xa trên Windows và Android

Hướng dẫn cập nhật **09/12/2026**. My Nas 1.3.1 trên Windows có Tailscale riêng trong ứng dụng để duyệt, xem trước, truyền tệp và sao lưu; các chức năng này không cần cài Tailscale riêng trên Windows. **File Explorer dùng kết nối mạng của Windows**, vì vậy cần LAN hoặc ứng dụng Tailscale Windows đã kết nối. Router và ổ NAS cần được bật; máy Windows ở nhà không cần chạy thường trực.

Hướng dẫn cũng có ngay trong LuCI tại **Các dịch vụ → NAS → Hướng dẫn kết nối**: [mở qua Tailscale](http://100.114.53.95/cgi-bin/luci/admin/services/nas/connect) hoặc [mở trong mạng nhà](http://192.168.1.1/cgi-bin/luci/admin/services/nas/connect). Trang lấy IP và danh sách share từ cấu hình router, cho chọn LAN/Tailscale, xem Windows/Android, sao chép đường dẫn và làm mới thông tin; đồng thời cảnh báo share chưa gắn hoặc chỉ đọc. Từ trang **Ổ đĩa** cũng có liên kết tới hướng dẫn.

## Địa chỉ và trạng thái hiện tại

| Mục | Giá trị |
|---|---|
| Router trong Tailscale | `100.114.53.95`, tên thiết bị `openwrt` |
| Trang quản lý ổ đĩa từ xa | [NAS → Ổ đĩa](http://100.114.53.95/cgi-bin/luci/admin/services/nas/disks) |
| Share BitLocker 100 GiB | `\\100.114.53.95\BITLOCKER` — hiện **đọc/ghi**, đã kiểm tra SMB ngày 30/10 |
| Share NTFS khoảng 831,5 GiB | `\\100.114.53.95\DANGKHOA` — đã hết dirty sau CHKDSK trên Windows, hiện **đọc/ghi** |
| Tài khoản SMB | `nas`; mật khẩu nhập trực tiếp trên thiết bị, không ghi trong repo |
| Cổng SMB | TCP `445` trong tailnet |

Đây là địa chỉ của router tham chiếu. Sau reset/đăng ký lại Tailscale hoặc đổi router, lấy IPv4 mới trong danh sách thiết bị Tailscale hoặc chạy `tailscale ip -4` trên router, rồi thay địa chỉ trong các ví dụ. Khi đang ở xa, dùng IP Tailscale thay cho IP LAN `192.168.1.1`.

## 1. Chọn cách kết nối trên Windows

Với **My Nas 1.3.1**, tải [KhoaNAS-Open.exe từ main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/windows-open-nas/KhoaNAS-Open.exe) rồi mở **Kết nối**. Chọn **Từ xa · Tailscale trong My Nas**, bấm **Đăng nhập Tailscale** và hoàn tất lần đăng nhập đầu tiên trong trình duyệt bằng danh tính được cấp quyền vào tailnet. Nhập IP NAS và tài khoản SMB, rồi bấm **Kết nối NAS**. Từ **Tệp tin**, duyệt và xem trước nội dung; từ **Sao lưu**, chọn thư mục nguồn/đích, 1/2/4 luồng, hoặc bật lịch 5/15/30 phút. Lịch chỉ chạy khi My Nas còn mở (có thể thu nhỏ xuống khay hệ thống).

My Nas giữ danh tính Tailscale trong dữ liệu riêng của app. Kết nối này chỉ dùng cho chức năng bên trong My Nas; nó không cài VPN, không tạo route cho Windows và không làm Explorer truy cập được UNC.

## 2. Tailscale của Windows cho Explorer và ứng dụng SMB khác

Các bước dưới dành cho **File Explorer** trên Windows và ứng dụng SMB Android khác. Có thể bỏ qua nếu chỉ dùng My Nas trên Windows hoặc Khoa NAS trên Android.

1. Cài Tailscale trên thiết bị từ [nguồn chính thức](https://tailscale.com/download).
2. Đăng nhập vào tailnet đã được cấp quyền truy cập router. Nếu dùng tài khoản khác, quản trị tailnet phải mời/chia sẻ thiết bị và cho phép quyền cần thiết.
3. Bật kết nối Tailscale và kiểm tra router `openwrt` đang trực tuyến.
4. Giữ Tailscale kết nối trong lúc dùng NAS.

Router đã chạy Tailscale trực tiếp, nên truy cập IP của router không cần bật exit node hoặc quảng bá cả mạng LAN. Trên Android chỉ có một VPN hoạt động tại một thời điểm; VPN khác có thể ngắt Tailscale. [Tài liệu Android](https://tailscale.com/docs/install/android), [Tailscale và VPN khác](https://tailscale.com/docs/reference/faq/other-vpns).

## 3. Windows: mở dữ liệu bằng File Explorer hoặc map ổ

### Mở nhanh

File Explorer cần đường mạng Windows tới NAS. Kết nối Tailscale Windows hoặc ở trong LAN, rồi nhập UNC như bên dưới. Với My Nas 1.3.1, nút **Mở thư mục NAS** trên trang hướng dẫn router mở share bên trong [My Nas](../software/windows-open-nas/README.md); bản tiện ích 1.2.0 cũ mở Explorer. Giao diện router đang chạy giữ nguyên trong đợt kiểm tra dài hạn, nội dung hướng dẫn mới được áp dụng sau đợt này. Cách nhập UNC thủ công vẫn dùng được.

1. Bật Tailscale.
2. Mở **File Explorer / Trình khám phá tệp**.
3. Bấm thanh địa chỉ, nhập:

   ```text
   \\100.114.53.95\BITLOCKER
   ```

4. Khi được hỏi tài khoản, chọn **More choices / Lựa chọn khác → Use a different account / Dùng tài khoản khác** nếu cần; nhập user `nas` và mật khẩu SMB.
5. Sau khi mở được, thao tác tệp theo trạng thái thực tế của share. Ngày 30/10 đã thử tạo, đọc lại và xóa tệp trên cả BITLOCKER và DANGKHOA; nếu trang Ổ đĩa báo chỉ đọc thì không thể ghi.

### Map ổ bền vững

1. Trong **This PC / PC này**, chọn **Map network drive / Ánh xạ ổ đĩa mạng**. Trên một số bản Windows 11, mục này nằm trong nút `…`.
2. Chọn chữ cái chưa sử dụng, ví dụ `Q:`.
3. Folder / Thư mục: `\\100.114.53.95\BITLOCKER`.
4. Chọn **Reconnect at sign-in / Kết nối lại khi đăng nhập** và **Connect using different credentials / Kết nối bằng thông tin đăng nhập khác** nếu cần.
5. Hoàn tất và nhập user `nas` cùng mật khẩu SMB.

Cách tương đương bằng Terminal; dấu `*` yêu cầu nhập mật khẩu tại prompt, không đưa mật khẩu vào lệnh:

```powershell
net use Q: \\100.114.53.95\BITLOCKER * /user:nas /persistent:yes
```

Đổi `Q:` nếu chữ cái này đã dùng cho ổ khác. Khi đăng nhập Windows mà Tailscale chưa sẵn sàng, ổ mạng có thể hiện dấu đỏ; bật Tailscale rồi mở lại đường dẫn UNC để nối lại. [Hướng dẫn ánh xạ ổ của Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/file-sharing-over-a-network-in-windows).

### Kiểm tra kết nối

```powershell
tailscale status
Test-NetConnection 100.114.53.95 -Port 445
Test-Path '\\100.114.53.95\BITLOCKER'
```

TCP phải thành công trước khi xử lý tài khoản SMB. `Test-Path=True` chứng minh share mở được bằng thông tin đăng nhập hiện có; không chứng minh share cho phép ghi.

## 4. Android: dùng Khoa NAS có Tailscale tích hợp

Khoa NAS 2 có ba mục **Tệp, Ổ đĩa, Kết nối**. Mã nguồn và hướng dẫn build nằm ở
[software/android](../software/android/README.md). App đăng nhập Tailscale bằng thiết bị
riêng, dùng kết nối TCP trong tiến trình qua tsnet; không cần cài app Tailscale/VPN riêng.

1. Trong **Kết nối**, chọn **Từ xa → Đăng nhập Tailscale** và tự xác thực.
2. Nhập IP router hiện tại, tài khoản `nas` và mật khẩu SMB rồi nhấn **Kết nối NAS**.
3. Chọn `DANGKHOA` hoặc `BITLOCKER` từ danh sách share do router cung cấp.
4. Muốn quản lý phân vùng, mở **Ổ đĩa** và đăng nhập tài khoản LuCI riêng.

Trong mạng nhà chọn **Trong nhà** và dùng IP LAN. App không chuyển lưu lượng của ứng dụng
khác qua Tailscale và chưa có dịch vụ đồng bộ nền. Tài khoản SMB chỉ được lưu mật khẩu khi
chọn **Nhớ đăng nhập**; mật khẩu quản trị router chỉ dùng trong bộ nhớ.

### Dùng ứng dụng quản lý tệp khác

Trong tab Android của trang hướng dẫn, nút **Mở thư mục NAS** dùng liên kết `smb://` theo IP và share đang chọn. Chỉ những ứng dụng có đăng ký nhận liên kết này mới mở trực tiếp; nếu không mở được, thêm kết nối thủ công theo các bước bên dưới.

Trên Android, NAS hiện thành một **kết nối mạng trong ứng dụng quản lý tệp**. Chọn ứng dụng hỗ trợ SMB2/SMB3 và cho nhập tên share, chẳng hạn các ứng dụng được nêu trong [hướng dẫn NAS từ xa của Tailscale](https://tailscale.com/docs/use-cases/personal-or-at-home-use/access-nas-media-file-servers?tab=android).

1. Mở Tailscale, kết nối đúng tailnet và xác nhận router trực tuyến.
2. Mở ứng dụng quản lý tệp → **Network / Mạng → Add connection / Thêm kết nối → SMB hoặc Windows share**. Tên menu phụ thuộc ứng dụng.
3. Điền:

   | Trường | Giá trị |
   |---|---|
   | Server / Host / Địa chỉ | `100.114.53.95` |
   | Port / Cổng | `445` |
   | Share / Thư mục chia sẻ | `BITLOCKER` |
   | Username / Tài khoản | `nas` |
   | Password / Mật khẩu | Mật khẩu SMB của user `nas` |
   | Domain / Miền | Để trống, trừ khi ứng dụng yêu cầu cấu hình khác |
   | Phiên bản giao thức | SMB2 hoặc SMB3 |

4. Lưu kết nối rồi mở `BITLOCKER`. Nếu ứng dụng liệt kê share sau khi đăng nhập, chọn `BITLOCKER` trong danh sách.
5. Để dùng khi không có mạng, chép tệp cần thiết về bộ nhớ điện thoại. Truy cập trực tiếp trên NAS cần Internet và Tailscale đang kết nối.

Các APK Khoa-NAS v1 và thư mục `apps/android` là bản lịch sử, có danh sách `NAS1/NAS2/PRIVATE`
và IP cũ. Bản Khoa NAS 2 trong `software/android` lấy danh sách share thật sau khi đăng nhập.

### Android không bật VPN Tailscale riêng

Khoa NAS 2 dùng [tsnet](https://tailscale.com/docs/features/tsnet) qua cầu nối native Go/Kotlin.
Kết nối từ xa luôn dùng TCP netstack của tsnet, không tự rơi về mạng LAN/hệ thống. Trạng thái thiết bị
ở vùng dữ liệu riêng của app, không có auth key dùng chung trong APK. Các ứng dụng quản lý
tệp khác vẫn cần Tailscale/VPN riêng khi ở ngoài nhà. Không mở SMB 445 ra Internet.

## 5. Mở khóa hoặc quản lý ổ từ xa bằng LuCI

Khi Tailscale đang kết nối, mở:

[http://100.114.53.95/cgi-bin/luci/admin/services/nas/disks](http://100.114.53.95/cgi-bin/luci/admin/services/nas/disks)

1. Đăng nhập tài khoản quản trị router.
2. Trong **NAS → Ổ đĩa**, tìm đúng phân vùng theo nhãn, dung lượng và UUID.
3. Bấm **Quản lý**. Với BitLocker, nhập mật khẩu phân vùng nếu chưa có khóa đã lưu.
4. Bật **Tự mở khóa và gắn sau khởi động** nếu muốn lưu mật khẩu đã xác minh trên router, rồi bấm **Lưu và mở khóa**.
5. Đợi trạng thái **Đã gắn · chỉ đọc** hoặc **Đã gắn · đọc/ghi** trước khi mở share SMB.

Mỗi phân vùng có cấu hình riêng theo UUID. Khi thay ổ, quét lại và thiết lập ổ mới; cấu hình cũ không áp dụng theo tên `sda`/`sdb`.

| Thông tin đăng nhập | Dùng ở đâu |
|---|---|
| Tài khoản Tailscale | Đưa thiết bị vào tailnet được phép |
| Tài khoản quản trị router | Mở LuCI, chỉnh cấu hình và quản lý ổ |
| Mật khẩu BitLocker | Mở khóa phân vùng mã hóa trên router |
| User `nas` + mật khẩu SMB | Đọc/ghi share trong File Explorer hoặc SMB client Android |

Các loại mật khẩu này độc lập. Khóa BitLocker lưu trên router chỉ root được đọc; người chiếm được quyền root hoặc flash/backup chứa khóa có thể lấy mật khẩu. Giữ recovery key riêng.

Đổi mật khẩu tại **Các dịch vụ → NAS → Tài khoản SMB**: [mở trang qua Tailscale](http://100.114.53.95/cgi-bin/luci/admin/services/nas/accounts), tìm dòng `nas` và bấm **Đổi mật khẩu SMB**. Nhập mật khẩu mới hai lần rồi lưu. Trang liệt kê các tài khoản được gán trong thư mục chia sẻ cùng tên thư mục được phép truy cập; liên kết **Thiết lập quyền truy cập thư mục** dẫn sang tab **Chia sẻ** để sửa người dùng được phép.

Muốn thêm người dùng, bấm **Thêm tài khoản SMB**, nhập tên tài khoản mới, mật khẩu hai lần và chọn từng thư mục được phép. Tên bắt đầu bằng chữ thường, gồm tối đa 31 chữ thường/số/gạch dưới/gạch ngang. Tài khoản chỉ dùng truy cập NAS, không đăng nhập quản trị router. Quyền đọc/ghi theo thiết lập của share; thư mục không chọn sẽ không được cấp quyền. Cần gắn ổ trước khi tạo tài khoản. Sau khi lưu, dùng tài khoản và mật khẩu mới trên Windows/Android.

Bạn cũng có thể mở cùng hộp thoại từ **Hướng dẫn kết nối → Đổi mật khẩu SMB**. Cần phiên LuCI có quyền quản trị NAS. Chỉ đổi mật khẩu tài khoản SMB đã có trong cấu hình share; không đổi mật khẩu root hoặc BitLocker. Sau khi đổi, kết nối lại thiết bị bằng mật khẩu mới. Tab **Chia sẻ** chỉ cấu hình chia sẻ và quyền thư mục, không có mục đổi mật khẩu. Các đường dẫn cũ tới Ổ đĩa, Chia sẻ mạng, Tài khoản SMB và Hướng dẫn kết nối vẫn chuyển nội bộ tới các tab NAS tương ứng.

## 6. Khi không truy cập được

| Hiện tượng | Kiểm tra/xử lý |
|---|---|
| Không tới được router | Tailscale ở cả hai đầu, đúng tailnet/quyền, router trực tuyến, Internet hoạt động |
| Windows TCP 445 thất bại | ACL/grants tailnet, rule firewall và dịch vụ SMB có đang lắng nghe địa chỉ Tailscale của NAS; xem [hồ sơ SMB](SMB-USERSPACE.md) |
| Hỏi mật khẩu nhiều lần | Dùng mật khẩu SMB của `nas`, không dùng mật khẩu root hoặc BitLocker |
| Windows lỗi 1219 | Chạy `net use` để xác định kết nối trùng tới đúng router; ngắt riêng map NAS liên quan rồi nối lại. Không xóa toàn bộ map đang dùng |
| Thấy thư mục rỗng/share không dùng được | Kiểm tra phân vùng đã mount thật trong trang Ổ đĩa; sự tồn tại của tên share không chứng minh dữ liệu đã được gắn |
| `DANGKHOA` chưa mở được | Kiểm tra trạng thái gắn. Ngày 30/10 đã hết dirty và ghi được; nếu dirty tái xuất hiện, sao lưu và kiểm tra NTFS trên ổ cắm trực tiếp vào Windows |
| `BITLOCKER` không ghi được | Kiểm tra trạng thái mount thực tế và quyền share. Ngày 30/10 đã chuyển RW thành công sau CHKDSK; manager không force dirty NTFS |
| Ứng dụng SMB Android khác mất kết nối khi bật VPN khác | Android chỉ cho một VPN hoạt động; Khoa NAS 2 dùng Tailscale trong tiến trình và không chiếm ô VPN này |
| IP không còn đúng sau reset | Lấy IP mới từ Tailscale, cập nhật kết nối Windows/Android và URL LuCI |

Không mở hoặc port-forward TCP 445 từ Internet công cộng. Dùng đường tailnet đã xác thực; WAN trên hệ thống tham chiếu vẫn từ chối kết nối vào.

## Kiểm chứng cập nhật 08/12/2026

NAS hiện dùng Samba ngoài kernel, AES phần mềm và 32 SMB credits. Đã kiểm thử chạy lại bộ cài giữ tài khoản/khóa và tiến trình dịch vụ; reboot sạch xác nhận BitLocker tự mở, hai phân vùng gắn RW và tệp ghi trước reboot đọc lại khớp hash. [Kết quả tải đồng thời, phục hồi dịch vụ và theo dõi sau reboot](../reports/2026-12-08-userspace-smb/README.md).

## Lịch sử kiểm chứng ngày 29/10/2026

- Router Tailscale `100.114.53.95` chạy; firewall cho quản trị/SMB từ zone Tailscale và không mở SMB ra WAN.
- KSMBD template có `tailscale0`; Windows báo TCP 445 thành công qua interface **Tailscale** và `Test-Path \\100.114.53.95\BITLOCKER=True`.
- BitLocker tự mở, mount chỉ đọc và SMB đọc được sau reboot thật, không chạy unlock thủ công.
- Lần kiểm tra này chưa đưa điện thoại ra 4G/5G hoặc thử Android thực tế. Các bước Android là hướng dẫn cấu hình, không phải kết quả đã thử trên điện thoại.

### Cập nhật kiểm thử Android ngày 30/10/2026

[Khoa NAS 2 trên LDPlayer](../reports/2026-10-30-android-integrated/README.md) đã duyệt SMB,
tạo/đổi tên/xóa thư mục thử nghiệm, tải xuống/lên khớp nội dung và đọc trạng thái hai phân vùng
thật qua RPC có xác thực. Tailscale nhúng đã khởi tạo và mở trình duyệt; tài khoản thật chưa
được đăng nhập. Chưa kiểm thử điện thoại vật lý hoặc mạng di động độc lập.

Để tự kiểm thử từ xa độc lập: trên Android tắt Wi-Fi, dùng 4G/5G, mở Khoa NAS → Từ xa,
đăng nhập Tailscale rồi mở `BITLOCKER`; trên Windows dùng mạng khác LAN router.

## App Android 2.3

[Tải/cài bản mới](INSTALL.md), đăng nhập Tailscale tích hợp và chọn router từ danh sách thiết bị. Duyệt ảnh dạng lưới, phát video trực tiếp, cắt/xoay ảnh và [tự sao lưu thư mục ảnh/video](ANDROID-BACKUP.md). Trạng thái dịch vụ mới nhất ở [CURRENT-STATE](CURRENT-STATE.md); kết quả cũ không bảo đảm router hiện vẫn truy cập được.
