import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'smb_service.dart';

class NasDiskList extends StatelessWidget {
  const NasDiskList({
    super.key,
    required this.disks,
    required this.busy,
    required this.onRefresh,
    required this.onLogout,
    required this.onAction,
  });
  final List<dynamic> disks;
  final bool busy;
  final Future<void> Function() onRefresh;
  final VoidCallback onLogout;
  final void Function(Map<String, dynamic>, String) onAction;

  String status(Map<String, dynamic> partition) {
    final mount = partition['mount'] as Map?;
    if (mount == null) {
      return partition['fstype'] == 'BitLocker' ? 'Đang khóa' : 'Chưa gắn';
    }
    return mount['mode'] == 'rw' ? 'Đã gắn · Đọc / ghi' : 'Đã gắn · Chỉ đọc';
  }

  void info(BuildContext context, Map<String, dynamic> partition) {
    final settings = partition['settings'] as Map? ?? {};
    final values = <String, String>{
      'Phân vùng': '${settings['name'] ?? ''}',
      'Dung lượng': formatBytes(partition['size'] as num?),
      'Hệ thống tệp': '${partition['fstype'] ?? 'Không xác định'}',
      'Trạng thái': status(partition),
      'Đường dẫn gắn': '${settings['path'] ?? '—'}',
      'UUID': '${partition['uuid'] ?? '—'}',
      'Tự động gắn': settings['enabled'] == true ? 'Đã bật' : 'Đang tắt',
      if (partition['fstype'] == 'BitLocker')
        'Khóa đã lưu trên router': partition['key_saved'] == true
            ? 'Đã lưu'
            : 'Chưa có',
    };
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        scrollable: true,
        title: const Text('Thông tin phân vùng'),
        content: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final value in values.entries)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      value.key,
                      style: Theme.of(context).textTheme.labelMedium,
                    ),
                    SelectableText(value.value.isEmpty ? '—' : value.value),
                  ],
                ),
              ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Đóng'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => RefreshIndicator(
    onRefresh: onRefresh,
    child: ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      children: [
        ListTile(
          title: const Text('Ổ đĩa trên router'),
          trailing: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                tooltip: 'Làm mới ổ đĩa',
                onPressed: busy ? null : onRefresh,
                icon: const Icon(Icons.refresh),
              ),
              IconButton(
                tooltip: 'Đăng xuất quản trị',
                onPressed: busy ? null : onLogout,
                icon: const Icon(Icons.logout),
              ),
            ],
          ),
        ),
        if (disks.isEmpty)
          const ListTile(
            leading: Icon(Icons.usb_off),
            title: Text('Chưa tìm thấy ổ dữ liệu.'),
          ),
        for (final disk in disks) ...[
          ListTile(
            leading: const Icon(Icons.storage_outlined),
            title: Text('${disk['model']}'),
            subtitle: Text(formatBytes(disk['size'] as num?)),
          ),
          if (disk['io_warning'] == true)
            ListTile(
              leading: Icon(
                Icons.warning_amber_outlined,
                color: Theme.of(context).colorScheme.error,
              ),
              title: const Text('Ổ đĩa đã báo lỗi đọc/ghi trong lần chạy này.'),
              subtitle: const Text(
                'Tạm dừng ghi dữ liệu. Kiểm tra trạng thái ổ, cáp USB và nguồn cấp trên router.',
              ),
            ),
          for (final raw in (disk['partitions'] as List? ?? []))
            Builder(
              builder: (context) {
                final p = Map<String, dynamic>.from(raw as Map);
                final settings = p['settings'] as Map? ?? {};
                final mounted = p['mount'] != null;
                final known = (p['uuid'] as String? ?? '').isNotEmpty;
                final encrypted = p['fstype'] == 'BitLocker';
                final job = p['job'] as Map? ?? {};
                final jobError = job['phase'] == 'error'
                    ? readableError(
                        PlatformException(
                          code: 'ROUTER',
                          message: '${job['result']}',
                        ),
                        operation: UserOperation.router,
                      )
                    : null;
                return ListTile(
                  leading: Icon(
                    encrypted
                        ? (mounted
                              ? Icons.lock_open_outlined
                              : Icons.lock_outline)
                        : (mounted
                              ? Icons.check_circle_outline
                              : Icons.sd_storage_outlined),
                  ),
                  title: Text('${settings['name'] ?? 'Phân vùng'}'),
                  subtitle: Text(
                    '${formatBytes(p['size'] as num?)} · ${p['fstype'] ?? 'Không xác định'}\n${known ? status(p) : 'Chưa xác định hệ thống tệp'}${jobError == null ? '' : '\n$jobError'}',
                  ),
                  isThreeLine: true,
                  onTap: () => info(context, p),
                  trailing: PopupMenuButton<String>(
                    tooltip: 'Thao tác phân vùng',
                    onSelected: (value) {
                      if (value == 'info') {
                        info(context, p);
                      } else {
                        onAction(p, value);
                      }
                    },
                    itemBuilder: (_) => [
                      const PopupMenuItem(
                        value: 'info',
                        child: Text('Thông tin'),
                      ),
                      if (known)
                        PopupMenuItem(
                          value: mounted ? 'unmount' : 'mount',
                          enabled: !busy,
                          child: Text(
                            mounted
                                ? 'Tháo gắn'
                                : encrypted
                                ? 'Mở khóa'
                                : 'Gắn',
                          ),
                        ),
                    ],
                  ),
                );
              },
            ),
          const Divider(height: 1, indent: 16, endIndent: 16),
        ],
      ],
    ),
  );
}
