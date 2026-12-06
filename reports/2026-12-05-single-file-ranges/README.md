# My Nas 2.4.29 — truyền nhiều đoạn trong một tệp

Ngày kiểm thử: 05–06/12/2026 (GMT+7). © Trần Đăng Khoa.

**06/12:** [đã thử trên Samsung và HDD thật](follow-up-2026-12-06.md): tải lên/tải xuống khớp hash; 1 và 4 luồng có tốc độ gần nhau; bật lại sao lưu Albums, ghi nhận độ trễ ảnh mới giữa lượt lớn. BitLocker hiện chỉ đọc vì NTFS3 báo cần CHKDSK.

Một tệp có thể dùng 1–4 luồng truyền dữ liệu đồng thời. Giới hạn dùng chung giữa sao lưu và tải tệp, tránh nhân số luồng khi nhiều tệp cùng chạy. Cài đè giữ tài khoản, Tailscale, hồ sơ và chỉ mục sao lưu.

## Cách dùng

Mở **ảnh đại diện → Sao lưu**, cuộn tới **Luồng truyền dữ liệu**, chọn **1–4 luồng**. Mặc định 2. Thiết lập độc lập với tài khoản/hồ sơ sao lưu, lưu ngay và áp dụng cho lượt truyền tiếp theo. Khi dùng 4 luồng, chỉ chọn một ảnh hoặc một video cũng được chia đoạn; tệp rất nhỏ dùng ít luồng hơn.

![Cách chia một tệp](images/ranges.svg)

## Tính toàn vẹn và tiếp tục sao lưu

- Các đoạn không chồng lấn, được ghi theo đúng vị trí; kích thước đoạn tối đa 1 MiB, bộ đệm dùng chung giới hạn theo số luồng.
- Sau mỗi cửa sổ tối đa 16 MiB, đồng bộ dữ liệu trước rồi mới đồng bộ mốc xác nhận. Không coi chiều dài tệp tạm là bằng chứng nhận đủ dữ liệu.
- Sau lỗi giữa các đoạn, bỏ phần chưa xác nhận và gửi lại từ mốc bền vững. Bản ghi dở/hỏng hoặc nhận dạng nguồn thay đổi sẽ không được tin dùng. Tệp dở tuần tự từ bản cũ được tiếp nhận sau khi đồng bộ phần cũ.
- Tên đích tải lên/sao lưu chỉ xuất hiện khi các đoạn đã hoàn tất, dữ liệu đã đồng bộ và đổi tên thành công; không ghi đè tệp đã tồn tại. Hủy thu hồi các tác vụ, không để luồng mắc kẹt giữ ngân sách truyền.
- Tải xuống nhà cung cấp tài liệu không hỗ trợ ghi theo vị trí dùng đường tuần tự. Tải lên/tải xuống thủ công chưa tiếp tục sau khi đóng app; cơ chế mốc ở trên áp dụng cho sao lưu tự động.

## Kiểm thử tự động

| Nhóm | Kết quả |
|---|---|
| Go/native | 53 ca cấp cao nhất đạt, 1 ca cấu hình SMB ngoài bị bỏ qua |
| SMB dùng máy chủ thử dùng một lần | Truyền một tệp với 1/4 luồng; tải lên/tải xuống, sao lưu tiếp tệp cũ, tải vào pipe; so sánh toàn bộ byte đạt |
| Khôi phục | Thiếu đoạn giữa dù EOF đã lớn; bản ghi rách; mất trạng thái; nguồn đổi; đồng bộ trước rollback/migration: đạt |
| Bốn luồng cho một ảnh nhỏ | Tệp 512 KiB + 31 byte sử dụng bốn luồng và dữ liệu khớp |
| Giới hạn tổng | Nhiều tệp cùng chạy vẫn tuân theo mức 1–4 đã chọn |
| Flutter | 133 ca đạt; phân tích lib/test không có lỗi |
| App JVM | 32 ca đạt, 0 lỗi |
| Đóng gói / chỉ mục sao lưu | 5 ca đóng gói đạt, 9 ca Linux bỏ qua trên Windows; 5 ca nâng chỉ mục đạt |

Log: [Go](go-tests.txt), [Flutter](flutter-tests.txt), [analyzer](analyze.txt), [tổng hợp](checks.json). Một ca yêu cầu SMB cấu hình ngoài được bỏ qua; máy chủ SMB thử riêng đã được tạo để chạy các ca truyền thật. Thời gian trên loopback chỉ kiểm tra triển khai và không đại diện tốc độ NAS Xiaomi.

## Giới hạn

Mức tăng tốc phụ thuộc RTT, đường direct/relay của Tailscale, Wi-Fi, CPU router, ổ USB và SMB. Không cam kết nhanh gấp bốn. Chọn mức 1–2 khi router có dấu hiệu quá tải. Phần này áp dụng truyền tệp/sao lưu; trình phát video giữ cơ chế đọc Range và bộ đệm riêng. Kiểm thử gián đoạn được mô phỏng ở bộ truyền, không cắt điện HDD thật.

## Cài và kiểm tra Samsung

Đã cài đè **2.4.29** lên Samsung Galaxy A15, giữ tài khoản và chỉ mục 299 tệp. APK đã cài khớp SHA-256 bản phát hành: 99bb46074a10ac3a6723b0be1db43c96b17d97789c4cdcf217ab8fddaa95451f. Đã mở trang Sao lưu và kiểm tra mục **Luồng truyền dữ liệu**, các mức 1–4 và giá trị lưu 4.

![Chọn số luồng trên Samsung](images/samsung-4-lanes.png)

Ngày 05/12 đã tạm dừng đo khi người dùng tháo HDD. Ngày 06/12 đã đo lại: 1 luồng 16,391 giây, 4 luồng 16,266 giây cho cùng 8 MiB; chưa thấy tăng tốc đáng kể. [Chi tiết, ảnh và giới hạn phép đo](follow-up-2026-12-06.md). [Bằng chứng cài đặt](samsung.json).

## Bản phát hành đã xác minh

Mã nguồn đã lên `main`; tag **khoanas-2026.12.05.4** phát hành Android **2.4.29**, Windows giữ **1.1.0**. GitHub Actions thành công; 7 tài sản phát hành có digest khớp tệp checksum. Các tài sản ngoài ZIP khớp byte/hash bản đã kiểm tra cục bộ. ZIP được đối chiếu digest công bố; không tải lại toàn bộ ZIP trong lượt xác minh này. [Bằng chứng phát hành](publication.json).

- [APK cho Samsung/ARM64](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/download/khoanas-2026.12.05.4/KhoaNAS-Android.apk)
- [Bộ tải về đầy đủ](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/releases/tag/khoanas-2026.12.05.4)

Ngày 06/12 đã bật lại tự sao lưu **Albums**, giữ 4 luồng, trả thời gian tắt màn hình và dọn tệp mẫu. DANGKHOA đọc/ghi; BitLocker chỉ đọc, cần CHKDSK. [Kết quả cập nhật](follow-up-2026-12-06.md).
