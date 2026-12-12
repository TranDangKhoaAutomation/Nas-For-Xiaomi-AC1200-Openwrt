# Windows 1.6.11: đồng bộ và cache ảnh/video

Đo ngày 11/12/2026, hoàn tất kiểm thử và cài đặt ngày 12/12/2026. Bản này chỉ thay ứng dụng Windows; Android vẫn là 2.4.32. Không thay kernel, BitLocker, Samba hoặc dịch vụ mạng của router.

## Thay đổi

- Dò tối đa chín tên: thư mục có tối đa tám mục dùng kiểm tra từng đường dẫn, thư mục nhiều mục mới thử quét metadata theo lô. Thử API danh tính 128-bit; với SMB chỉ có 64-bit, kiểm chứng bằng thư mục hiện tại và một tệp thường. Dữ liệu không hợp lệ, liên kết hoặc API không hỗ trợ sẽ quay về cách kiểm tra cũ. Không giảm độ chính xác danh tính trong cache hash.
- Băm trong lúc chép để bỏ một lượt đọc nguồn lặp. Vẫn băm lại nguồn sau chép, băm tệp tạm và kiểm tra đích trước/sau. Hủy trước khi xuất bản giữ đích cũ và buộc băm lại ở lượt sau. Flush/fsync tệp tạm, giữ tên/metadata và đổi tên sau khi kiểm tra.
- Cache ảnh chỉ ở RAM: 16 MiB tổng, 8 MiB mỗi ảnh; đọc trước đúng một ảnh tiếp theo tối đa 2 MiB. Kiểm tra lại danh tính/mtime/kích thước, hủy khi điều hướng, xóa cache khi đổi phiên hoặc đóng app.
- Video/âm thanh: HTTP Range loopback riêng, bộ đệm RAM 8 MiB, đoạn 256 KiB, chuẩn bị hai đoạn kế tiếp. Một luồng đọc media trong mỗi tiến trình; tua xa hủy phần dự đoán cũ. Tạm dừng không xếp thêm đoạn dự đoán. Có giới hạn handler, timeout và hủy Win32 I/O; không giải phóng buffer còn được kernel dùng.

## Kết quả đo

| Thử nghiệm | Trước | Sau | Kiểm tra dữ liệu |
|---|---:|---:|---|
| Quét cache metadata 64 tệp nhỏ trên NAS | 7,4077 s; 67 lượt lstat | 0,6195 s; 4 lượt lstat | 64 chữ ký tệp khớp; 0 byte băm nội dung |
| Tải tệp mới 2 MiB: tổng byte đọc logic từ đường SMB | 8 MiB | 6 MiB | SHA-256 khớp |
| Cùng phép tải 2 MiB: thời gian | 4,797 s | 4,766 s | Chưa thấy tăng tốc thời gian rõ trong mẫu nhỏ |
| Mở lại ảnh đã xem | Đọc tệp lại | 0 byte payload đọc thêm | SHA-256 ảnh khớp |
| Video: đọc lại Range đầu | 786.432 byte đã đọc cả phần chuẩn bị | Giữ nguyên 786.432 byte; cache hit tăng | Byte đầu, đoạn kế và cuối khớp tệp gốc |

Quét 64 tệp chỉ đo một lượt mỗi chế độ, trên thư mục tổng hợp có dấu sở hữu. Không suy ra mọi thư mục sẽ nhanh hơn 12 lần. Mức giảm 25% ở phép tải là **byte đọc logic qua đường dẫn SMB**, không phải đo byte trên dây hoặc cam kết tăng tốc 25%; cache Windows, tải nền và relay ảnh hưởng thời gian. Upload mẫu nhỏ cũng chưa có cải thiện thời gian rõ. Những tối ưu này giảm công việc lặp và khoảng chờ, không tăng băng thông Internet.

