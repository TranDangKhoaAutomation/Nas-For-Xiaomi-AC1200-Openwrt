import 'dart:async';

import 'package:flutter/material.dart';

import 'smb_service.dart';
import 'app_notice.dart';

String backupMediaDate(Map<String, dynamic> item) {
  final taken = (item['taken'] as num? ?? 0).toInt();
  final modified = (item['modified'] as num? ?? 0).toInt();
  final stamp = taken > 0 ? taken : modified;
  if (stamp <= 0) return 'Chưa có thông tin ngày';
  final date = DateTime.fromMillisecondsSinceEpoch(stamp);
  String two(int value) => value.toString().padLeft(2, '0');
  return '${taken > 0 ? 'Chụp/quay' : 'Sửa'}: ${two(date.day)}/${two(date.month)}/${date.year} ${two(date.hour)}:${two(date.minute)}';
}

class BackupHistoryDialog extends StatefulWidget {
  const BackupHistoryDialog({
    super.key,
    required this.items,
    required this.count,
    this.loadPage,
  });
  final List<Map<String, dynamic>> items;
  final int count;
  final Future<Map<String, dynamic>> Function(
    String query,
    int offset,
    int snapshot,
  )?
  loadPage;

  @override
  State<BackupHistoryDialog> createState() => _BackupHistoryDialogState();
}

class _BackupHistoryDialogState extends State<BackupHistoryDialog> {
  final search = TextEditingController();
  late List<Map<String, dynamic>> items;
  late int count, total, next;
  final snapshot = DateTime.now().millisecondsSinceEpoch;
  Timer? debounce;
  int generation = 0;
  bool loading = false;
  String? error;
  @override
  void initState() {
    super.initState();
    items = [...widget.items];
    count = widget.count;
    total = widget.count;
    next = items.length < count ? items.length : -1;
  }

  @override
  void dispose() {
    debounce?.cancel();
    search.dispose();
    super.dispose();
  }

  Future<void> load({bool reset = false}) async {
    if (widget.loadPage == null) return;
    final token = ++generation;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final page = await widget.loadPage!(
        search.text,
        reset ? 0 : next,
        snapshot,
      );
      if (!mounted || token != generation) return;
      setState(() {
        if (reset) items.clear();
        final known = items.map((e) => e['id'] ?? e['path']).toSet();
        items.addAll(
          (page['items'] as List? ?? [])
              .map((e) => Map<String, dynamic>.from(e as Map))
              .where((e) => known.add(e['id'] ?? e['path'])),
        );
        count = (page['count'] as num? ?? 0).toInt();
        total = (page['total'] as num? ?? count).toInt();
        next = (page['next'] as num? ?? -1).toInt();
      });
    } catch (e) {
      if (mounted && token == generation) {
        setState(
          () => error = readableError(e, operation: UserOperation.backup),
        );
        showAppNotice(context, error!, error: true);
      }
    } finally {
      if (mounted && token == generation) setState(() => loading = false);
    }
  }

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
              search.text.isNotEmpty
                  ? '$count kết quả / $total tệp đã ghi nhận'
                  : count > items.length
                  ? '${items.length} mục gần nhất / $count tệp'
                  : '$count tệp đã hoàn tất',
            ),
            const SizedBox(height: 8),
            if (widget.loadPage != null) ...[
              TextField(
                controller: search,
                decoration: const InputDecoration(
                  labelText: 'Tìm tên hoặc đường dẫn',
                  prefixIcon: Icon(Icons.search),
                ),
                onChanged: (_) {
                  debounce?.cancel();
                  generation++;
                  debounce = Timer(
                    const Duration(milliseconds: 300),
                    () => load(reset: true),
                  );
                },
              ),
              const SizedBox(height: 8),
            ],
            if (loading) const LinearProgressIndicator(),
            if (error != null)
              TextButton(
                onPressed: () => load(reset: true),
                child: const Text('Thử tải lại lịch sử'),
              ),
            Flexible(
              child: items.isEmpty
                  ? Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Text(
                        search.text.isNotEmpty
                            ? 'Không tìm thấy tệp phù hợp.'
                            : 'Chưa có tệp hoàn tất được ghi nhận.',
                      ),
                    )
                  : ListView.builder(
                      shrinkWrap: true,
                      itemCount:
                          items.length +
                          (next >= 0 && widget.loadPage != null ? 1 : 0),
                      itemBuilder: (context, i) => i == items.length
                          ? TextButton(
                              onPressed: loading ? null : load,
                              child: const Text('Xem thêm'),
                            )
                          : ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.cloud_done_outlined),
                              title: Text(
                                '${items[i]['name'] ?? 'Mục sao lưu cũ'}',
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
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(backupMediaDate(items[i])),
                                      const SizedBox(height: 8),
                                      Text(
                                        formatBytes(items[i]['size'] as num?),
                                      ),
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
