# MyNas 2026.12.11.2

Windows 1.6.10 sửa tự đồng bộ tệp mới. Android 2.4.32 thêm nguồn ảnh NAS và sao lưu giữ nguyên tên cùng dữ liệu gốc; đã cài đè và kiểm tra trên Samsung.

## Windows 1.6.10 — đã dựng và cài kiểm chứng

EXE có SHA-256 `ccb35fb47c14f411d02b44e1864b5219a73fc1110f289a9b58f91c2e0d351cd2`. Bộ kiểm thử Windows đạt 165/165; kiểm tra gói đóng băng đạt 22/22. Bản này thêm tiến độ theo giai đoạn/tệp/byte và hủy đồng bộ hợp tác; cache metadata tránh đọc lại nội dung tệp không đổi, đồng thời buộc băm lại định kỳ. Kiểm thử QTimer với SMB Windows thật xác nhận tệp mới tự được gửi mà không bấm đồng bộ thủ công, còn lần quét không đổi không đọc lại byte nội dung.

EXE 1.6.10 đã được cài trên Windows và API ứng dụng báo kết nối, share đã mount. Hồ sơ Control Center, lịch sao lưu, ledger, danh sách host và hồ sơ desktop giữ nguyên SHA-256 qua cập nhật. Tiến trình MyNasNetwork tiếp tục chạy xuyên suốt. Bộ dựng đã xác nhận mã Windows và native engine hiện tại trong EXE; engine độc lập cho Windows vẫn dùng payload MyNas Network tin cậy từ 1.6.9. [Manifest kiểm chứng 1.6.10](../releases/windows-open-nas/1.6.10/verification-1.6.10.json).

## Android 2.4.32+41 — ARM64 và x86_64

Hai APK 2.4.32+41 (version code ARM64 2041, x86_64 4041) đã dựng, xác minh ABI/chữ ký cùng danh tính ký nâng cấp, cài APK ARM64 sạch cuối lên Samsung và smoke-test đạt. APK x86_64 đã qua kiểm tra build/manifest/chữ ký, chưa thử trên thiết bị x86_64. Flutter: 148/148; `flutter analyze lib test` sạch. Kotlin: 37/37 trong 11 bộ. Native AAR được dựng lại từ 96 tệp đầu vào native không đổi; quá trình dựng APK đối chiếu riêng 61 tệp đầu vào ứng dụng trước/sau.

Có thể chọn nhiều thư mục NAS làm nguồn thư viện ảnh để xem. Nguồn sao lưu là ảnh/video trên điện thoại, được thiết lập riêng. Tệp tải qua Android DocumentsUI/SAF giữ nguyên basename và bytes ảnh gốc, gồm EXIF/GPS; sidecar metadata ghi nguồn tương đối, tên, MIME, kích thước, thời gian và SHA-256. Khi cùng tên có nội dung khác, bản mới vào `MyNas-versions/<mã-nội-dung>/<basename-gốc>` để giữ tên tệp và bản cũ. JPEG/PNG thử nghiệm ở cùng và khác nguồn NAS khớp SHA. SAF provider có thể đặt mtime theo lúc lưu và bỏ qua gợi ý mtime nguồn, vì vậy không khẳng định timestamp filesystem được giữ ở mọi nơi. SMB `STATUS_PENDING` được bỏ qua kiểm chữ ký chỉ trong trường hợp async hợp lệ; chữ ký phản hồi cuối vẫn được kiểm tra. Hủy backup/đóng phiên SMB không làm crash hoặc treo app trong QA cuối. Xem [báo cáo QA Samsung](../reports/2026-12-11-samsung-metadata/README.md).

## Artifact SHA-256

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Windows 1.6.10 `MyNas.exe` | 87,174,463 | `ccb35fb47c14f411d02b44e1864b5219a73fc1110f289a9b58f91c2e0d351cd2` |
| Android 2.4.32+41 ARM64, version code 2041 | 44,876,137 | `e002867df00115001065ddf2176ee7aa1b720b42db09d6c31c9535daeff50ab7` |
| Android 2.4.32+41 x86_64, version code 4041 | 48,087,517 | `5e6b5920b6a802444f3485a637068d71b5813a37a33b29aa7b147babe9fb7bd3` |

Các bản Android dùng chứng thư nâng cấp hiện hành SHA-256 `826d488dda7a4d91e8e79b647ac08b18ea94e71f42364e280f076c9a20fe9bd1`. Gói MyNas-Ready.zip chứa một bản Windows và APK ARM64; SHA256SUMS.txt xác minh các tệp tải. Các tên tải KhoaNAS cũ trỏ tới cùng nội dung để giữ tương thích.


Bộ cài router dùng OpenWrt 25.12.6 / MT7621 / kernel 6.12.112 và giữ cấu hình đang dùng. Đợt này không thay firmware, cắt điện hoặc chuyển backend NAS. Hai phân vùng được xác nhận đọc/ghi, cùng phiên khởi động và không có cảnh báo kernel mới trong snapshot cuối.

[Hướng dẫn cài](../docs/INSTALL.md) · [Ảnh/video và sao lưu](../docs/ANDROID-BACKUP.md) · [Báo cáo có hình](../reports/2026-12-11-samsung-metadata/README.md).
