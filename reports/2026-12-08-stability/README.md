# Ưu tiên độ ổn định NAS — 08/12/2026

Đã cài cơ chế phục hồi SMB có giới hạn và giữ cấu hình truyền thận trọng. **Chưa đạt ổn định toàn hệ thống:** sau lượt truyền đạt, đường NAS mất phản hồi; nhật ký lưu qua reboot xác nhận RCU stall trên CPU 3, rồi boot ID thay đổi. Sau khi truy cập lại, **DANGKHOA và BITLOCKER đều chỉ đọc do NTFS dirty**. Không ép ghi hoặc tự sửa metadata trong lượt này.

## Thay đổi đã áp dụng

- Giữ KSMBD đọc/ghi tối đa 256 KiB, transaction 1 MiB; giữ AES phần mềm và bảo vệ xác thực SMB.
- Cài `/usr/sbin/nas-service-guard`, chạy mỗi phút. Chỉ gọi init chuẩn khi procd còn ghi nhận instance SMB đã chết, dịch vụ vẫn được bật, và kiểm tra lại sau 5 giây vẫn xác nhận chết.
- Tối thiểu 5 phút giữa các lần phục hồi, tối đa 3 lần trong cửa sổ một giờ; dùng khóa chống chạy chồng. Không can thiệp khi SMB khỏe, bị người dùng Stop/disable, trạng thái không rõ, hoặc đã có native procd respawn quản lý.
- Không dùng ping Internet làm điều kiện restart. Không tự reboot router, restart Tailscale hoặc sửa/mở khóa ổ đĩa để xử lý một đường truyền chậm.
- Bộ cài nguồn đóng gói script mới, kiểm tra `flock` và bổ sung `jsonfilter`. Gói release nhị phân cũ **chưa được phát hành lại** theo thay đổi này.

Cài guard không restart SMB, Tailscale hoặc router. PID SMB trước/sau cài đều 27338. Bản sao cấu hình trước thay đổi nằm trong thư mục root-only `/root/nas-diagnostics/stability-20261208-a7e2d24f670c` trên NAS; không đưa nội dung backup vào Git.

