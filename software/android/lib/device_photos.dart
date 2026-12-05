import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import 'app_notice.dart';
import 'backup_badge.dart';
import 'backup_page.dart';
import 'smb_service.dart';

class DevicePhoto {
  DevicePhoto(Map<String, dynamic> data)
    : uri = data['uri'] as String,
      name = data['name'] as String,
      key = data['key'] as String? ?? '',
      size = (data['size'] as num? ?? 0).toInt(),
      modified = (data['modified'] as num? ?? 0).toInt(),
      taken = (data['taken'] as num? ?? 0).toInt(),
      duration = (data['duration'] as num? ?? 0).toInt(),
      video = data['video'] == true,
      target = data['target'] as String? ?? '',
      state = PhotoBackupState.parse(data['state'] as String?);
  final String uri, name, key;
  final int size, modified, taken, duration;
  final bool video;
  String target;
  PhotoBackupState state;
  DateTime get date =>
      DateTime.fromMillisecondsSinceEpoch(taken > 0 ? taken : modified);
  static final thumbnails = <String, Future<Uint8List?>>{};
  Future<Uint8List?> image({bool large = false}) => large
      ? NasService.channel.invokeMethod<Uint8List>('deviceMediaThumbnail', {
          'uri': uri,
          'large': true,
        })
      : cachedThumbnail();
  Future<Uint8List?> fetchThumbnail(String id) async {
    try {
      final bytes = await NasService.channel.invokeMethod<Uint8List>(
        'deviceMediaThumbnail',
        {'uri': uri},
      );
      if (bytes == null) thumbnails.remove(id);
      return bytes;
    } catch (_) {
      thumbnails.remove(id);
      rethrow;
    }
  }

  Future<Uint8List?> cachedThumbnail() {
    final id = '$uri:$size:$modified';
    final previous = thumbnails.remove(id);
    final future = previous ?? fetchThumbnail(id);
    thumbnails[id] = future;
    while (thumbnails.length > 160) {
      thumbnails.remove(thumbnails.keys.first);
    }
    return future;
  }
}

/// This view works offline: badges come from the same durable index the uploader uses.
class DevicePhotosPage extends StatefulWidget {
  const DevicePhotosPage({super.key});
  @override
  State<DevicePhotosPage> createState() => _DevicePhotosPageState();
}

