# Quản lý ổ đĩa trong LuCI

Mã đang triển khai trên OpenWrt 25.12.6, cập nhật ngày 30/10/2026. Chỉ còn một mục **Các dịch vụ → NAS**, với các tab **Ổ đĩa, Chia sẻ, Tài khoản SMB, Hướng dẫn kết nối**. Các đường dẫn cũ vẫn là alias tới tab tương ứng. Tab **Ổ đĩa** (`/cgi-bin/luci/admin/services/nas/disks`) nhận danh sách ổ/phân vùng thực tế và lưu thiết lập theo UUID.

**NAS → Hướng dẫn kết nối** (`/cgi-bin/luci/admin/services/nas/connect`) hướng dẫn mở NAS trên Windows/Android ngay trong router. Chọn truy cập từ xa qua Tailscale hoặc mạng nhà, rồi chọn thư mục chia sẻ. IP, tài khoản SMB được cấu hình, trạng thái gắn/chỉ đọc và đường dẫn sao chép lấy từ router hiện tại; không cố định theo ổ hoặc IP tham chiếu. Có liên kết tới trang này ngay trong trang Ổ đĩa.

Nút **Mở thư mục NAS** trên Windows dùng [tiện ích mở File Explorer](../../software/windows-open-nas/README.md); cài một lần cho từng máy. Trên Android dùng liên kết `smb://`, cần ứng dụng quản lý tệp tương thích. Nút lấy IP/share đang chọn và không đổi quyền đọc/ghi của ổ.

Liên kết **Đổi mật khẩu SMB** ngay dưới tài khoản mở form nhập/xác nhận mật khẩu cho user SMB hiện có. RPC `nas.smb.password` cần quyền ghi của nhóm quản trị NAS, kiểm tra user trong cấu hình share, chuyển UTF-8 sang UTF-16LE và dùng `digest.md4` tạo NT hash trong tiến trình. Cơ sở dữ liệu KSMBD được thay nguyên tử, quyền 0600; không truyền mật khẩu rõ qua URL, argv, tiến trình con hay tệp tạm. Cách này tránh lỗi termios chưa khởi tạo của prompt `ksmbd.adduser` 3.5.6 khi stdin là pipe. Không đổi mật khẩu `nas` thật khi triển khai.

Trong form, liên kết **Thiết lập tài khoản SMB** cạnh ô chọn tài khoản mở **NAS → Tài khoản SMB** ở tab mới. Tab này liệt kê tài khoản được gán trong thư mục chia sẻ, thư mục được phép truy cập, nút **Đổi mật khẩu SMB** và **Thêm tài khoản SMB**. Nút **Thiết lập quyền truy cập thư mục** dẫn sang tab **Chia sẻ**.

Khi thêm, quản trị viên nhập tên 1–31 ký tự chữ thường/số/gạch dưới/gạch ngang, mật khẩu hai lần và chọn rõ các share riêng tư. RPC `nas.smb.create` từ chối tên đã tồn tại trong Unix hoặc KSMBD; không ghi đè tài khoản có sẵn, không bật khách hoặc Force Root. Tài khoản Unix bị khóa mật khẩu, shell `/bin/false`, không tạo home. Tài khoản SMB dùng UID/GID khác root của chủ sở hữu dữ liệu hiện tại để đọc được các tệp NTFS 0600; các share đã chọn phải có cùng chủ sở hữu và được gắn. Đây là phân quyền **theo share**, không tách chủ sở hữu từng tệp giữa các tài khoản. Share không được chọn vẫn bị KSMBD chặn. Luồng có khóa chống tạo đồng thời và dọn danh tính mới nếu ghi mật khẩu/cấu hình thất bại.

## Chức năng

Cập nhật 04/12: đã kiểm thử reboot thật, BitLocker tự mở và hai phân vùng đọc/ghi được qua đường cấu hình hiện có. Sửa nhánh tắt máy để cron/hotplug không gắn lại ổ trong lúc đang tháo; chờ khóa thao tác gắn có giới hạn và báo lỗi khi ổ bận. [Cấu hình, số liệu và giới hạn khi mất điện](../../reports/2026-12-04-nas-boot/README.md).

Cập nhật 30/11: manager kiểm tra dependency mapper và diskseq ngay cả khi volume đang gắn. Nếu USB đổi tên, mapper của thiết bị cũ được tháo bình thường và mở lại chỉ đọc theo UUID; mount bận thì dừng. Mapper khỏe được giữ nguyên, SMB chỉ restart khi quyền chia sẻ đổi. NTFS dirty cần sửa riêng trước khi ghi; trên ổ tham chiếu đã sửa giới hạn từ xa bằng ntfsfix sau xác nhận có bản sao dữ liệu, kiểm tra và thử ghi đạt. Không tự động chạy ntfsfix trong manager. [Nguyên nhân, sửa từ xa và kiểm thử](../../reports/2026-11-30-bitlocker-recovery/README.md).

- Xem dung lượng, filesystem, trạng thái gắn/mở khóa, dung lượng trống và share SMB hiện có.
- Thiết lập tên hiển thị, đường dẫn dưới `/mnt`, chỉ đọc/đọc ghi, tự gắn/mở khóa cho từng UUID.
- Nhập mật khẩu BitLocker trực tiếp trong LuCI; xử lý nền, không truyền qua argv hoặc URL.
- Chỉ lưu mật khẩu đã xác minh khi bật tự mở; khóa root-only trong `/etc/nas-disks/keys/` (thư mục 0700, tệp 0600).
- Gắn/tháo an toàn; không force dirty NTFS, không format hoặc sửa filesystem tự động.
- Nhận thay đổi thiết bị và disk sequence; có nút quét lại. Ổ khác UUID không nhận nhầm khóa/cấu hình của ổ cũ.
- Tiếng Việt/Anh theo ngôn ngữ LuCI; bổ sung bản dịch Tailscale và các nút dịch vụ.
- Sửa chung theme Material để nhãn menu dài xuống dòng, không che nội dung.