Đã cân nhắc native respawn cho KSMBD, nhưng giữ init gốc vì mountd có vòng đời manager/worker và trạng thái kernel riêng. Dòng thử trong tệp init chưa từng được kích hoạt, đã được gỡ; init cuối cùng khớp SHA-256 `b38e70b884b2710257601388579595e8d4484a3908d5f505078e2c90d85b02bb`. Cơ chế đang hoạt động là cron guard, có độ trễ phát hiện khoảng một phút cộng bước xác nhận, không phải respawn 5 giây. [Mã procd đúng phiên bản đang dùng](https://github.com/openwrt/procd/blob/58eb263d/service/instance.c).

## Kiểm thử trước sự cố

`python -m unittest test_build test_service_guard -v`: **10 ca đạt**. Các quyết định phục hồi, Stop/disable, trạng thái không rõ, cooldown, giới hạn một giờ và lỗi khởi động đều được kiểm tra.

Trên NAS thật, dùng dịch vụ `/bin/sleep` riêng, không giết tiến trình SMB thật: **5 ca đạt** — giữ tiến trình khỏe; phục hồi tiến trình tự thoát; nhường native procd respawn; tôn trọng Stop; hủy phục hồi khi Stop trong thời gian xác nhận. Sau reboot kiểm tra không còn dịch vụ thử đăng ký.

Từ 11:20:07 đến 11:22:38 GMT+7, thử API tệp Windows qua `\\openwrt`, tệp mẫu 4 MiB, nghỉ truyền thử 60 giây rồi lặp lại. NAS còn lưu lượng nền thực tế trong khoảng nghỉ, không phải phép thử idle hoàn toàn.

| Lượt | Share | Gửi (giây) | Đọc lại (giây) | SHA-256 |
|---|---|---:|---:|---|
| Trước nghỉ | DANGKHOA | 18,0163 | 12,5614 | Khớp |
| Trước nghỉ | BITLOCKER | 5,1585 | 4,6340 | Khớp |
| Sau nghỉ | DANGKHOA | 4,9569 | 4,2736 | Khớp |
| Sau nghỉ | BITLOCKER | 5,2410 | 4,9089 | Khớp |

55/55 kiểm tra TCP 445 đạt trong cửa sổ này, mẫu thử được xóa. Thư mục 421 mục liệt kê đầu lượt 5,7224 giây, đầu lượt sau nghỉ 0,4432 giây; lặp trong cache khoảng 0,001 giây. Boot ID và PID SMB không đổi, cron guard chạy tự nhiên nhưng không có lần phục hồi SMB nào, cả hai mount RW, không thêm lỗi storage/gửi SMB trong phần log đã kiểm tra tại 11:22:38. Đây là kết quả của cửa sổ ngắn, **không phải kết quả cuối toàn phiên**.

## Sự cố phát hiện khi kiểm tra tiếp

Sau đó SSH, HTTP, SMB và các probe Tailscale mất phản hồi trong khi control plane vẫn báo NAS online. Nhật ký giữ trên router ghi:

```text
11:27:26  ksmbd: Invalid Buffer Size Requested
11:27:36  ksmbd: parse_dacl: Error -22 mapping Owner SID to uid
11:29:11  rcu: INFO: rcu_sched detected stalls on CPUs/tasks
           CPU 3: 0 ticks this GP; softirq không tiến triển
           rcu_sched kthread timer wakeup didn't happen for 6001 jiffies
           Possible timer handling issue on cpu=3
11:32:11, 11:33:11, 11:36:11: cảnh báo RCU tiếp tục
```

Khoảng 11:39, truy cập lại được và boot ID đã đổi; uptime tại 11:40:04 là 202,89 giây, tương ứng boot khoảng 11:36:41 theo đồng hồ sau đồng bộ. Log boot ban đầu có giờ cũ do chưa đồng bộ thời gian, không được dùng để suy ra router reboot lúc 11:18.

Không có lệnh reboot do lượt tối ưu này phát ra. Log hiện có xác nhận kernel không tiến triển bình thường trước khi router khởi động lại; **chưa xác định cơ chế reset cuối cùng hoặc driver/nguyên nhân gốc**. Lỗi buffer/ACL SMB xuất hiện trước stall là tương quan thời gian, chưa chứng minh KSMBD gây stall. EIP93 vẫn không được nạp; vì thế không thể quy mọi lần reset cho EIP93. Không thấy bản ghi OOM-kill, kernel panic hoặc I/O error vật lý trong phần log giữ được. Không có pstore/crashlog để kết luận sâu hơn.

[Tài liệu kernel về RCU stall](https://docs.kernel.org/RCU/stallwarn.html) liệt kê nhiều khả năng như interrupt/timer, scheduler, vòng lặp kernel và thiếu thời gian CPU. Thông báo này không đủ để chọn một driver rồi khẳng định đã sửa. Clocksource hiện chỉ có GIC; không có nút hotplug CPU/cpuidle khả dụng trong sysfs đã kiểm tra. Không áp dụng tham số kernel phỏng đoán hoặc flash firmware từ xa khi chưa có đường phục hồi tại chỗ.

Sau boot, NAS tự lên Tailscale/SMB và tự mở mapper BitLocker đúng UUID, nhưng NTFS3 từ chối RW vì dirty trên cả hai volume, rồi gắn RO. Lớp ngoài vẫn được nhận là **BitLocker**. Cơ chế bảo vệ này được giữ nguyên; chưa chạy lại phép thử ghi sau sự cố. Firewall `fw4 check` đạt. Guard không ghi nhận lần phục hồi nào vì SMB đang chạy; guard không thể sửa kernel bị stall hoặc ngăn mọi lần reboot.

Lượt kiểm tra 11:42:29–11:43:27 trên máy khách: **36/36 probe cổng 22/80/445 đạt**, liệt kê gốc cả hai share hai lần thành công. Kiểm tra NAS tiếp theo lúc 11:43:34 giữ boot ID mới, uptime 412,76 giây, không có RCU stall/I/O error mới trong dmesg; cả hai mount vẫn RO. Đây là xác nhận truy cập đọc sau boot, không phải xác nhận đã khôi phục ghi hoặc hết lỗi lâu dài. Đồng hồ hai máy lệch vài giây; JSON giữ thời điểm từ từng máy.

## Phạm vi và bước tiếp theo

Người dùng không có quyền quản trị modem và không thể đổi mạng đầu khách. Tailscale vẫn qua relay Hong Kong; đã trả lựa chọn relay về tự động. Chưa xác nhận direct hoặc tăng băng thông mới. Không tăng số luồng hay kích thước buffer trong khi lỗi nền chưa rõ.

Ưu tiên tiếp theo là kiểm tra firmware/kernel tương thích với đúng thiết bị và chuẩn bị đường phục hồi tại chỗ trước khi thay hệ thống. Sau khi xử lý nguyên nhân reboot, kiểm tra NTFS trên ổ tháo mount với bản sao dữ liệu, rồi mới bật lại ghi và thử tải dài. `ntfsfix` có phạm vi giới hạn; tự chạy nó mỗi lần boot sẽ che triệu chứng và ghi metadata lặp lại, nên không được thêm vào cron.

Để bỏ riêng guard, quản trị viên xóa đúng dòng cron chứa `/usr/sbin/nas-service-guard` bằng `crontab -e`; không cần restart NAS/Tailscale hoặc xóa cấu hình ổ. Có thể giữ script chưa chạy để chẩn đoán sau. [Bằng chứng rút gọn, không chứa khóa/mật khẩu](verification.json).
