import 'package:flutter/material.dart';

import 'smb_service.dart';

String backupMediaDate(Map<String, dynamic> item) {
  final taken = (item['taken'] as num? ?? 0).toInt();
  final modified = (item['modified'] as num? ?? 0).toInt();
  final stamp = taken > 0 ? taken : modified;
  if (stamp <= 0) return 'Chưa có thông tin ngày';
  final date = DateTime.fromMillisecondsSinceEpoch(stamp);
  String two(int value) => value.toString().padLeft(2, '0');
  return '${taken > 0 ? 'Chụp/quay' : 'Sửa'}: ${two(date.day)}/${two(date.month)}/${date.year} ${two(date.hour)}:${two(date.minute)}';
}

class BackupHistoryDialog extends StatelessWidget {
  const BackupHistoryDialog({
    super.key,
    required this.items,
    required this.count,
  });
  final List<Map<String, dynamic>> items;
  final int count;

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Đã sao lưu'),
    content: SizedBox(
      width: double.maxFinite,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * .5,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              count > items.length
                  ? '${items.length} mục gần nhất / $count tệp'
                  : '$count tệp đã hoàn tất',
            ),
            const SizedBox(height: 8),
            Flexible(
              child: items.isEmpty
                  ? const Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Text('Chưa có tệp hoàn tất được ghi nhận.'),
                    )
                  : ListView.builder(
                      shrinkWrap: true,
                      itemCount: items.length,
                      itemBuilder: (context, i) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(Icons.cloud_done_outlined),
                        title: Text(
                          '${items[i]['name']}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(backupMediaDate(items[i])),
                        onTap: () => showDialog<void>(
                          context: context,
                          builder: (context) => AlertDialog(
                            scrollable: true,
                            title: Text('${items[i]['name']}'),
                            content: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(backupMediaDate(items[i])),
                                const SizedBox(height: 8),
                                Text(formatBytes(items[i]['size'] as num?)),
                                const SizedBox(height: 8),
                                SelectableText('${items[i]['path']}'),
                              ],
                            ),
                            actions: [
                              TextButton(
                                onPressed: () => Navigator.pop(context),
                                child: const Text('Đóng'),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
            ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Đóng'),
      ),
    ],
  );
}