Video thử dài 130 giây, dung lượng 6.729.087 byte. Lượt đầu lấy Range 64 KiB mất 0,14 giây trong điều kiện cache/mạng của mẫu này; không phải đo thời gian bắt đầu giải mã. Bộ đệm lúc đó có ba đoạn (786.432 byte), chưa tải cả video. Tua cuối vẫn đúng dữ liệu. Hủy phiên trả HTTP 410, cache về 0; đóng hoàn tất khoảng 0,5 giây rồi mở luồng mới được.

## An toàn và kiểm thử

216/216 kiểm thử Windows đạt trên nguồn đã đóng băng; SHA-256 của năm tệp hồ sơ/lịch/ledger thật không đổi qua bộ kiểm thử. Rà soát độc lập tập trung đạt 77/77 và không thấy lỗi chặn phát hành. Bao gồm sửa tệp trong lúc chép, xung đột, nguồn chỉ đọc, hủy trước đổi tên, retry không dùng hash cũ, danh tính tệp, malformed directory records, cache hết phiên, tua xa, đóng/mở lại và hủy I/O đang chờ.

Các phép đo live chỉ dùng tệp tổng hợp trong thư mục có dấu sở hữu. Cache media chỉ đọc; kiểm thử hash khớp và không ghi vào ảnh/video nguồn. Snapshot router trước kiểm tra gói: cả DANGKHOA và BITLOCKER `rw`, RAM khả dụng 74.660 KiB, không có dòng lỗi kernel/I/O trong bộ lọc kiểm tra. Không khởi động lại router hoặc nới chính sách ghi bền vững.

Quét theo lô là ảnh chụp metadata tại một thời điểm; tệp thay đổi sau khi đọc record có thể được nhận ở lượt sau. Các kiểm tra lúc truyền bảo vệ trước ghi đè không phù hợp. Giữ bản sao độc lập: ứng dụng không thể bảo đảm không mất dữ liệu khi ổ, nguồn điện hoặc phần cứng hỏng.

## Bằng chứng

- [Bộ kiểm thử](windows-unit-suite.json)
- [27 kiểm tra runtime và hash engine trong EXE](package-check.json)
- [Bản 1.6.11 đã cài, kết nối/mount thành công](installed-runtime.json)
- [Đo quét thư mục](bulk-directory-benchmark.json)
- [Cache ảnh và đọc trước](windows-media-cache-live-proof.json)
- [Range video, hủy phiên, đóng/mở lại](media-stream-real-NAS-proof.json)
- [So sánh đọc logic khi tải](sync-real-NAS-download-before-after.json)
- [Qt phát hết video 130 giây, kiểm tra hash và đóng luồng](qt-continuous-playback-proof.json)

[Hướng dẫn Windows](../../software/windows-open-nas/README.md) · [Số đo ổ đĩa và đường truyền](../2026-12-11-read-write-performance/README.md).

## Sửa bổ sung khi cài bản cuối ngày 12/12

Kiểm tra GUI thật phát hiện cảnh báo lỗi xuất hiện dù video vẫn chạy. Đã sửa trường hợp Qt báo trạng thái `NoError` bị rơi vào thông báo lỗi chung; lỗi mạng hoặc codec thực sự vẫn được hiển thị. Kiểm tra phát liên tục còn phát hiện timeout 1 giây dành cho header bị áp vào phản hồi video, có thể cắt luồng khi trình phát đọc chậm. Timeout header vẫn giữ, nhưng phản hồi GET/HEAD hợp lệ được truyền theo tốc độ đọc của trình phát; đóng hoặc hủy phiên vẫn chủ động ngắt socket và có thời hạn chờ.

Windows khởi động lại trong giai đoạn kiểm tra, lúc 06:26 ngày 12/12. Dịch vụ Tailscale ngoài tự chạy trong trạng thái backend Stopped, còn VPN riêng MyNas bị guard dừng để tránh hai VPN đồng thời. Người dùng xác nhận UAC để chuyển lại MyNas Network; không thay tài khoản, khóa hoặc cấu hình NAS. Vì có khởi động lại Windows, không khẳng định cùng PID dịch vụ xuyên suốt toàn bộ phiên. Sau khi khôi phục, VPN Running và SSH/SMB NAS truy cập được.

