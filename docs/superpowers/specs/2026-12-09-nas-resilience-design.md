# Phương án dự phòng và phục hồi NAS

Ngày: 9/12/2026. Trạng thái: **đề xuất để xem xét, chưa bật cơ chế phục hồi mới**.

Mục tiêu là duy trì truy cập NAS, bảo vệ dữ liệu khi có lỗi và giữ đủ dấu vết để xác định nguyên nhân. Cơ chế chạy trực tiếp trên router; máy tính và My Nas dùng để xem trạng thái, không phải điều kiện để NAS tự phục hồi.

## Những gì đã xác minh

- Router thực tế: Xiaomi Mi Router 3G, MT7621, RAM khoảng 256 MB; Samba ngoài kernel và AES phần mềm. Đợt kiểm thử 30 giờ hiện tại tiếp tục dùng nguyên cấu hình đang chạy.
- `procd` đã giữ thiết bị watchdog. Truy vấn trạng thái chỉ đọc cho kết quả `running`, timeout 30 giây, nhịp 5 giây, `magicclose=false`. Điều này xác nhận cấu hình đang hoạt động, chưa phải phép thử gây treo để xác nhận reset vật lý. [Bằng chứng đã lọc](../../../reports/2026-12-09-nas-recovery-plan/baseline.json).
- SMB đã có procd respawn và guard: xác nhận tiến trình chết hai lần cách nhau 5 giây; guard có cooldown tối thiểu 5 phút và ngân sách 3 lần/giờ cho từng loại hành động. Guard tôn trọng Stop/Disable/Pause và không dùng độ chậm DERP làm lý do khởi động dịch vụ. Ngân sách guard hiện nằm trong `/tmp`, không tồn tại qua reboot.
- Mount theo UUID, có chế độ chỉ đọc và fallback sang chỉ đọc khi gắn đọc/ghi thất bại. Không tự sửa NTFS hoặc ép tháo ổ. Trạng thái I/O và mount chỉ đọc đã được hiển thị, nhưng chưa có bộ giám sát phục hồi đầy đủ cho lỗi phát sinh lúc đang chạy.
- `kernel.panic=3`, `panic_on_oops=1`, `panic_on_rcu_stall=0`. Đang có log trên flash nội bộ, `log_size=256`; chưa có bằng chứng pstore/ramoops sẵn sàng lưu lỗi qua reset.

