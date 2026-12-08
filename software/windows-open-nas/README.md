# My Nas trên Windows

**My Nas 1.3.1** là ứng dụng Windows hiện hành để duyệt tệp và sao lưu NAS. Giao diện Qt 6 / PySide6 có bốn mục: **Tệp tin · Sao lưu · Kết nối · Cài đặt**. © Trần Đăng Khoa.

Bản Windows là một tệp `KhoaNAS-Open.exe`, đóng gói giao diện cùng trình trợ giúp Go chạy ẩn. Người dùng không cài trình trợ giúp hay ứng dụng Tailscale riêng. My Nas không cài Windows service, VPN adapter hoặc thêm route cho toàn hệ thống. Ứng dụng cài trong tài khoản hiện tại, không cần quyền quản trị, lưu bản ổn định và dữ liệu dưới `%LOCALAPPDATA%\KhoaNAS-Open`, đồng thời tạo shortcut **My Nas** trong Start Menu.

## Bắt đầu

1. Chạy `KhoaNAS-Open.exe`. My Nas chép hoặc cập nhật bản cài theo tài khoản Windows hiện tại rồi mở giao diện.
2. Trong **Kết nối**, chọn **Từ xa · Tailscale trong My Nas** hoặc **Mạng nội bộ · LAN**. Với kết nối từ xa, bấm **Đăng nhập Tailscale** rồi hoàn tất đăng nhập trong trình duyệt. Sau đó nhập địa chỉ IPv4 của NAS và tài khoản SMB. My Nas dùng thiết bị Tailscale riêng của ứng dụng để kết nối NAS.
3. Bấm **Kết nối NAS**, chọn share rồi dùng **Tệp tin** hoặc **Sao lưu**.
4. Bấm **Cài đặt → Lưu thiết lập** để thêm địa chỉ NAS hiện tại vào danh sách được phép. Liên kết `khoanas://` từ router sẽ mở share đó bên trong My Nas sau khi kiểm tra địa chỉ và tên share.
5. **Nhớ mật khẩu trên máy tính này** là tùy chọn. Khi bật và lưu, mật khẩu SMB được lưu trong Windows Credential Manager. Với chế độ Tailscale, mục lưu mật khẩu được gắn với danh tính Tailscale đã đăng nhập bằng mã nhận diện ẩn, địa chỉ NAS và tài khoản SMB; chế độ LAN gắn với địa chỉ NAS và tài khoản. Khi bỏ chọn, My Nas không lưu mật khẩu SMB trong hồ sơ kết nối.

Hồ sơ lưu chế độ kết nối và share. **Tự kết nối khi mở My Nas** sẽ thử kết nối lại với NAS khi ứng dụng mở nếu mật khẩu sẵn có và Tailscale đang chạy khi dùng chế độ từ xa.

## Tệp tin

Duyệt share và thư mục, tìm trong danh sách hiện tại, tạo thư mục, xem thông tin tệp, đổi tên, xóa tệp hoặc thư mục rỗng, tải tệp lên và tải xuống. My Nas từ chối tải lên khi tên tệp đã tồn tại trên NAS. Khi tệp đích trên Windows đã tồn tại, ứng dụng hỏi trước khi ghi đè. Không có thao tác ghi đè âm thầm.

Giới hạn xem trước: ảnh tối đa 32 MiB, định dạng văn bản được hỗ trợ tối đa 2 MiB, PDF tối đa 100 MiB. Ảnh và tài liệu được xem trong ứng dụng. Âm thanh/video được phát theo luồng từ NAS qua địa chỉ loopback riêng trên máy tính. Việc phát phụ thuộc bộ giải mã Qt Multimedia có trên Windows. Các loại tên tệp được hỗ trợ gồm MP4, M4V, MOV, MP3, WAV, M4A và AAC; phần mở rộng phù hợp không đảm bảo máy có codec tương ứng. Có thể tải xuống tệp không phát được.

## Sao lưu

Chọn thư mục nguồn Windows và thư mục đích trong share NAS đang mở. Sổ theo dõi cục bộ ghi nhận đường dẫn nguồn, tên tương đối, kích thước và thời điểm sửa đổi của lần tải lên thành công. Ở lần sau, tệp đã ghi nhận chỉ được bỏ qua nếu đường dẫn đích vẫn tồn tại trên NAS với kích thước khớp. Nếu tệp đích đã có nhưng không khớp sổ theo dõi hoặc kích thước, My Nas báo xung đột và giữ nguyên tệp NAS; ứng dụng không ghi đè. Nếu tệp đã bị xóa khỏi NAS mà tệp nguồn còn tồn tại, lần sao lưu sau sẽ tải tệp đó lên lại. Thư mục nguồn chỉ được đọc và vẫn ở nguyên vị trí.

