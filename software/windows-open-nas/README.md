# MyNas trên Windows

**MyNas 1.6.11** là ứng dụng Windows để quản lý NAS. Thanh điều hướng Qt 6 / PySide6 gồm bảy mục: **Tổng quan · Ổ mạng · Đồng bộ · Tệp tin · Sao lưu · Kết nối · Cài đặt**. © Trần Đăng Khoa.

Bản Windows là một tệp `MyNas.exe`, nhúng bộ cài VPN độc lập cùng giao diện và trình trợ giúp. Dịch vụ `MyNasNetwork`, adapter `MyNas`, driver Wintun có chữ ký số, socket, thư mục trạng thái và danh tính VPN riêng. Không cần MSI Tailscale. Xác nhận UAC để cài thành phần mạng vào Program Files và ProgramData. Nếu Tailscale cũ đang chạy, phải xác nhận chuyển VPN và đăng nhập thiết bị MyNas mới. Chỉ gỡ Tailscale sau khi kiểm chứng VPN MyNas và SMB. Dữ liệu ứng dụng vẫn nằm trong `%LOCALAPPDATA%\MyNas`.

Nếu nâng cấp từ bản tên cũ và thư mục MyNas đã có dữ liệu nhưng chưa có EXE, bộ cài lưu nguyên thư mục đó thành `MyNas-migration-preserved-*`, rồi chuyển thư mục bản cài cũ sang MyNas. Không ghi đè dữ liệu phát sinh; nếu có hai bản cài hoàn chỉnh thì dừng để tránh hợp nhất sai.

## Tên truy cập nhanh

Trong MyNas, nhập `mynas` hoặc `100.114.53.95` để truy cập cùng NAS. Đường dẫn ổ mạng và đồng bộ nhập bằng tên mynas được chuẩn hóa về IP trước khi lưu và kiểm tra VPN. Thông tin đăng nhập cũ được giữ nguyên.

MyNas tự thiết lập tên Windows và phiên SMB cho `mynas` sau khi kết nối NAS qua VPN. Không cần nút riêng. App chỉ thêm mục hosts cố định nếu NAS thuộc VPN hiện tại và tên không trùng với thiết bị khác; chấp thuận UAC lần đầu nếu Windows yêu cầu. Nếu IP NAS thay đổi, cần cập nhật alias. Khi không thiết lập được tên, app vẫn kết nối bằng IP và thông báo.

## Bắt đầu

1. Chạy `MyNas.exe`. MyNas chép hoặc cập nhật bản cài theo tài khoản Windows hiện tại rồi mở giao diện.
2. Trong **Kết nối**, chọn **Từ xa · VPN MyNas (khuyên dùng)**, nhập IP NAS và tài khoản SMB. Bộ cài sẽ tự chuẩn bị VPN trước khi mở ứng dụng; xác nhận UAC nếu được yêu cầu. Với mạng nội bộ, chọn **Mạng nội bộ · LAN**. Engine riêng được giữ làm phương án dự phòng, không hỗ trợ ổ Windows từ xa.
3. Bấm **Kết nối NAS**: MyNas tự bật mạng VPN và mở trang đăng nhập nếu cần, sau đó tự kết nối SMB khi VPN sẵn sàng và đã có mật khẩu cho đúng danh tính. Khi xác thực danh tính mới lần đầu, nhập lại mật khẩu SMB và bấm kết nối nếu ứng dụng yêu cầu. Cả **Kết nối NAS** và **Bật / đăng nhập VPN** đều khởi động VPN rồi tự kết nối SMB khi có thông tin đăng nhập hợp lệ. **Ngắt kết nối** chỉ ngắt phiên NAS; **Ngắt VPN** tắt VPN và đóng phiên NAS phụ thuộc VPN đó. App không tự bật lại trong phiên sau khi người dùng chủ động ngắt. Khi kết nối, app luôn liệt kê tất cả chia sẻ SMB; tên chia sẻ đã lưu chỉ dùng chọn mặc định. Kết nối thủ công, tự kết nối và báo lỗi đều giữ nguyên trang đang xem. Chỉ mở trang xác thực trình duyệt khi VPN thực sự yêu cầu, và mở Tệp tin khi người dùng yêu cầu mở một liên kết NAS cụ thể.
4. Bấm **Cài đặt → Lưu thiết lập** để thêm địa chỉ NAS hiện tại vào danh sách được phép. Liên kết `mynas://` từ router sẽ mở share đó bên trong MyNas sau khi kiểm tra địa chỉ và tên share.
5. **Nhớ mật khẩu trên máy tính này** là tùy chọn. Khi bật và lưu, mật khẩu SMB được lưu trong Windows Credential Manager. Với chế độ Tailscale, mục lưu mật khẩu được gắn với danh tính Tailscale đã đăng nhập bằng mã nhận diện ẩn, địa chỉ NAS và tài khoản SMB; chế độ LAN gắn với địa chỉ NAS và tài khoản. Khi bỏ chọn, MyNas không lưu mật khẩu SMB trong hồ sơ kết nối.

