# My Nas Windows x64 — 1.3.1

[Tải KhoaNAS-Open.exe 1.3.1 từ main](https://github.com/TranDangKhoaAutomation/Nas-For-Xiaomi-AC1200-Openwrt/raw/refs/heads/main/releases/windows-open-nas/KhoaNAS-Open.exe). Gói `latest` vẫn là bản phát hành trước trong khi hoàn tất gate kiểm chứng NAS 30 giờ.

- Một ứng dụng Qt 6 với bốn mục **Tệp tin · Sao lưu · Kết nối · Cài đặt**, kèm cửa sổ đọc giấy phép ngay trong ứng dụng.
- My Nas có Tailscale tích hợp; không cần cài ứng dụng Tailscale riêng để duyệt NAS và sao lưu bên trong My Nas. Lần đầu dùng Tailscale riêng cần người dùng đăng nhập trong trình duyệt.
- File Explorer dùng kết nối mạng của Windows. Để mở share bằng Explorer từ xa, Windows cần có LAN hoặc Tailscale Windows đang kết nối; My Nas không tạo route cho toàn hệ thống.
- Kích thước: **69,856,688 byte** · SHA-256: `7ec17e7aedf0d4f46318db75c67b35d127d0ea9f045eb07ae9c7b24548911ad5`.
- **79/79 kiểm thử Windows đạt**. Đăng nhập private tailnet và SMB end-to-end với NAS thật vẫn chưa được kiểm chứng.

[Mã nguồn và hướng dẫn sử dụng](../../software/windows-open-nas/README.md) · [Báo cáo build, cài đặt và kiểm chứng](../../reports/2026-12-08-windows-integrated/README.md).
