# Đọc/ghi NAS: số đo và phương án tăng tốc

Đo ngày 11/12/2026 trên router MT7621 đang dùng Samba, NTFS3 và BitLocker/AES phần mềm. Giữ nguyên dịch vụ, lịch sao lưu và tác vụ người dùng. Chỉ tạo tệp tổng hợp trong thư mục có dấu sở hữu, rồi xóa đúng các tệp đó.

## Kết quả

| Phép thử | Đọc | Ghi |
|---|---:|---:|
| Ngay trên router, DANGKHOA, 16 MiB, O_DIRECT | 32,65 MiB/s | 28,57 MiB/s |
| Ngay trên router, BITLOCKER, 16 MiB, O_DIRECT | 13,01 MiB/s | 13,22 MiB/s |
| Windows SMB từ xa, 8 MiB, một luồng | 0,905 MiB/s | 0,546 MiB/s |
| Windows SMB từ xa, 8 MiB, bốn đoạn/handle | 0,591 MiB/s | 0,600 MiB/s |

Ghi trực tiếp và ghi SMB đều kết thúc bằng fsync. USB đang ở 480 Mbit/s. Trạng thái MyNas Network trên Windows xác nhận đường tới NAS dùng DERP Hong Kong, chưa có địa chỉ trực tiếp. Tệp tải thử là dữ liệu biết trước; hai tệp tải lên được băm trực tiếp trên NAS và khớp SHA-256. Các tệp thử đã được dọn. Hai phân vùng vẫn đọc/ghi, không có cảnh báo kernel/I/O tương ứng.

Đây là các mẫu nhỏ, không phải cam kết tốc độ lâu dài hoặc số đo SMB qua LAN. Thử bốn luồng dùng nhiều handle Win32, khác cách Android dùng chung handle Go SMB. Có tải nền và một phép thử upload SSH 4 MiB xen trong giai đoạn đo, nên bảng không phải A/B cô lập; không suy ra bốn luồng luôn chậm hơn. Trong lượt này tải lên chỉ tăng khoảng 10%. Upload SSH vào /dev/null đạt 0,51 MiB/s kể cả thiết lập kết nối, cũng không qua ổ đĩa. Năm mẫu CPU trong giai đoạn truyền khoảng 19–54%, RAM khả dụng khoảng 70–72 MiB; chưa thấy cạn RAM hoặc CPU toàn máy liên tục đầy.

## Ý nghĩa

Đường truy cập từ xa hiện chậm hơn I/O cục bộ trên router nhiều lần. Chi phí BitLocker có mặt ở số đo cục bộ, nhưng không giải thích riêng mức gần 0,5–0,9 MiB/s từ xa. Đường mạng/relay và chi phí giao thức cần được ưu tiên kiểm tra trước khi đổi ổ. Tailscale mô tả direct thường có độ trễ thấp hơn và thông lượng cao hơn relay; app không thể bảo đảm ép direct khi NAT/mạng không cho phép. [Tài liệu Tailscale](https://tailscale.com/docs/reference/connection-types).

Samba hiện dùng `sync always=yes`, `strict sync=yes`, `aio read size=0`, `aio write size=0`, SMB read/write tối đa 256 KiB. `sync always=yes` buộc fsync sau từng write, đổi một phần tốc độ lấy xác nhận ghi bền vững. `strict sync=yes` giữ yêu cầu flush từ client. [Tài liệu Samba](https://www.samba.org/samba/docs/current/man-html/smb.conf.5.html#SYNCALWAYS).

## Thứ tự cải thiện phù hợp

1. **Giảm công việc lặp trong app Windows.** 1.6.10 đã cache hash cho tệp không đổi và xác nhận tự nhận tệp mới. Lượt quét đầu vẫn cần tạo cơ sở hash. Bước tiếp theo nên tái sử dụng digest của bản nguồn đã quét, đối chiếu chữ ký size/mtime/identity trước và sau, rồi băm bản tạm ở đích một lần; chỉ đọc lại toàn bộ khi phiên bản thay đổi. Cần giữ ghi tạm/đổi tên nguyên tử, xử lý xung đột, kiểm thử sửa tệp giữa lúc chép và mất kết nối. Đây là đề xuất tiếp theo, chưa có trong EXE 1.6.10.
2. **Đệm đọc trước và bộ nhớ đệm ảnh thu nhỏ.** Giúp mở ảnh/video và duyệt thư mục bớt chờ; giới hạn RAM và hủy lượt đọc thừa khi đổi video. Không làm tăng băng thông Internet.
3. **Chọn số luồng theo số đo.** Giữ giới hạn 1–4 hiện có; đo bằng chính engine app trước khi đổi mặc định. Không suy từ số luồng sang mức tăng tốc tương ứng. Tải nhiều tệp và chia đoạn trong một tệp đều phải dùng chung giới hạn.
4. **Thử AIO Samba có kiểm soát.** Bản thử có thể dùng async I/O với số worker nhỏ và đối chiếu trước/sau, giữ các tùy chọn flush hiện tại. Chỉ triển khai sau kiểm tra hash, RAM, treo/timeout và ghi đồng thời trên cả hai phân vùng. Chưa đổi cấu hình NAS trong đợt đo này.
5. **Cải thiện đường mạng là cách tác động lớn nhất tới truy cập từ xa.** Dùng LAN khi ở nhà; ở xa, thử mạng đầu cuối khác hoặc cấu hình NAT khi có quyền để Tailscale có cơ hội tạo direct. Không cần giữ máy Windows bật để NAS hoạt động. Không công khai SMB ra Internet.

Giữ hồ sơ kernel/AES phần mềm đang ổn định. Đợt này không bật lại tăng tốc EIP93, đổi backend, bỏ BitLocker hoặc nới chính sách ghi bền vững.

[Ứng dụng đã phát hành và ảnh kiểm thử Samsung](../2026-12-11-samsung-metadata/README.md) · [Bản 2026.12.11.2](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.11.2).
