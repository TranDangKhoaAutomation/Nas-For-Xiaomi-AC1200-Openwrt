import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'smb_service.dart';
import 'backup_history.dart';
import 'device_photos.dart';
import 'app_notice.dart';

String rememberedBackupPassword(
  Map<String, dynamic> saved,
  String host,
  String user,
  bool remote,
) {
  if (saved['host'] != host ||
      saved['user'] != user ||
      saved['remote'] != remote) {
    return '';
  }
  return saved['password'] as String? ?? '';
}

class BackupPage extends StatefulWidget {
  const BackupPage({
    super.key,
    this.host = '',
    this.user = '',
    this.share = '',
    this.remote = true,
  });
  final String host, user, share;
  final bool remote;
  @override
  State<BackupPage> createState() => _BackupPageState();
}

class _BackupPageState extends State<BackupPage> {
  final host = TextEditingController(),
      user = TextEditingController(),
      share = TextEditingController();
  final password = TextEditingController(),
      path = TextEditingController(text: 'Anh-sao-luu');
  List<Map<String, dynamic>> sources = [];
  Map<String, dynamic> status = {};
  int completedCount = 0;
  List<Map<String, dynamic>> completed = [];
  bool enabled = false,
      continuous = true,
      wifi = true,
      charging = false,
      images = true,
      videos = true;
  bool remote = true,
      saving = false,
      loaded = false,
      hasPassword = false,
      saved = false;
  int minutes = 60;
  int parallel = 2;
  String? error;
  String sourceMode = 'library';
  Timer? timer;
  bool dirty = false;
  void edit(VoidCallback change) => setState(() {
    dirty = true;
    change();
  });
  @override
  void initState() {
    super.initState();
    host.text = widget.host;
    user.text = widget.user;
    share.text = widget.share;
    remote = widget.remote;
    for (final c in [host, user, share, password, path]) {
      c.addListener(() {
        if (loaded && mounted) {
          setState(() => dirty = true);
        }
      });
    }
    refresh(initial: true);
    timer = Timer.periodic(const Duration(seconds: 2), (_) => refresh());
  }