Hồ sơ lưu chế độ kết nối và share. **Tự kết nối khi mở MyNas** sẽ thử kết nối lại với NAS khi ứng dụng mở nếu mật khẩu sẵn có và Tailscale đang chạy khi dùng chế độ từ xa.

## Ổ mạng Windows và đồng bộ

Ổ đã gắn trong Windows có thể còn truy cập được khi chỉ ngắt phiên NAS trong ứng dụng; bảng ổ mạng hiển thị trạng thái Windows riêng. Khi ngắt ổ đang bận, MyNas thử lại có giới hạn rồi yêu cầu đóng tệp đang dùng, không ép ngắt.

Cột **Thao tác** ở từng dòng ổ mạng và đồng bộ có nút **Sửa** và **Xóa**. Xóa chỉ bỏ cấu hình; không xóa dữ liệu. Đổi đường dẫn, ký tự ổ hoặc tài khoản của ổ đang gắn sẽ tự ngắt an toàn, áp dụng thay đổi và kết nối lại; nếu lỗi sẽ thử khôi phục ổ cũ. Ổ đang ngắt vẫn giữ trạng thái ngắt; đổi tên hiển thị không làm gián đoạn kết nối. Khi đổi thư mục đồng bộ, lịch tự động tạm tắt để kiểm tra cặp thư mục mới.

Khi thêm ổ cùng NAS đang kết nối, mặc định dùng phiên SMB MyNas hiện tại, không đăng nhập bằng tài khoản thứ hai. Ổ tự động dùng phiên này chờ NAS kết nối rồi tự gắn; không lưu thêm mật khẩu. Cấu hình cũ bị lỗi 1219 có thể chọn Kết nối và xác nhận dùng phiên NAS; không ngắt các ổ/phiên của ứng dụng khác.

- **Ổ mạng → Thêm ổ:** đặt nhãn quản lý, nhập UNC riêng tư dạng `\\\\192.168.1.1\\DANGKHOA`, chọn Auto, Random hoặc D:–Z:. App không chiếm ổ đang được dùng. Lưu mật khẩu là tùy chọn qua Windows Credential Manager; bật tự kết nối để thử lại khi MyNas chạy. **Pushd** mở CMD riêng; dùng `popd` hoặc đóng CMD để bỏ ổ tạm.
- **Đồng bộ → Thêm tác vụ:** chọn hai thư mục đã tồn tại, chẳng hạn `D:\\IOT` và `\\\\192.168.1.1\\DANGKHOA\\HDD\\IOT`. Chọn hai chiều, tải lên hoặc tải xuống; đặt chu kỳ và mẫu loại trừ. Bật lịch là tùy chọn. Bấm Đồng bộ ngay để chạy thủ công.
- Đồng bộ so sánh SHA-256, chỉ sao chép thay đổi, không truyền lệnh xóa; file chỉ mất ở một bên có thể được khôi phục. Nếu cả hai bản khác nhau và không có cơ sở xác định bản mới an toàn, giữ nguyên cả hai và hiển thị xung đột. Không đồng bộ file tạm, liên kết hoặc junction. Mất truy cập NAS làm tác vụ lỗi và chờ lần thử tiếp theo.
- **Tổng quan:** sidebar có icon, các thẻ trạng thái, dung lượng ổ mạng Windows và biểu đồ tốc độ trung bình của tối đa 12 lần đồng bộ trong phiên hiện tại. Số liệu dung lượng được đọc từ Windows theo từng ổ mạng, không quét hoặc sửa tệp NAS. Ổ mạng có sẵn được liệt kê chỉ đọc bên cạnh cấu hình do MyNas quản lý. Không phải tốc độ đường truyền tức thời.
- Muốn tự chạy sau khi đăng nhập Windows, bật Khởi động cùng Windows trong Cài đặt. Các tác vụ đã bật giữ MyNas chạy nền trong khay hệ thống.
- Chế độ VPN Windows dùng chung đường mạng cho Tệp tin, Sao lưu, Ổ mạng, Pushd và Đồng bộ. Đường dẫn từ xa dùng IP Tailscale đã xác thực; MyNas kiểm tra danh tính VPN và IP nguồn trước khi mở kết nối. Cấu hình ổ/đồng bộ từ xa cũ chưa gắn danh tính VPN cần thêm lại sau khi đăng nhập. Ổ từ xa do MyNas tự kết nối khi chạy nền thay vì đăng ký Windows tự nối không kiểm tra danh tính. Không công khai cổng SMB 445 ra Internet.
- Tên ổ là nhãn trong MyNas; Windows Explorer tự quản lý tên hiển thị. Chế độ đồng bộ không phải mirror xóa 1-1. Thư mục rỗng riêng lẻ chưa được nhân bản.
- Cấu hình nằm trong `control-center.json`, trạng thái đồng bộ trong `sync-state` tại thư mục cài đặt. Không sửa file cấu hình bằng tay khi app đang chạy.

