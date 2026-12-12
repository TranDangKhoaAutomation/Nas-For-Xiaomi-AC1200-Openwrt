# MyNas 2026.12.12.1

Windows **1.6.11** tối ưu đồng bộ và cache ảnh/video. Giữ đường VPN Tailscale; không triển khai Cloudflare sau khi phép đo thực tế cho thấy chậm hơn. Android giữ nguyên **2.4.32+41**.

## Windows 1.6.11

- Quét metadata theo lô có kiểm chứng danh tính tệp; tự quay về lstat nếu không hỗ trợ hoặc không khớp. Mẫu 64 tệp NAS: 7,41 giây xuống 0,62 giây, chữ ký khớp, không đọc nội dung khi cache còn hợp lệ.
- Giảm một lượt đọc nguồn lặp khi chép. Vẫn giữ SHA-256, kiểm tra nguồn trước/sau, băm tệp tạm, fsync và kiểm tra đích trước khi xuất bản; không truyền lệnh xóa hoặc ghi đè xung đột.
- Cache ảnh RAM 16 MiB, đọc trước một ảnh tối đa 2 MiB. Video dùng bộ đệm RAM 8 MiB, từng đoạn 256 KiB và hai đoạn đọc trước; tua xa hủy đoạn thừa, đóng/ngắt phiên xóa cache.
- Sửa timeout header 1 giây làm cắt phản hồi video dài. Qt phát hết clip NAS 130 giây ở 8x, không lỗi, hash nguồn không đổi. Sửa cảnh báo NoError bị hiện nhầm; lỗi mạng/codec thực sự vẫn được báo.

**216/216 kiểm thử Windows** đạt; EXE qua **27 kiểm tra runtime** cùng đối chiếu hash engine. Bộ dựng đối chiếu 21 module nhúng với mã nguồn đóng băng. Không thay payload MyNas Network, native Go engine hay kernel/Samba/BitLocker của router.

EXE: 87,302,371 byte; SHA-256 `e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f`.

[Báo cáo đo và kiểm thử](../reports/2026-12-11-windows-sync-cache/README.md) · [Manifest 1.6.11](../releases/windows-open-nas/1.6.11/verification-1.6.11.json).

## Android 2.4.32+41 giữ nguyên

Dùng lại APK ARM64/x86_64 đã kiểm chứng và ký nâng cấp từ bản 2026.12.11.2; không dựng lại Android trong đợt này. Giữ nguồn ảnh NAS nhiều thư mục, tên và bytes ảnh gốc cùng EXIF/metadata. [QA Samsung trước](../reports/2026-12-11-samsung-metadata/README.md).

| Artifact | SHA-256 |
|---|---|
| Windows 1.6.11 MyNas.exe | `e304bb07e12538364f6d6a17bb17b2c70fd11c6bc5debeba6d4cee1a52dadd2f` |
| Android ARM64 2.4.32+41 | `e002867df00115001065ddf2176ee7aa1b720b42db09d6c31c9535daeff50ab7` |
| Android x86_64 2.4.32+41 | `5e6b5920b6a802444f3485a637068d71b5813a37a33b29aa7b147babe9fb7bd3` |

Ready.zip chứa một EXE và APK ARM64; tên tải KhoaNAS cũ giữ tương thích và trỏ cùng bytes. Bản lịch sử được giữ. Cập nhật không chứa mật khẩu, khóa BitLocker hay trạng thái Tailscale cá nhân.

[Hướng dẫn cập nhật](../docs/INSTALL.md) · [Đo Cloudflare/Tailscale](../reports/2026-12-11-cloudflare-secondary/README.md).