class _DevicePhotosPageState extends State<DevicePhotosPage>
    with WidgetsBindingObserver {
  final items = <DevicePhoto>[];
  final selected = <String>{};
  final query = TextEditingController();
  Timer? timer;
  bool loading = false, polling = false, more = false, partial = false;
  int epoch = 0, ticks = 0;
  String signature = '', destination = '', filter = 'all';
  String? error;
  bool noAccess = false, backupEnabled = false;
  List<DevicePhoto> get visible => items
      .where(
        (e) =>
            e.name.toLowerCase().contains(query.text.toLowerCase()) &&
            (filter == 'all' ||
                (filter == 'saved'
                    ? e.state == PhotoBackupState.backedUp
                    : e.state == PhotoBackupState.pending ||
                          e.state == PhotoBackupState.uploading)),
      )
      .toList();
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(load(reset: true));
    timer = Timer.periodic(const Duration(seconds: 5), (_) => poll());
  }

  @override
  void dispose() {
    epoch++;
    timer?.cancel();
    query.dispose();
    DevicePhoto.thumbnails.clear();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(load(reset: true));
  }

  Future<Map<String, dynamic>> call(
    String name, [
    Map<String, dynamic>? args,
  ]) async => Map<String, dynamic>.from(
    jsonDecode(
      await NasService.channel.invokeMethod<String>(name, args) ?? '{}',
    ) as Map,
  );
  Future<void> load({bool reset = false}) async {
    if (loading) return;
    final token = ++epoch;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final last = reset || items.isEmpty ? null : items.last;
      final data = await call('deviceMediaPage', {
        'beforeModified': last?.modified ?? 0,
        'beforeId': last == null
            ? 0
            : int.tryParse(last.uri.split('/').last) ?? 0,
      });
      if (!mounted || token != epoch) return;
      final next = (data['items'] as List? ?? [])
          .map((e) => DevicePhoto(Map<String, dynamic>.from(e as Map)))
          .toList();
      setState(() {
        if (reset) {
          items.clear();
          selected.clear();
        }
        final uris = items.map((e) => e.uri).toSet();
        items.addAll(next.where((e) => !uris.contains(e.uri)));
        more = data['more'] == true;
        signature = data['signature'] as String? ?? '';
        destination = data['destination'] as String? ?? '';
        backupEnabled = data['enabled'] == true;
        final access = data['access'] as Map? ?? {};
        noAccess = access['images'] == 'none' && access['videos'] == 'none';
        partial = access['images'] != 'full' || access['videos'] != 'full';
      });
    } catch (e) {
      if (mounted && token == epoch) {
        setState(
          () => error = readableError(e, operation: UserOperation.backup),
        );
        showAppNotice(context, error!, error: true);
      }
    } finally {
      if (mounted && token == epoch) setState(() => loading = false);
    }
  }

  Future<void> poll() async {
    if (!mounted ||
        loading ||
        polling ||
        ModalRoute.of(context)?.isCurrent != true ||
        WidgetsBinding.instance.lifecycleState != AppLifecycleState.resumed) {
      return;
    }
    polling = true;
    try {
      final token = epoch;
      // Indexed lookups only, never thumbnail/file-content reads for a status refresh.
      for (var i = 0; i < items.length; i += 2000) {
        final batch = items.skip(i).take(2000).toList();
        final data = await call('deviceMediaStates', {
          'signature': signature,
          'items': [
            for (final e in batch)
              {'uri': e.uri, 'key': e.key, 'video': e.video},
          ],
        });
        if (!mounted || token != epoch) return;
        if (data['changed'] == true) {
          await load(reset: true);
          return;
        }
        final states = data['items'] as Map? ?? {};
        setState(() {
          for (final e in batch) {
            final value = states[e.uri] as Map?;
            if (value != null) {
              e.state = PhotoBackupState.parse(value['state'] as String?);
              e.target = value['target'] as String? ?? '';
            }
          }
        });
      }
      // Discover newly captured media without disturbing a long scrolled/selected view.
      if (++ticks % 3 == 0 && selected.isEmpty) {
        final data = await call('deviceMediaPage');
        if (!mounted || token != epoch) return;
        if (data['signature'] != signature) {
          await load(reset: true);
          return;
        }
        final fresh = (data['items'] as List? ?? [])
            .map((e) => DevicePhoto(Map<String, dynamic>.from(e as Map)))
            .toList();
        if (fresh.any(
          (e) => !items.any((old) => old.uri == e.uri && old.key == e.key),
        )) {
          // Reset the keyset cursor so newly inserted/edited items cannot cause a gap.
          await load(reset: true);
        }
      }
    } catch (_) {
      /* Keep the last confirmed status when a local query fails. */
    } finally {
      polling = false;
    }
  }

  Future<void> settings() async {
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => Scaffold(
          appBar: AppBar(title: const Text('Sao lưu')),
          body: const SafeArea(child: BackupPage()),
        ),
      ),
    );
    if (mounted) await load(reset: true);
  }

  Future<void> permission() async {
    try {
      await NasService.channel.invokeMethod<dynamic>('backupMediaPermission');
      if (mounted) await load(reset: true);
    } catch (e) {
      if (mounted) {
        showAppNotice(
          context,
          readableError(e, operation: UserOperation.backup),
          error: true,
        );
      }
    }
  }

  void toggle(DevicePhoto e) => setState(() {
    selected.contains(e.uri) ? selected.remove(e.uri) : selected.add(e.uri);
  });
  Future<void> open(DevicePhoto e) async {
    if (selected.isNotEmpty) {
      toggle(e);
      return;
    }
    if (e.video) {
      try {
        await NasService.channel.invokeMethod<void>('deviceMediaOpen', {
          'uri': e.uri,
          'video': true,
        });
      } catch (err) {
        if (mounted) {
          showAppNotice(
            context,
            readableError(err, operation: UserOperation.preview),
            error: true,
          );
        }
      }
    } else {
      await Navigator.push<void>(
        context,
        MaterialPageRoute(
          builder: (_) => DevicePhotoViewer(
            items: visible.where((p) => !p.video).toList(),
            initial: e,
            onBackup: settings,
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: selected.isEmpty,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop && selected.isNotEmpty) setState(selected.clear);
    },
    child: Scaffold(
      appBar: AppBar(
        title: Text(
          selected.isEmpty
              ? 'Ảnh trên điện thoại'
              : '${selected.length} đã chọn',
        ),
        leading: selected.isEmpty
            ? null
            : IconButton(
                tooltip: 'Bỏ chọn',
                onPressed: () => setState(selected.clear),
                icon: const Icon(Icons.close),
              ),
        actions: [
          IconButton(
            tooltip: 'Sao lưu',
            onPressed: settings,
            icon: const Icon(Icons.backup_outlined),
          ),
        ],
      ),
      body: Column(
        children: [
          if (loading) const LinearProgressIndicator(minHeight: 2),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: TextField(
              controller: query,
              readOnly: selected.isNotEmpty,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'Tìm trong ảnh đã tải',
              ),
            ),
          ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: [
                for (final f in [
                  ('all', 'Tất cả'),
                  ('pending', 'Chưa sao lưu'),
                  ('saved', 'Đã sao lưu'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: FilterChip(
                      label: Text(f.$2),
                      selected: filter == f.$1,
                      onSelected: selected.isNotEmpty
                          ? null
                          : (_) => setState(() => filter = f.$1),
                    ),
                  ),
              ],
            ),
          ),
          if (!backupEnabled)
            ListTile(
              dense: true,
              title: Text(
                destination.isEmpty
                    ? 'Chưa thiết lập sao lưu'
                    : 'Tự sao lưu đang tắt',
              ),
              trailing: TextButton(
                onPressed: settings,
                child: const Text('Thiết lập'),
              ),
            ),
          if (partial)
            ListTile(
              dense: true,
              title: Text(
                noAccess
                    ? 'Cho phép truy cập ảnh và video'
                    : 'Chỉ hiện ảnh và video được cấp quyền',
              ),
              trailing: TextButton(
                onPressed: permission,
                child: const Text('Cấp quyền'),
              ),
            ),
          if (error != null)
            TextButton.icon(
              onPressed: () => load(reset: true),
              icon: const Icon(Icons.refresh),
              label: const Text('Thử lại'),
            ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: () => load(reset: true),
              child: LayoutBuilder(
                builder: (_, c) {
                  final data = visible;
                  return CustomScrollView(
                    slivers: [
                      if (data.isEmpty && !loading)
                        const SliverFillRemaining(
                          hasScrollBody: false,
                          child: Center(
                            child: Text('Không có ảnh hoặc video phù hợp'),
                          ),
                        ),
                      SliverGrid(
                        gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: (c.maxWidth / 100).floor().clamp(
                            3,
                            8,
                          ),
                          mainAxisSpacing: 2,
                          crossAxisSpacing: 2,
                        ),
                        delegate: SliverChildBuilderDelegate((_, i) {
                          final e = data[i];
                          final chosen = selected.contains(e.uri);
                          return Semantics(
                            label: '${e.name}\n${e.state.label}',
                            selected: chosen,
                            button: true,
                            excludeSemantics: true,
                            onTap: () => open(e),
                            onLongPress: () => toggle(e),
                            child: InkWell(
                              onTap: () => open(e),
                              onLongPress: () => toggle(e),
                              child: Stack(
                                fit: StackFit.expand,
                                children: [
                                  FutureBuilder<Uint8List?>(
                                    future: e.image(),
                                    builder: (_, snap) => snap.hasData
                                        ? Image.memory(
                                            snap.data!,
                                            fit: BoxFit.cover,
                                            gaplessPlayback: true,
                                          )
                                        : ColoredBox(
                                            color: Theme.of(context)
                                                .colorScheme
                                                .surfaceContainerHigh,
                                            child: Icon(
                                              e.video
                                                  ? Icons.video_file_outlined
                                                  : Icons.image_outlined,
                                            ),
                                          ),
                                  ),
                                  Positioned(
                                    left: 2,
                                    right: 2,
                                    bottom: 2,
                                    child: PhotoBackupBadge(e.state),
                                  ),
                                  if (e.video && e.duration > 0)
                                    Positioned(
                                      top: 3,
                                      right: 3,
                                      child: Container(
                                        color: Colors.black54,
                                        padding: const EdgeInsets.all(2),
                                        child: Text(
                                          '${e.duration ~/ 60000}:${(e.duration ~/ 1000 % 60).toString().padLeft(2, '0')}',
                                          style: const TextStyle(
                                            color: Colors.white,
                                            fontSize: 11,
                                          ),
                                        ),
                                      ),
                                    ),
                                  if (selected.isNotEmpty)
                                    Positioned(
                                      top: 3,
                                      left: 3,
                                      child: Icon(
                                        chosen
                                            ? Icons.check_circle
                                            : Icons.circle_outlined,
                                        color: chosen
                                            ? Theme.of(context)
                                                  .colorScheme
                                                  .primary
                                            : Colors.white,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          );
                        }, childCount: data.length),
                      ),
                      if (more)
                        SliverToBoxAdapter(
                          child: Center(
                            child: TextButton(
                              onPressed: loading ? null : load,
                              child: const Text('Xem thêm'),
                            ),
                          ),
                        ),
                      const SliverToBoxAdapter(child: SizedBox(height: 24)),
                    ],
                  );
                },
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class DevicePhotoViewer extends StatefulWidget {
  const DevicePhotoViewer({
    super.key,
    required this.items,
    required this.initial,
    required this.onBackup,
  });
  final List<DevicePhoto> items;
  final DevicePhoto initial;
  final Future<void> Function() onBackup;
  @override
  State<DevicePhotoViewer> createState() => _DevicePhotoViewerState();
}

class _DevicePhotoViewerState extends State<DevicePhotoViewer> {
  late int index = widget.items.indexOf(widget.initial);
  late final controller = PageController(initialPage: index);
  final images = <String, Future<Uint8List?>>{};
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final current = widget.items[index];
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Text(current.name, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            tooltip: 'Thông tin sao lưu',
            icon: const Icon(Icons.info_outline),
            onPressed: () => showDialog<void>(
              context: context,
              builder: (_) => AlertDialog(
                title: Text(current.state.label),
                content: Text(
                  '${current.name}\n${current.target.isEmpty ? 'Bản trên điện thoại' : 'NAS: ${current.target}'}\n\nTrạng thái theo lần sao lưu đã hoàn tất của phiên bản này. Ảnh chỉnh sửa sẽ được kiểm tra như phiên bản mới.',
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
        ],
      ),
      body: PageView.builder(
        controller: controller,
        itemCount: widget.items.length,
        onPageChanged: (i) => setState(() {
          index = i;
          final keep = widget.items
              .skip((i - 1).clamp(0, widget.items.length))
              .take(3)
              .map((e) => e.uri)
              .toSet();
          images.removeWhere((key, _) => !keep.contains(key));
        }),
        itemBuilder: (_, i) {
          final e = widget.items[i];
          return InteractiveViewer(
            minScale: 1,
            maxScale: 5,
            child: Center(
              child: FutureBuilder<Uint8List?>(
                future: images.putIfAbsent(e.uri, () => e.image(large: true)),
                builder: (_, snap) => snap.hasData
                    ? Image.memory(snap.data!, fit: BoxFit.contain)
                    : snap.hasError
                    ? const Text(
                        'Chưa mở được ảnh. Kéo xuống thư viện để làm mới.',
                        style: TextStyle(color: Colors.white),
                      )
                    : const CircularProgressIndicator(),
              ),
            ),
          );
        },
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Expanded(child: PhotoBackupBadge(current.state)),
              TextButton(
                onPressed: widget.onBackup,
                child: const Text('Sao lưu'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
