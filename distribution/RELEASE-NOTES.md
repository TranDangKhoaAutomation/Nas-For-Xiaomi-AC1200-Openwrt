# MyNas 2026.12.12.2

Windows **1.6.11** tối ưu đồng bộ và cache ảnh/video. Giữ đường VPN Tailscale; không triển khai Cloudflare sau khi phép đo thực tế cho thấy chậm hơn. Android **2.4.33+42** tăng tốc thumbnail Album và ưu tiên tải tệp lên.

## Windows 1.6.11

- Quét metadata theo lô có kiểm chứng danh tính tệp; tự quay về lstat nếu không hỗ trợ hoặc không khớp. Mẫu 64 tệp NAS: 7,41 giây xuống 0,62 giây, chữ ký khớp, không đọc nội dung khi cache còn hợp lệ.
- Giảm một lượt đọc nguồn lặp khi chép. Vẫn giữ SHA-256, kiểm tra nguồn trước/sau, băm tệp tạm, fsync và kiểm tra đích trước khi xuất bản; không truyền lệnh xóa hoặc ghi đè xung đột.
- Cache ảnh RAM 16 MiB, đọc trước một ảnh tối đa 2 MiB. Video dùng bộ đệm RAM 8 MiB, từng đoạn 256 KiB và hai đoạn đọc trước; tua xa hủy đoạn thừa, đóng/ngắt phiên xóa cache.
- Sửa timeout header 1 giây làm cắt phản hồi video dài. Qt phát hết clip NAS 130 giây ở 8x, không lỗi, hash nguồn không đổi. Sửa cảnh báo NoError bị hiện nhầm; lỗi mạng/codec thực sự vẫn được báo.

**216/216 kiểm thử Windows** đạt; EXE qua **27 kiểm tra runtime** cùng đối chiếu hash engine. Bộ dựng đối chiếu 21 module nhúng với mã nguồn đóng băng. Không thay payload MyNas Network, native Go engine hay kernel/Samba/BitLocker của router.

EXE: 87,302,371 byte; SHA-256 `e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f`.

[Báo cáo đo và kiểm thử](../reports/2026-12-11-windows-sync-cache/README.md) · [Manifest 1.6.11](../releases/windows-open-nas/1.6.11/verification-1.6.11.json).

## Android 2.4.33+42

- JPEG có thumbnail EXIF hợp lệ: lấy từ 128 KiB đầu; không có thì đọc phần còn lại liên tiếp, không đọc trùng đoạn đầu. Các định dạng khác giữ một lượt đọc có giới hạn.
- Cache riêng tối đa 2.048 mục/64 MiB, giải mã lưới 320 px; cache hit đi trước mạng, dọn tệp tạm/mồ côi thuộc cache sau khởi động. Không thay ảnh gốc trên NAS.
- Hai lượt đọc thumbnail đồng thời, bỏ ô đã hủy; metadata phụ theo sau ảnh xem trước. Tải lên thủ công nhường lượt thumbnail mạng mới cho upload; không tăng tải song song của router.
- Flutter 157/157, Kotlin/JVM 50/50, migration chỉ mục 6/6 và phân tích Flutter sạch. Hai APK xác minh chữ ký/versionCode, AAR và thư viện native giữ nguyên. ARM64 cài đè và xác minh hash trên Samsung; chưa đo độ trễ Album/Tailscale trên điện thoại do tác vụ khác đang điều khiển máy.

Mẫu JPEG hợp lệ được đệm 4 MiB chỉ đọc 128 KiB HTTP để lấy thumbnail nhúng (giảm 96,875% byte trong mẫu). Đây không phải phép đo tốc độ mạng hay cam kết cho mọi ảnh. Ảnh không có thumbnail vẫn cần đọc gốc lần đầu.

[Báo cáo và hướng dẫn thử](../reports/2026-12-12-android-albums/README.md) · [Manifest 2.4.33](../releases/android/verification-2.4.33.json).

| Artifact | SHA-256 |
|---|---|
| Windows 1.6.11 MyNas.exe | `e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f` |
| Android ARM64 2.4.33+42 | `1828f1945336cded928839be7155a5051b3a9bcff72717442eebe921ac4ce342` |
| Android x86_64 2.4.33+42 | `f4c4ad5ae696ffcf5912c2a6099cdb4a0b9dcbb86af2b7357f56eed784801046` |

Ready.zip chứa một EXE và APK ARM64; tên tải KhoaNAS cũ giữ tương thích và trỏ cùng bytes. Bản lịch sử được giữ. Cập nhật không chứa mật khẩu, khóa BitLocker hay trạng thái Tailscale cá nhân.

[Hướng dẫn cập nhật](../docs/INSTALL.md) · [Đo Cloudflare/Tailscale](../reports/2026-12-11-cloudflare-secondary/README.md).