Từ 1.6.11, thư mục có tối đa tám mục giữ cách kiểm tra từng đường dẫn; thư mục lớn lấy metadata theo lô khi Windows/SMB cung cấp danh tính tệp đáng tin cậy; nếu không kiểm chứng được, tự dùng lại cách đọc từng tệp. Bản quét không đổi vẫn kiểm tra metadata và băm lại định kỳ. Khi chép, ứng dụng băm ngay trong lượt đọc nguồn để bỏ một lượt đọc lặp, nhưng vẫn kiểm tra lại nguồn, băm tệp tạm, flush/fsync và xác minh đích trước khi đổi tên. Không bỏ kiểm tra dữ liệu để đổi lấy tốc độ.

## Tệp tin

Duyệt share và thư mục, tìm trong danh sách hiện tại, tạo thư mục, xem thông tin tệp, đổi tên, xóa tệp hoặc thư mục rỗng, tải tệp lên và tải xuống. MyNas từ chối tải lên khi tên tệp đã tồn tại trên NAS. Khi tệp đích trên Windows đã tồn tại, ứng dụng hỏi trước khi ghi đè. Không có thao tác ghi đè âm thầm.

Giới hạn xem trước: ảnh tối đa 32 MiB, định dạng văn bản được hỗ trợ tối đa 2 MiB, PDF tối đa 100 MiB. Ảnh và tài liệu được xem trong ứng dụng. Âm thanh/video được phát theo luồng từ NAS qua địa chỉ loopback riêng trên máy tính. Việc phát phụ thuộc bộ giải mã Qt Multimedia có trên Windows. Các loại tên tệp được hỗ trợ gồm MP4, M4V, MOV, MP3, WAV, M4A và AAC; phần mở rộng phù hợp không đảm bảo máy có codec tương ứng. Có thể tải xuống tệp không phát được.

Với SMB Windows, ảnh đã xem được cache trong RAM tối đa 16 MiB, mỗi ảnh tối đa 8 MiB. Ứng dụng chỉ đọc trước một ảnh kế tiếp không quá 2 MiB; đổi thư mục hoặc kết nối sẽ hủy lượt đọc cũ. Cache kiểm tra lại danh tính, kích thước và thời điểm sửa tệp trước khi dùng. Video/âm thanh dùng bộ đệm RAM 8 MiB, đọc từng đoạn 256 KiB và chuẩn bị tối đa hai đoạn kế tiếp. Tua xa hủy đoạn đọc trước không còn cần; tạm dừng ngừng xếp thêm đoạn dự đoán. Đóng trình xem hoặc ngắt NAS xóa cache. Không ghi cache media lên NAS hay giữ bản sao trên đĩa Windows. Các giới hạn này bảo vệ router nhỏ; không thay đổi băng thông Internet và không bảo đảm hết chờ nếu bitrate video cao hơn tốc độ mạng.

