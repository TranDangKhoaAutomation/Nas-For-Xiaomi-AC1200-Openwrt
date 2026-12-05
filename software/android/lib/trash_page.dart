import 'package:flutter/material.dart';

import 'app_notice.dart';
import 'smb_service.dart';

class NasTrashPage extends StatefulWidget {
  const NasTrashPage({super.key, required this.service, required this.share});
  final NasService service;
  final String share;
  @override
  State<NasTrashPage> createState() => _NasTrashPageState();
}

class _NasTrashPageState extends State<NasTrashPage> {
  final items = <Map<String, dynamic>>[];
  bool loading = false, operating = false;
  int next = 0, invalid = 0;
  String? error;
  @override
  void initState() {
    super.initState();
    load(reset: true);
  }

  Future<void> load({bool reset = false}) async {
    if (loading) return;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final page = await widget.service.trashList(offset: reset ? 0 : next);
      if (!mounted) return;
      setState(() {
        if (reset) {
          items.clear();
          invalid = 0;
        }
        items.addAll(
          (page['items'] as List? ?? []).map(
            (e) => Map<String, dynamic>.from(e as Map),
          ),
        );
        next = (page['next'] as num? ?? -1).toInt();
        invalid += (page['invalid'] as num? ?? 0).toInt();
      });
    } catch (e) {
      if (mounted) setState(() => error = readableError(e));
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> act(Map<String, dynamic> item, {bool purge = false}) async {
    if (loading) return;
    if (purge) {
      final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Xóa vĩnh viễn?'),
          content: Text(
            '${item['name']}\n\nKhông thể khôi phục sau thao tác này.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Hủy'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Xóa vĩnh viễn'),
            ),
          ],
        ),
      );
      if (yes != true || !mounted) return;
    }
    setState(() {
      loading = true;
      operating = true;
    });
    try {
      if (purge) {
        await widget.service.trashPurge('${item['id']}');
      } else {
        await widget.service.trashRestore('${item['id']}');
      }
      if (!mounted) return;
      setState(() => items.removeWhere((e) => e['id'] == item['id']));
      showAppNotice(
        context,
        purge
            ? 'Đã xóa vĩnh viễn ${item['name']}.'
            : 'Đã khôi phục ${item['name']} về vị trí cũ.',
      );
    } catch (e) {
      if (mounted) {
        showAppNotice(
          context,
          readableError(
            e,
            operation: purge ? UserOperation.purge : UserOperation.restore,
          ),
          error: true,
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          loading = false;
          operating = false;
        });
      }
    }
    if (mounted) await load(reset: true);
  }

  String date(Map<String, dynamic> item) {
    final stamp = (item['deleted'] as num? ?? 0).toInt();
    if (stamp <= 0) return '';
    return MaterialLocalizations.of(context)
        .formatFullDate(DateTime.fromMillisecondsSinceEpoch(stamp));
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !operating,
    child: Scaffold(
      appBar: AppBar(
        title: Text('Thùng rác · ${widget.share}'),
        actions: [
          IconButton(
            tooltip: 'Làm mới thùng rác',
            onPressed: loading ? null : () => load(reset: true),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          if (loading) const LinearProgressIndicator(),
          const Padding(
            padding: EdgeInsets.all(16),
            child: Text(
              'Dữ liệu vẫn chiếm dung lượng trên NAS cho đến khi bạn xóa vĩnh viễn. Ảnh trên điện thoại được giữ nguyên.',
            ),
          ),
          if (invalid > 0)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Text(
                '$invalid mục chưa đủ thông tin khôi phục; dữ liệu vẫn được giữ trên NAS.',
              ),
            ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  Text(error!),
                  TextButton(
                    onPressed: loading ? null : () => load(reset: true),
                    child: const Text('Thử lại'),
                  ),
                ],
              ),
            ),
          Expanded(
            child: items.isEmpty && !loading && error == null
                ? const Center(child: Text('Thùng rác trống'))
                : ListView.builder(
                    itemCount: items.length + (next >= 0 ? 1 : 0),
                    itemBuilder: (context, i) {
                      if (i == items.length) {
                        return TextButton(
                          onPressed: loading || error != null ? null : load,
                          child: const Text('Xem thêm'),
                        );
                      }
                      final item = items[i];
                      return ListTile(
                        leading: Icon(
                          item['directory'] == true
                              ? Icons.folder_outlined
                              : Icons.insert_drive_file_outlined,
                        ),
                        title: Text(
                          '${item['name']}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          item['purging'] == true
                              ? 'Xóa vĩnh viễn chưa hoàn tất\n${date(item)}'
                              : '${item['path']}\n${date(item)}',
                        ),
                        isThreeLine: true,
                        onTap: loading
                            ? null
                            : () => showDialog<void>(
                                context: context,
                                builder: (context) => AlertDialog(
                                  title: Text('${item['name']}'),
                                  content: SelectableText(
                                    'Vị trí cũ: ${item['path']}\nĐã chuyển vào thùng rác: ${date(item)}${item['purging'] == true ? '\n\nMột phần dữ liệu có thể đã bị xóa vĩnh viễn. Phần còn lại nằm trên NAS tại .mynas-trash/${item['id']}/data.' : ''}',
                                  ),
                                  actions: [
                                    TextButton(
                                      onPressed: () => Navigator.pop(context),
                                      child: const Text('Đóng'),
                                    ),
                                  ],
                                ),
                              ),
                        trailing: PopupMenuButton<String>(
                          tooltip: 'Thao tác thùng rác',
                          enabled: !loading,
                          onSelected: (value) =>
                              act(item, purge: value == 'purge'),
                          itemBuilder: (_) => [
                            PopupMenuItem(
                              value: 'restore',
                              enabled: item['purging'] != true,
                              child: const Text('Khôi phục'),
                            ),
                            PopupMenuItem(
                              value: 'purge',
                              child: Text(
                                item['purging'] == true
                                    ? 'Tiếp tục xóa vĩnh viễn'
                                    : 'Xóa vĩnh viễn',
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    ),
  );
}