Watchdog giám sát việc được tiếp nhịp. Một tác vụ SMB hoặc I/O bị kẹt vẫn có thể xảy ra trong khi procd tiếp nhịp bình thường; không thể hiểu timeout 30 giây là mọi lỗi đều tự hết sau 30 giây. [Cơ chế watchdog của Linux](https://docs.kernel.org/watchdog/watchdog-api.html).

## Các phương án

| Phương án | Phạm vi | Đánh đổi |
|---|---|---|
| 1. Phục hồi dịch vụ và bảo vệ dữ liệu | Giữ watchdog/procd hiện có, bổ sung phát hiện treo, lưu sự cố và ngừng ghi khi ổ lỗi; reboot phần mềm do người quản trị quyết định | Ít thay đổi vận hành; treo một phần kernel có thể cần người can thiệp |
| 2. Phục hồi phân tầng, có giới hạn — khuyến nghị | Phương án 1, thêm bộ đếm lỗi qua reboot, chế độ khởi động an toàn và tùy chọn reboot khi nhiều kiểm tra cục bộ cùng thất bại kéo dài | Phục hồi tốt hơn khi router ở xa; phải kiểm thử kỹ để tránh reboot nhầm và gián đoạn ghi |
| 3. Dự phòng nguồn/phần cứng bổ sung | UPS cho router và HDD, đường điều khiển nguồn độc lập, router dự phòng với cấu hình khôi phục | Giải quyết thêm mất điện hoặc hỏng máy; cần thiết bị và bản sao độc lập |

Phương án 3 bổ sung cho 1 hoặc 2, không thay thế kiểm tra dữ liệu. Hiện chỉ có một router, nên khuyến nghị trước mắt là **2 với chế độ quan sát trước**, sau đó bật từng hành động đã kiểm chứng. Đây là đề xuất của người thiết kế, chưa phải lựa chọn đã được người dùng phê duyệt.

## Chính sách xử lý theo loại lỗi

| Sự cố | Kiểm tra phân biệt | Hành động dự kiến |
|---|---|---|
| Mất Internet/Tailscale hoặc DERP chậm | Tách trạng thái WAN/Tailscale khỏi tiến trình, socket và ổ cục bộ | Báo mất đường truy cập, chờ và tăng khoảng thử lại. Không suy ra router treo từ một lần ping/SSH thất bại |
| SMB thoát ngoài dự kiến | Giữ procd và guard hiện có làm chủ việc khôi phục | Khởi động lại dịch vụ theo ngân sách; ghi kết quả và dừng thử khi hết ngân sách |
| SMB còn PID nhưng không phản hồi | Kiểm tra phản hồi giao thức cục bộ; xác nhận lặp lại; đối chiếu trạng thái host và ổ | Chỉ phục hồi SMB khi host/ổ vẫn khỏe. Lỗi tài khoản, mật khẩu hoặc quyền truy cập là lỗi cấu hình, không phải lý do restart |
| USB/I/O lỗi, NTFS chuyển chỉ đọc, mapper không sẵn sàng | Đối chiếu UUID, trạng thái mount và lỗi kernel; phân biệt rút ổ với treo I/O | Đánh dấu suy giảm, chặn yêu cầu ghi mới; giữ khả năng đọc nếu còn an toàn. Không tự ép RW, sửa filesystem, format hoặc mở/đóng mapper liên tục |
| Kernel hoặc toàn router không tiến triển | Nhiều dấu hiệu cục bộ độc lập, thông tin watchdog và lỗi kernel | Reboot có kiểm soát khi còn thực hiện được; watchdog phần cứng là lớp cuối nếu không còn tiếp nhịp. Phần reboot phần mềm mới là tùy chọn, mặc định chưa bật |
| Nhiều lần khởi động lại bất thường | Bộ đếm boot bền vững, dấu kết thúc sạch và thời gian hoạt động | Vào chế độ bảo vệ: không tự gắn RW/phục vụ ghi; giữ quản trị và chẩn đoán nếu hệ thống còn hoạt động |

## Ngưỡng đề xuất và chống vòng lặp

Các số dưới đây là ngưỡng thiết kế ban đầu, cần kiểm chứng trước khi áp dụng:

- Thăm dò nhẹ mỗi 30–60 giây; mỗi đích chỉ có **một tác vụ đang chạy**. Chỉ kết luận treo sau nhiều lần thất bại liên tiếp, không xử lý theo một mẫu đơn lẻ.
- `timeout` không bảo đảm giết được tác vụ ở trạng thái `D` của kernel. Giữ PID, thời điểm bắt đầu và boot ID của tác vụ thăm dò; khi tác vụ cũ chưa thoát, không sinh thêm tác vụ và không lặp restart/tháo ổ.
- Dùng chung ngân sách cho các đường phục hồi mới để tránh nhiều guard cùng hành động. Dịch vụ giữ giới hạn thận trọng hiện có; reboot phần mềm dự kiến tối đa 1 lần/giờ và 3 lần/24 giờ.
- Ba lần boot ngắn bất thường liên tiếp là điều kiện đề xuất để vào chế độ bảo vệ. Đây là cơ chế giảm tác vụ có thể kích hoạt lỗi, không phải bảo đảm chặn được reset phần cứng khi kernel tiếp tục chết.
- Lưu bộ đếm nhỏ, quyền root, ghi nguyên tử trên flash nội bộ; không đặt trên HDD đang được giám sát. Khi đồng hồ chưa đồng bộ hoặc quay lùi, dùng đếm chuỗi lỗi bảo thủ; không xóa ngân sách chỉ vì timestamp không hợp lệ. Khi không lưu được bộ đếm, ngừng các hành động reboot phần mềm mới.
- Giữ cờ lỗi ổ bền vững theo UUID qua reboot; thay ổ khác không mang nhầm cờ/khóa của ổ cũ. Sau lỗi I/O đã xác nhận, việc cho ghi lại cần kiểm tra và quyết định rõ ràng, không chỉ dựa vào việc log của boot mới đang trống. Chặn yêu cầu ghi mới không bảo đảm dừng ngay tác vụ đã kẹt trong kernel; nếu không áp được chỉ đọc an toàn thì đưa share offline, không ép tháo mapper.
- Stop, Disable, Pause, tháo ổ có chủ ý, cập nhật cấu hình và shutdown phải có dấu bảo trì để guard không chạy ngược yêu cầu người dùng. Khóa thực thi bảo đảm chỉ một bên điều phối thay đổi tại một thời điểm.

`panic_on_rcu_stall=1` là một lựa chọn riêng để chuyển RCU stall sang panic; với `panic=3` hiện tại kernel sẽ yêu cầu reboot sau panic. Nó cũng có thể cắt ngang ghi dữ liệu. Chỉ xem xét sau khi kiểm tra loại lỗi, đánh giá báo nhầm và có phép thử được duyệt; không bật theo mặc định chỉ vì có watchdog. [Tham số kernel](https://docs.kernel.org/admin-guide/sysctl/kernel.html#panic-on-rcu-stall).

### Điều kiện cụ thể cho reboot phần mềm

Trong chính sách an toàn đề xuất, reboot tự động phải đồng thời thỏa các điều kiện sau:

1. Có dấu lỗi kernel mới thuộc đúng boot hiện tại, chẳng hạn RCU stall/oops; không dùng lại cảnh báo cũ hoặc suy luận từ việc Tailscale không tới được.
2. Ít nhất một đường cục bộ khác cũng không phản hồi: RPC `ubus` qua socket cục bộ, hoặc phản hồi giao thức SMB cục bộ. Xác nhận trên ít nhất bốn lượt cách nhau 30 giây, từ mẫu đầu đến mẫu thứ tư ít nhất 90 giây. Phản hồi từ chối đăng nhập/quyền vẫn chứng minh dịch vụ đang trả lời, không tính là treo.
3. Bộ kiểm tra ổ trả kết quả khỏe, không có cờ lỗi I/O, tác vụ `D`, mapper/mount chưa xác định hoặc tác vụ ghi chưa kết thúc. Dấu bảo trì/Stop/Disable phải vắng mặt, ngân sách còn đủ và ghi được sự kiện/ngân sách lên flash nội bộ.

Nếu không có bằng chứng kernel, lỗi giao thức trước hết đi qua nhánh phục hồi dịch vụ. Nếu ổ có lỗi, có tác vụ ghi đang kẹt hoặc không xác định được độ an toàn của ổ, đó là **điều kiện chặn reboot phần mềm tự động**: đưa share vào trạng thái bảo vệ/offline và báo cần xử lý. Reboot bình thường không hoàn thành cũng không dẫn tới việc gửi lặp lệnh cưỡng bức.

Chính sách này ưu tiên dữ liệu hơn khả năng tự cứu mọi kiểu treo một phần. Watchdog phần cứng hiện có vẫn có thể reset máy khi không được tiếp nhịp; phần mềm không bảo đảm trì hoãn được nó để flush ổ. Phục hồi mạnh hơn bằng panic-on-stall hoặc điều khiển nguồn là lựa chọn vận hành riêng, cần chốt rõ trước khi triển khai.

### Nhận dạng ổ và cờ lỗi

Ổ không hiện diện hoặc chưa đọc/đối chiếu được UUID được coi là chưa xác minh, không được tự ghi hay tự sửa. Việc ổ biến mất không xóa cờ lỗi cũ. Ổ mới có UUID khác dùng trạng thái và cấu hình riêng, không thừa hưởng khóa hoặc cờ lỗi của ổ trước; chỉ cho RW khi nhận dạng, loại filesystem, mount và cấu hình cho phép đều hợp lệ. UUID trùng hoặc thiết bị/diskseq đổi giữa thao tác là trạng thái mơ hồ, cần xác minh lại trước khi hành động.

## Nhật ký và chẩn đoán

- Giữ log sự kiện trên flash nội bộ, có xoay vòng và giới hạn tổng dung lượng. Không đặt bản ghi duy nhất trên phân vùng BitLocker hoặc HDD có thể lỗi/rút ra.
- Mỗi sự kiện lưu boot ID, uptime, thời gian UTC khi tin cậy, loại lỗi, mẫu kiểm tra, hành động, ngân sách còn lại và kết quả. Phân biệt reboot có chủ ý, boot thiếu dấu shutdown sạch và nguyên nhân reset chưa xác định; không tự gán mọi reset là mất điện hay watchdog.
- Giữ tóm tắt trước/sau reboot và một số sự cố gần nhất. Không ghi mật khẩu, khóa BitLocker, auth URL hoặc token Tailscale.
- Logread có cơ chế xoay file hiện tại sang một file `.old`; cần quản lý riêng việc giữ nhiều sự cố và hạn chế ghi flash. [Mã nguồn logread](https://github.com/openwrt/ubox/blob/master/log/logread.c).
- Pstore/ramoops chỉ là phần mở rộng nếu xác minh được kernel hỗ trợ và vùng RAM dự trữ phù hợp; không coi nó là bản ghi chắc chắn qua mất điện. [Điều kiện của ramoops](https://docs.kernel.org/admin-guide/ramoops.html).

## Sao lưu và dự phòng ngoài router

- Giữ bản sao độc lập của dữ liệu, không chỉ một bản khác trên cùng HDD. Khôi phục thử bằng tệp mẫu và kiểm tra hash.
- Tách bộ cấu hình công khai khỏi bộ khôi phục riêng có khóa BitLocker, tài khoản/quyền và thông tin cần thiết. Bộ riêng phải được mã hóa, giữ ở nơi khác và không đưa lên Git công khai.
- UPS cần cấp điện cho cả router lẫn HDD. Điều khiển nguồn từ xa cần đường điều khiển còn hoạt động khi router NAS chết; ổ cắm chỉ dùng chính Wi-Fi của NAS không đáp ứng điều đó.
- Nếu có router dự phòng, dùng firmware đúng model và giữ dữ liệu factory/calibration của từng máy. Thiết bị Tailscale dự phòng dùng danh tính riêng; không chạy đồng thời hai máy với cùng khóa node.
- Một router đơn không thể tự thay thế nguồn điện, đường Internet hoặc phần cứng đã hỏng. Đây là phần cần thiết bị hoặc hỗ trợ tại chỗ.

## Trình tự triển khai và kiểm thử sau khi chốt thiết kế

1. Hoàn tất đợt 30 giờ và kiểm tra đọc/ghi hiện tại, giữ hồ sơ nền để so sánh.
2. Bổ sung quan sát và nhật ký trước; chưa bật hành động mới. Đối chiếu mẫu mất mạng, sai mật khẩu, Stop có chủ ý, rút ổ, mount RO và tác vụ I/O không thoát.
3. Kiểm thử bộ điều phối bằng lỗi mô phỏng: cooldown/ngân sách, đồng hồ sai, reboot liên tiếp, mất điện giữa ghi ledger, flash đầy, tác vụ `D`, bảo trì và nhiều tiến trình guard chạy cùng lúc.
4. Bật phục hồi dịch vụ có giới hạn; xác nhận nhận diện đúng daemon chết, treo giao thức và lỗi ổ. So sánh log, PID và dữ liệu mẫu sau hành động.
5. Chỉ bật thêm reboot phần mềm sau khi các kiểm tra trên đạt và chính sách được chọn. Phép thử watchdog/panic thực tế cần cửa sổ bảo trì, dữ liệu đã đồng bộ, đường khôi phục sẵn sàng; không thử bằng cách cắt nguồn HDD đang ghi.
6. Hiển thị trong My Nas tình trạng bình thường/suy giảm/chế độ bảo vệ, sự cố gần nhất và hành động đã thực hiện. NAS tiếp tục tự giám sát khi PC tắt.

Điều kiện chấp nhận: mất mạng hoặc sai mật khẩu không gây restart; tác vụ thăm dò không tích lũy; ổ lỗi không bị ép ghi; ngân sách tồn tại qua reboot và dừng vòng lặp phần mềm; các lần phục hồi giữ dữ liệu mẫu, UUID, BitLocker, tài khoản và quyền; trạng thái hiển thị phân biệt rõ lỗi NAS với lỗi đường truy cập.