## Sao lưu

Chọn thư mục nguồn Windows và thư mục đích trong share NAS đang mở. Sổ theo dõi cục bộ ghi nhận đường dẫn nguồn, tên tương đối, kích thước và thời điểm sửa đổi của lần tải lên thành công. Ở lần sau, tệp đã ghi nhận chỉ được bỏ qua nếu đường dẫn đích vẫn tồn tại trên NAS với kích thước khớp. Nếu tệp đích đã có nhưng không khớp sổ theo dõi hoặc kích thước, MyNas báo xung đột và giữ nguyên tệp NAS; ứng dụng không ghi đè. Nếu tệp đã bị xóa khỏi NAS mà tệp nguồn còn tồn tại, lần sao lưu sau sẽ tải tệp đó lên lại. Thư mục nguồn chỉ được đọc và vẫn ở nguyên vị trí.

Chọn 1, 2 hoặc 4 luồng tải song song. Có thể chạy sao lưu thủ công hoặc bật **Lặp tự động** mỗi 5, 15 hoặc 30 phút khi MyNas đang chạy và kết nối NAS còn hoạt động. Bật **Khởi động cùng Windows** trong **Cài đặt** để MyNas mở ở khay hệ thống sau khi đăng nhập Windows. Tác vụ tự động cần ổ nguồn đang truy cập được và NAS đang kết nối.

Giám sát router là tùy chọn. Mật khẩu router chỉ dùng cho phiên kiểm tra tình trạng router trong lúc sao lưu; không được ghi vào hồ sơ MyNas.

## File Explorer và phạm vi VPN MyNas

VPN MyNas cấp Windows cung cấp đường mạng cho Explorer, ổ mạng, Pushd và đồng bộ. Engine dự phòng chỉ kết nối bên trong MyNas. Khi chuyển danh tính VPN cần đăng nhập lại SMB. Hai dịch vụ VPN không chạy đồng thời; MyNas tự dừng nếu Tailscale chính thức khởi động lại. Không sao chép khóa cũ hoặc tự gỡ phần mềm cũ.

## Thông tin giấy phép

Mở **Cài đặt → Thư viện và giấy phép** để đọc thông tin thành phần, Go/Tailscale và toàn văn giấy phép Qt trong cửa sổ MyNas.

## Build từ mã nguồn

Bản build tạo một EXE Windows x64 và thu thập thông tin giấy phép của Qt cùng các thư viện Go. Trình trợ giúp dùng Go **1.27.3**, Tailscale **1.104.4** và mã nguồn `go-smb2` v1.1.0 có bản vá của dự án. Cài Python 3.12 cùng các gói đã ghim trong `requirements.txt`, rồi chỉ định Go 1.27.3 theo `software/android/native/go.mod`:

```powershell
python -m pip install -r software/windows-open-nas/requirements.txt
python software/windows-open-nas/build_system_vpn.py --work build/mynas-network --build
python software/windows-open-nas/build_system_vpn.py --work build/mynas-network --installer
python software/windows-open-nas/build.py --output dist/nas-open --work build/nas-open --go "C:\path\to\go1.27.3\bin\go.exe" --network-bundle build/mynas-network/network
```

Build gọi `build_native.py` cho engine dự phòng. `build_system_vpn.py` biên dịch Tailscale mã nguồn mở v1.106.4 bằng Go 1.27.5 và đóng gói Wintun 0.14.1, giấy phép, bản vá namespace riêng. Bộ cài dịch vụ hiện cài mới hoặc kiểm tra lại cùng phiên bản; nâng cấp engine khác phiên bản cần cơ chế cập nhật riêng. `MyNas.exe --verify-package` kiểm tra đóng gói, không thay thế kiểm thử VPN/SMB thực tế.

Xem [thông tin thư viện bên thứ ba](assets/THIRD-PARTY-NOTICES.md). Giữ tệp `native-licenses.txt` được tạo cùng bản build bên cạnh gói phân phối.

Mã nguồn hiện hành nằm trong thư mục này. Mã PC cũ vẫn được giữ làm tài liệu tham khảo tại [`software/pc/khoa_nas_pc.py`](../pc/khoa_nas_pc.py); người dùng Windows chỉ cần ứng dụng MyNas nêu trên.