Chọn 1, 2 hoặc 4 luồng tải song song. Có thể chạy sao lưu thủ công hoặc bật **Lặp tự động** mỗi 5, 15 hoặc 30 phút khi My Nas đang chạy và kết nối NAS còn hoạt động. Bật **Khởi động cùng Windows** trong **Cài đặt** để My Nas mở ở khay hệ thống sau khi đăng nhập Windows. Tác vụ tự động cần ổ nguồn đang truy cập được và NAS đang kết nối.

Giám sát router là tùy chọn. Mật khẩu router chỉ dùng cho phiên kiểm tra tình trạng router trong lúc sao lưu; không được ghi vào hồ sơ My Nas.

## File Explorer và phạm vi Tailscale

Nút **Mở trong File Explorer** dùng kết nối SMB của Windows. Explorer chỉ tới được NAS khi Windows đã có đường mạng tới thiết bị, chẳng hạn qua LAN hoặc qua ứng dụng Tailscale Windows đã được cài và kết nối. Tailscale riêng bên trong My Nas chỉ chuyển tiếp kết nối của My Nas; nó không thêm route cho Windows và không làm đường dẫn UNC trong Explorer hoạt động.

Windows cũng giữ thông tin đăng nhập SMB riêng cho Explorer. Nếu Windows báo lỗi 1326 sau khi khởi động lại, mở đường dẫn NAS trong Explorer và đăng nhập lại tài khoản SMB; lựa chọn nhớ mật khẩu trong My Nas chỉ áp dụng cho My Nas.

Mục **Tệp tin** và **Sao lưu** dùng Tailscale riêng cùng SMB client tích hợp trong My Nas. Khay hệ thống có thể mở NAS bên trong My Nas; nút Explorer nằm riêng trong **Cài đặt** và vẫn phụ thuộc đường mạng của Windows.

## Thông tin giấy phép

Mở **Cài đặt → Thư viện và giấy phép** để đọc thông tin thành phần, Go/Tailscale và toàn văn giấy phép Qt trong cửa sổ My Nas.

## Build từ mã nguồn

Bản build tạo một EXE Windows x64 và thu thập thông tin giấy phép của Qt cùng các thư viện Go. Trình trợ giúp dùng Go **1.27.3**, Tailscale **1.104.4** và mã nguồn `go-smb2` v1.1.0 có bản vá của dự án. Cài Python 3.12 cùng các gói đã ghim trong `requirements.txt`, rồi chỉ định Go 1.27.3 theo `software/android/native/go.mod`:

```powershell
python -m pip install -r software/windows-open-nas/requirements.txt
python software/windows-open-nas/build.py --output dist/nas-open --work build/nas-open --go "C:\path\to\go1.27.3\bin\go.exe"
```

Build gọi `build_native.py`, biên dịch trình trợ giúp với CGO tắt, tạo `build/nas-open/native/native-licenses.txt` và đóng gói các tài nguyên đó vào `dist/nas-open/KhoaNAS-Open.exe`. Thư mục build cũng lưu thông tin build Go. Bản EXE 1.3.1 đã qua kiểm tra đóng gói và có [đường tải trực tiếp từ main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/windows-open-nas/KhoaNAS-Open.exe). Gói `latest` vẫn thuộc bản phát hành trước trong khi đợt kiểm tra NAS 30 giờ còn chạy. Kết nối SMB qua Tailscale riêng cần người dùng đăng nhập lần đầu; xem [phạm vi kiểm chứng và ảnh giao diện](../../reports/2026-12-08-windows-integrated/README.md).

Xem [thông tin thư viện bên thứ ba](assets/THIRD-PARTY-NOTICES.md). Giữ tệp `native-licenses.txt` được tạo cùng bản build bên cạnh gói phân phối.

Mã nguồn hiện hành nằm trong thư mục này. Mã PC cũ vẫn được giữ làm tài liệu tham khảo tại [`software/pc/khoa_nas_pc.py`](../pc/khoa_nas_pc.py); người dùng Windows chỉ cần ứng dụng My Nas nêu trên.