  Future<void> refresh({bool initial = false}) async {
    try {
      final raw = await NasService.channel.invokeMethod<String>('backupGet');
      final data = jsonDecode(raw ?? '{}') as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        status = Map<String, dynamic>.from(data['status'] as Map? ?? {});
        final history = data['completed'] as Map? ?? {};
        completedCount = (history['count'] as num? ?? 0).toInt();
        completed = (history['items'] as List? ?? [])
            .map((v) => Map<String, dynamic>.from(v as Map))
            .toList();
        if (initial) {
          parallel = (data['parallel'] as num? ?? 2).toInt().clamp(1, 4);
          final p = Map<String, dynamic>.from(data['profile'] as Map? ?? {});
          saved = (p['id'] as String? ?? '').isNotEmpty;
          if (saved) {
            host.text = p['host'] ?? '';
            user.text = p['user'] ?? '';
            share.text = p['share'] ?? '';
            path.text = p['path'] ?? 'Anh-sao-luu';
            enabled = p['enabled'] == true;
            continuous = p['continuous'] == true;
            remote = p['remote'] != false;
            wifi = p['wifi'] != false;
            charging = p['charging'] == true;
            images = p['images'] != false;
            videos = p['videos'] != false;
            minutes = p['minutes'] as int? ?? 60;
            hasPassword = p['hasPassword'] == true;
            sources = (p['sources'] as List? ?? [])
                .map((v) => Map<String, dynamic>.from(v as Map))
                .toList();
            sourceMode = p['sourceMode'] as String? ?? 'folders';
          }
          loaded = true;
        }
      });
    } catch (_) {
      if (mounted && initial) {
        setState(() {
          loaded = true;
          error = 'Chưa đọc được thiết lập sao lưu trên thiết bị này.';
        });
        showAppNotice(context, error!, error: true);
      }
    }
  }

  Future<void> action(Future<void> Function() run) async {
    setState(() {
      saving = true;
      error = null;
    });
    try {
      await run();
      await refresh();
    } catch (e) {
      if (mounted) {
        setState(
          () => error = readableError(e, operation: UserOperation.backup),
        );
        showAppNotice(context, error!, error: true);
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Future<void> addFolder() => action(() async {
    final value = await NasService.channel.invokeMapMethod<String, dynamic>(
      'backupPickFolder',
    );
    if (value == null || !mounted) return;
    edit(() {
      if (!sources.any((v) => v['uri'] == value['uri'])) {
        sources.add(Map<String, dynamic>.from(value));
      }
    });
  });

  Future<void> save() => action(() async {
    var backupPassword = password.text;
    if (backupPassword.isEmpty && !hasPassword) {
      try {
        final raw = await const FlutterSecureStorage().read(
          key: 'connection-v2',
        );
        final remembered = jsonDecode(raw ?? '{}') as Map<String, dynamic>;
        backupPassword = rememberedBackupPassword(
          remembered,
          host.text.trim(),
          user.text.trim(),
          remote,
        );
      } catch (_) {}
    }
    await NasService.channel.invokeMethod<void>('backupSave', {
      'profile': jsonEncode({
        'host': host.text.trim(),
        'user': user.text.trim(),
        'share': share.text.trim(),
        'path': path.text.trim(),
        'password': backupPassword,
        'remote': remote,
        'enabled': enabled,
        'continuous': continuous,
        'wifi': wifi,
        'charging': charging,
        'images': images,
        'videos': videos,
        'minutes': minutes,
        'sourceMode': sourceMode,
        'sources': sourceMode == 'library' ? [] : sources,
      }),
    });
    if (mounted) {
      password.clear();
      setState(() {
        saved = true;
        hasPassword = true;
        dirty = false;
        if (sourceMode == 'library') sources = [];
      });
    }
    if (enabled && continuous) {
      await NasService.channel.invokeMethod<void>('backupContinuousStart');
    }
    if (mounted) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Đã lưu thiết lập sao lưu')));
    }
  });

  Future<void> toggleBackup(bool value) async {
    if (!saved || dirty) {
      edit(() => enabled = value);
      return;
    }
    final previous = enabled;
    setState(() => enabled = value);
    if (value) {
      await save();
    } else {
      await action(() async {
        await NasService.channel.invokeMethod<void>('backupStop');
      });
    }
    if (mounted && error != null) setState(() => enabled = previous);
  }

  Future<void> recheckAll() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Sao lưu lại từ đầu?'),
        content: const Text(
          'Kiểm tra lại toàn bộ ảnh và video còn trên điện thoại trong nguồn đã chọn. Gửi bù bản đã xóa trên NAS; giữ bản đã có và lịch sử. Không xóa ảnh gốc.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Hủy'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Kiểm tra và sao lưu lại'),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    await action(() async {
      await NasService.channel.invokeMethod<void>('backupRecheck');
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    for (final c in [host, user, share, password, path]) {
      c.dispose();
    }
    super.dispose();
  }

  Widget field(
    TextEditingController controller,
    String label, {
    bool secret = false,
    String? hint,
  }) => Padding(
    padding: const EdgeInsets.only(top: 12),
    child: TextField(
      controller: controller,
      enabled: !saving && status['running'] != true,
      obscureText: secret,
      autocorrect: false,
      enableSuggestions: !secret,
      decoration: InputDecoration(labelText: label, hintText: hint),
    ),
  );

  @override
  Widget build(BuildContext context) {
    if (!loaded) return const Center(child: CircularProgressIndicator());
    final running = status['running'] == true;
    final transfer = Map<String, dynamic>.from(
      status['transfer'] as Map? ?? {},
    );
    final mediaAccess = Map<String, dynamic>.from(
      status['mediaAccess'] as Map? ?? {},
    );
    final fullMediaAccess =
        (images || videos) &&
        (!images || mediaAccess['images'] == 'full') &&
        (!videos || mediaAccess['videos'] == 'full');
    final partialMediaAccess = mediaAccess.values.contains('partial');
    final originalLocation = mediaAccess['locationMetadata'] == 'original';
    final total = (transfer['total'] as num? ?? 0).toDouble();
    final done = (transfer['done'] as num? ?? 0).toDouble();
    Widget inset(Widget child) => Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: child,
    );
    return ListView(
      padding: const EdgeInsets.symmetric(vertical: 8),
      children: [
        ListTile(
          leading: const Icon(Icons.photo_library_outlined),
          title: const Text('Ảnh trên điện thoại'),
          subtitle: const Text('Xem trạng thái từng ảnh và video'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => Navigator.push<void>(
            context,
            MaterialPageRoute(builder: (_) => const DevicePhotosPage()),
          ),
        ),
        SwitchListTile(
          title: const Text('Tự động sao lưu'),
          subtitle: Text(
            enabled
                ? '${continuous ? 'Khi có ảnh mới' : 'Theo lịch'} · Chất lượng gốc'
                : 'Tự sao lưu đang tắt',
          ),
          value: enabled,
          onChanged: saving || running && !enabled ? null : toggleBackup,
        ),
        ListTile(
          leading: Icon(
            running ? Icons.cloud_upload_outlined : Icons.cloud_done_outlined,
          ),
          title: Text(
            status['message'] as String? ??
                'Thiết lập nguồn và NAS để bắt đầu.',
          ),
          subtitle: (status['file'] as String? ?? '').isNotEmpty
              ? Text(
                  status['file'],
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                )
              : null,
        ),
        if (running)
          inset(
            LinearProgressIndicator(
              value: total > 0 ? (done / total).clamp(0.0, 1.0) : null,
            ),
          ),
        inset(
          Wrap(
            spacing: 8,
            children: [
              FilledButton.tonalIcon(
                onPressed: saving || !saved || dirty || running
                    ? null
                    : () => action(() async {
                        await NasService.channel.invokeMethod<void>(
                          'backupRun',
                        );
                      }),
                icon: const Icon(Icons.cloud_upload_outlined),
                label: Text(
                  enabled && continuous && status['watching'] != true
                      ? 'Bật sao lưu tự động'
                      : 'Sao lưu ngay',
                ),
              ),
              if (!enabled && (running || status['queued'] == true))
                TextButton(
                  onPressed: saving
                      ? null
                      : () => action(() async {
                          await NasService.channel.invokeMethod<void>(
                            'backupStop',
                          );
                        }),
                  child: const Text('Dừng'),
                ),
            ],
          ),
        ),
        ListTile(
          leading: const Icon(Icons.restart_alt),
          title: const Text('Sao lưu lại từ đầu'),
          subtitle: const Text('Kiểm tra lại và gửi bù bản thiếu trên NAS'),
          enabled: saved && !dirty && !saving && !running,
          onTap: recheckAll,
        ),
        ListTile(
          leading: const Icon(Icons.history),
          title: const Text('Đã sao lưu'),
          subtitle: Text('$completedCount tệp đã ghi nhận'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => showDialog<void>(
            context: context,
            builder: (_) => BackupHistoryDialog(
              items: completed,
              count: completedCount,
              loadPage: (query, offset, snapshot) async {
                final raw = await NasService.channel.invokeMethod<String>(
                  'backupHistory',
                  {'query': query, 'offset': offset, 'snapshot': snapshot},
                );
                return jsonDecode(raw ?? '{}') as Map<String, dynamic>;
              },
            ),
          ),
        ),
        const Divider(height: 24),
        ListTile(
          leading: const Icon(Icons.photo_library_outlined),
          title: const Text('Nguồn sao lưu'),
          trailing: sourceMode == 'folders'
              ? IconButton(
                  tooltip: 'Thêm thư mục',
                  onPressed: saving || running || sources.length >= 16
                      ? null
                      : addFolder,
                  icon: const Icon(Icons.create_new_folder_outlined),
                )
              : null,
        ),
        inset(
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: sourceMode,
            decoration: const InputDecoration(labelText: 'Quét tự động'),
            items: const [
              DropdownMenuItem(
                value: 'library',
                child: Text('Toàn bộ ảnh và video'),
              ),
              DropdownMenuItem(
                value: 'folders',
                child: Text('Thư mục tự chọn'),
              ),
            ],
            onChanged: saving || running
                ? null
                : (v) => edit(() => sourceMode = v ?? 'library'),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Text(
            originalLocation
                ? 'Có thể đọc metadata GPS gốc.'
                : 'Chưa cấp quyền đọc GPS gốc.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
        if (!originalLocation)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: saving || running
                  ? null
                  : () => action(() async {
                      await NasService.channel.invokeMethod(
                        'backupMediaPermission',
                      );
                    }),
              icon: const Icon(Icons.location_on_outlined),
              label: const Text('Cho phép giữ vị trí GPS gốc'),
            ),
          ),
        if (sourceMode == 'library') ...[
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
            child: Text(
              fullMediaAccess
                  ? 'Đã cấp quyền toàn bộ. Tệp mới tự được thêm.'
                  : partialMediaAccess
                  ? 'Chỉ các mục được cấp quyền. Chọn cho phép tất cả để quét toàn bộ.'
                  : 'Cấp quyền một lần để tự tìm ảnh và video.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
          if (!fullMediaAccess)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: saving || running
                    ? null
                    : () => action(() async {
                        await NasService.channel.invokeMethod(
                          'backupMediaPermission',
                        );
                      }),
                icon: const Icon(Icons.perm_media_outlined),
                label: const Text('Cấp quyền ảnh và video'),
              ),
            ),
        ],
        if (sourceMode == 'folders' && sources.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Text('Thêm Camera, Screenshots hoặc thư mục bạn chọn.'),
          ),
        if (sourceMode == 'folders')
          for (final source in sources)
            ListTile(
              leading: const Icon(Icons.folder_outlined),
              title: Text(
                source['name'] as String? ?? 'Thư mục ảnh',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              trailing: IconButton(
                tooltip: 'Bỏ thư mục',
                onPressed: saving || running
                    ? null
                    : () => edit(() => sources.remove(source)),
                icon: const Icon(Icons.close),
              ),
            ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Wrap(
            spacing: 8,
            children: [
              FilterChip(
                label: const Text('Ảnh'),
                selected: images,
                onSelected: saving || running
                    ? null
                    : (v) => edit(() => images = v),
              ),
              FilterChip(
                label: const Text('Video'),
                selected: videos,
                onSelected: saving || running
                    ? null
                    : (v) => edit(() => videos = v),
              ),
            ],
          ),
        ),
        const Divider(height: 24),
        ExpansionTile(
          leading: const Icon(Icons.dns_outlined),
          initiallyExpanded: !saved,
          title: const Text('Thiết lập sao lưu'),
          subtitle: Text(
            saved
                ? '${host.text} / ${share.text}'
                : 'Nơi lưu và điều kiện sao lưu',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          children: [
            field(host, 'IP router'),
            field(share, 'Tên chia sẻ SMB', hint: 'Ví dụ: DANGKHOA'),
            field(path, 'Thư mục lưu trên NAS'),
            field(user, 'Tài khoản SMB'),
            field(
              password,
              'Mật khẩu SMB',
              secret: true,
              hint: hasPassword
                  ? 'Để trống để giữ mật khẩu đã lưu'
                  : 'Có thể dùng đăng nhập NAS đã nhớ',
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<bool>(
              isExpanded: true,
              initialValue: continuous,
              decoration: const InputDecoration(labelText: 'Chế độ sao lưu'),
              items: const [
                DropdownMenuItem(value: true, child: Text('Khi có ảnh mới')),
                DropdownMenuItem(value: false, child: Text('Theo lịch')),
              ],
              onChanged: saving || running
                  ? null
                  : (v) => edit(() => continuous = v ?? true),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Kết nối từ xa qua Tailscale'),
              value: remote,
              onChanged: saving || running
                  ? null
                  : (v) => edit(() => remote = v),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Chỉ mạng Wi-Fi không tính phí'),
              value: wifi,
              onChanged: saving || running ? null : (v) => edit(() => wifi = v),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Chỉ khi đang sạc'),
              value: charging,
              onChanged: saving || running
                  ? null
                  : (v) => edit(() => charging = v),
            ),
            if (!continuous)
              DropdownButtonFormField<int>(
                initialValue: minutes,
                decoration: const InputDecoration(
                  labelText: 'Kiểm tra ảnh mới',
                ),
                items: const [
                  DropdownMenuItem(value: 15, child: Text('Mỗi 15 phút')),
                  DropdownMenuItem(value: 60, child: Text('Mỗi giờ')),
                  DropdownMenuItem(value: 360, child: Text('Mỗi 6 giờ')),
                  DropdownMenuItem(value: 1440, child: Text('Mỗi ngày')),
                ],
                onChanged: saving || running
                    ? null
                    : (v) => edit(() => minutes = v ?? 60),
              ),
          ],
        ),
        if (!saved || dirty || saving || error != null)
          Padding(
            padding: const EdgeInsets.all(16),
            child: FilledButton(
              onPressed: saving || running ? null : save,
              child: Text(saving ? 'Đang lưu…' : 'Lưu thiết lập'),
            ),
          ),
        ListTile(
          leading: const Icon(Icons.swap_vert),
          title: const Text('Luồng truyền dữ liệu'),
          subtitle: const Text('Truyền nhiều đoạn của một tệp'),
          trailing: DropdownButton<int>(
            value: parallel,
            items: [
              for (var n = 1; n <= 4; n++)
                DropdownMenuItem(value: n, child: Text('$n luồng')),
            ],
            onChanged: saving || running
                ? null
                : (value) => action(() async {
                    if (value == null) return;
                    await NasService.channel.invokeMethod<void>(
                      'transferParallelSet',
                      {'count': value},
                    );
                    if (mounted) setState(() => parallel = value);
                  }),
          ),
        ),
        const ListTile(
          dense: true,
          leading: Icon(Icons.info_outline),
          subtitle: Text(
            'Giữ ảnh gốc trên máy; không sao lưu dữ liệu riêng của app khác. Android có thể tạm dừng chạy nền.',
          ),
        ),
      ],
    );
  }
}