Các filesystem có thể gắn còn phụ thuộc driver đã cài trên router. `dm-zero` phải khớp kernel để dùng BitLocker; xem [gói cho 6.12.112](../../releases/dm-zero/6.12.112/README.md).

## Cài mới hoặc cài lại

Thiết bị cần có LuCI, `rpcd-mod-ucode`, `ucode-mod-digest`, `shadow-useradd`, `block-mount`, `cryptsetup`, `kmod-dm`, driver filesystem tương ứng và KSMBD nếu dùng SMB. Script dành cho OpenWrt 25.12 dùng ucode; không restore nguyên cấu hình router cũ.

1. Chép **cả thư mục này** sang router qua SSH/SCP. Không chép các khóa, mật khẩu hoặc backup riêng tư vào repo.
2. Nếu nâng từ manager BitLocker cũ, tháo volume cũ an toàn trước khi chuyển. Installer tắt hook/service cũ, không tự đóng volume đang sử dụng và không tự chuyển khóa cũ.
3. Trên router, đứng trong thư mục đã chép và chạy:

   ```sh
   sh install.sh
   ```

4. Đăng xuất/đăng nhập lại LuCI để phiên mới nhận ACL của trang. Mở **Các dịch vụ → NAS → Ổ đĩa → Quản lý** trên phân vùng mong muốn.
5. Chọn đường dẫn, chế độ truy cập và tự gắn/mở khóa; với BitLocker, nhập mật khẩu rồi bấm **Lưu và mở khóa**.

Installer không chứa UUID, IP, đường dẫn mount riêng của ổ tham chiếu hoặc mật khẩu. Cấu hình hiện có trong `/etc/config/nas_disks` được giữ; bản sao cấu hình trước thay đổi nằm trong `/root/nas-disks-install-<thời gian>/`.

Tắt tự mở không xóa khóa đã lưu. Người có root hoặc đọc được flash/backup chứa khóa có thể lấy mật khẩu. Giữ recovery key riêng. Sau nâng firmware/kernel, phải kiểm tra lại module và các tệp tùy chỉnh.

## Mã và bản dịch

| Tệp | Nơi dùng trên router |
|---|---|
| `disks.uc` | `/usr/share/rpcd/ucode/disks.uc`, object `nas.disks` |
| `acl.json`, `menu.json` | RPC ACL và menu LuCI |
| `nas-disks.js`, `nas-connect.js`, `nas-accounts.js` | View quản lý ổ, hướng dẫn kết nối và tài khoản SMB trong LuCI |
| `nas-smb-dialog.js` | Hộp thoại đổi mật khẩu SMB dùng chung cho hai trang |
| `nas-disks-manager` | Mount/unmount theo UUID, reconcile |
| `nas-disks-job` | Xử lý mật khẩu và thao tác nền |
| `nas-disks-scan` | Quét sysfs, block metadata và trạng thái mount |
| `nas-disks.init`, `96-nas-disks` | Boot S96 và hotplug |
| `vi.json`, `tailscale.vi.json` | Nguồn dịch |
| `compile_catalog.py` | Tạo catalog LMO Việt/Anh gốc của LuCI |
| `material-layout-fix.css`, `patch-material.uc` | Sửa menu Material và nạp tài nguyên mới |
| `patch-nas-menu.uc` | Bỏ khai báo menu KSMBD trùng; giữ view/ACL gốc và alias đường dẫn cũ |

Tạo lại catalog trên máy phát triển:

```powershell
python router/luci-disk-manager/compile_catalog.py
```

Kiểm thử hộp thoại đổi mật khẩu (RPC giả lập, không đổi mật khẩu thật):

```powershell
node --test router/luci-disk-manager/tests/smb-dialog.test.cjs
```

Trên router, chép `tests/smb-validation.uc` rồi chạy bằng root để kiểm tra vector hash, các dạng Force Root và yêu cầu tạo sai (không tạo tài khoản thật):

```sh
ucode smb-validation.uc /usr/share/rpcd/ucode/nas-smb.uc
```

Kiểm thử thêm tài khoản/SMB thực tế và ảnh menu gộp: [báo cáo hoàn thiện NAS](../../reports/2026-10-30-nas-consolidation/README.md).

Runtime đã được kiểm tra trực tiếp: cú pháp, API/ACL, xử lý mật khẩu sai, mở khóa thực, root-only key, reboot tự mở và SMB chỉ đọc. Installer là công cụ cài lại được bổ sung vào repo, được kiểm tra cú pháp; không chạy lại installer trên router đang hoạt động trong lần cập nhật Git này.

Ngày 30/10 đã kiểm tra trang Hướng dẫn kết nối bằng Chrome qua IP Tailscale: menu, bản dịch tiếng Việt, Windows/Android, chọn LAN/Tailscale, chọn share chưa gắn/chỉ đọc, làm mới và nút sao chép. API `connection_info` chỉ đọc thông tin kết nối; không đọc hoặc trả về mật khẩu/khóa. Trạng thái gắn nhận diện các mount dữ liệu dưới `/mnt`, không chứng minh quyền tailnet hay kết nối SMB của máy khách. Chưa thử kết nối thực tế từ Android/4G.

Hướng dẫn sử dụng: [truy cập từ xa bằng Windows/Android](../../docs/REMOTE-ACCESS.md). Kết quả triển khai: [báo cáo 29/10](../../reports/2026-10-29-disk-manager/README.md).