## Nghiệm thu trên bản EXE cuối

Đã cài MyNas 1.6.11, SHA-256 `e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f`, vào đường dẫn cài chính. App tự kết nối và mount lại share. Năm tệp hồ sơ, Control Center, lịch/ledger sao lưu và host giữ nguyên hash; lịch đồng bộ hai phút bật lại và đã tự quét. Trên bản ứng viên đã mở ảnh, ảnh kế tiếp, phát clip 130 giây, tua từ đoạn đầu tới 1:49 và tới 2:10, không còn cảnh báo lỗi sai; đóng trình xem thành công. Bản EXE cuối chỉ bổ sung chọn cách quét thư mục, dùng cùng mã media đã kiểm chứng. Gói cuối qua kiểm tra runtime và đối chiếu module nhúng. Đã bật lại lịch hai phút bằng GUI; một ứng dụng khác che cửa sổ sau đó nên không chụp lại được màn hình xem media trên gói cuối.

![Ảnh tổng hợp trên ứng viên cùng mã media](images/windows-1611-image-preview.jpg)

![Video tổng hợp trên ứng viên cùng mã media, không có cảnh báo lỗi](images/windows-1611-video-final.jpg)

Hai phân vùng vượt phép thử ghi 4 KiB, fsync và băm khớp sau cài. Uptime router tăng liên tục, tailscaled PID 2779 giữ nguyên; không có lỗi kernel/I/O mới trong bộ lọc. [Kiểm tra NAS sau cài](NAS-after-install.txt) · [Hồ sơ được giữ nguyên](installed-preservation.json).

Lượt quét tự động bản ứng viên trên tác vụ thật hoàn tất 8.140 tệp trong 559,9 giây, sao chép 0 byte, không lỗi hoặc xung đột. Lượt nền trước đó trên 1.6.10 khoảng 874,2 giây. Đây là hai lượt ở thời điểm khác nhau, chịu ảnh hưởng cache Windows và tải mạng, không phải phép đo A/B được kiểm soát. Bản phát hành bổ sung fastpath thư mục nhỏ sau quan sát này.

Bản nguồn cuối đo thêm hai thư mục tổng hợp: bốn tệp dùng sáu lượt lstat ở cả hai cách (0,765 so với 0,782 giây); 64 tệp giảm từ 66 xuống bốn lượt lstat (8,234 so với 0,657 giây). Chữ ký/kết quả quét khớp, không đọc nội dung để băm trong lượt đo cache. Mỗi chế độ chỉ đo một lượt. [Số đo fastpath cuối](adaptive-directory-benchmark.json) · [Lượt tự động quan sát](real-automatic-scan-observation.json).

Kiểm tra phân phối trên Windows: 67 bài đạt, 10 bài bỏ qua theo nền tảng; sáu bài kiểm tra migration Android đạt, SHA-256 của 10 asset đầu ra khớp. Một lượt chạy trình cài ban đầu trả lỗi mà chưa lưu được chi tiết subprocess; lượt chạy lại đầy đủ có log đạt 77 bài (gồm 10 bỏ qua). CI Linux sẽ xác minh thêm trước khi phát hành asset. [Kiểm tra phân phối](distribution-check.json). Tệp mẫu đã dọn sau khi đối chiếu hash; chỉ xóa thư mục sở hữu của lượt QA, không xóa dữ liệu người dùng. [Dọn dữ liệu mẫu](fixture-cleanup.txt).

Lượt tự động trên **EXE cuối** hoàn tất lúc 07:30:48 ngày 12/12/2026: 8.140 tệp, 0 byte cần truyền, 0 xung đột, 0 lỗi; thời gian theo mốc nhật ký 618 giây. Lịch hai phút tiếp tục bật. Số đo này khác lượt ứng viên 559,9 giây do thời điểm/cache/tải mạng; không dùng làm cam kết tốc độ cố định. [Bằng chứng lượt tự động cuối](installed-automatic-sync.json).
