import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'app_notice.dart';
import 'backup_badge.dart';
import 'file_browser.dart' show filterNasEntries;
import 'media_library.dart';
import 'media_view.dart';
import 'nas_media_sources.dart';
import 'smb_service.dart';

/// Photo-first navigation. Every tile refers to a real file on the selected NAS.
class NasPhotosHome extends StatefulWidget {
  const NasPhotosHome({
    super.key,
    required this.service,
    required this.library,
    required this.share,
    this.availableShares = const [],
    required this.rootEntries,
    required this.busy,
    required this.onManage,
    required this.onBrowse,
    required this.onOpen,
    required this.onRemove,
    required this.onDownload,
    required this.onTrash,
    this.onOpenSource,
    this.initialFolder,
    this.available,
    this.total,
    this.loadFolder,
  });
  final NasService service;
  final MediaLibrary library;
  final String share;
  final List<String> availableShares;
  final List<NasEntry> rootEntries;
  final bool busy;
  final String? initialFolder;
  final num? available, total;
  final ValueChanged<String> onManage;
  final Future<bool> Function(String) onBrowse;
  final Future<void> Function(String, NasEntry, List<NasEntry>) onOpen;
  final Future<void> Function(String, List<NasEntry>) onRemove, onDownload;
  final Future<void> Function() onTrash;
  final Future<void> Function(
    NasIndexedMedia item,
    List<NasIndexedMedia> siblings,
  )?
  onOpenSource;
  final Future<Map<String, dynamic>> Function(String)? loadFolder;
  @override
  State<NasPhotosHome> createState() => _NasPhotosHomeState();
}

class _NasPhotosHomeState extends State<NasPhotosHome> {
  static const storage = FlutterSecureStorage();
  int section = 0, generation = 0;
  bool loading = true, searching = false;
  String folder = '', kind = 'all';
  String? error;
  String? sourceNotice;
  List<NasEntry> entries = [];
  final selected = <String>{};
  final query = TextEditingController();
  Map<String, dynamic> backup = {}, status = {};
  Timer? timer;
  Timer? sourceTimer;
  Set<String> nasBacked = {};
  bool checkingNasStates = false;
  List<NasMediaSource> nasSources = const [];
  bool scanningSources = false, sourceScanTruncated = false;
  String? sourceScanError;
  int sourceScanGeneration = 0;
  int seenRefreshRequest = 0;
  Future<void> sourceScanQueue = Future.value();
  String get scope => jsonEncode([
    widget.service.connection?.host,
    widget.service.connection?.username,
    widget.service.connection?.remote,
    widget.share,
  ]);
  String get sourceKey => 'photos-source-v1:$scope';
  String child(String name) => folder.isEmpty ? name : '$folder/$name';
  bool media(NasEntry e) =>
      !e.isDirectory && (isImage(e.name) || isVideo(e.name));
  bool favorite(NasEntry e) => widget.library.contains(
    mediaIdentity(widget.service, widget.share, child(e.name), e),
  );
  List<NasEntry> get photos => sortMediaEntries(
    filterNasEntries(entries, query.text, 'all').where(
      (e) =>
          media(e) &&
          (kind != 'favorite' || favorite(e)) &&
          (kind != 'video' || isVideo(e.name)),
    ),
    MediaSort.newest,
  );
  List<NasEntry> get picked =>
      photos.where((e) => selected.contains(e.name)).toList();
  @override
  void initState() {
    super.initState();
    widget.library.addListener(changed);
    unawaited(start());
    timer = Timer.periodic(const Duration(seconds: 10), (_) => readBackup());
    sourceTimer = Timer.periodic(const Duration(minutes: 10), (_) {
      if (nasSources.isNotEmpty) unawaited(refreshNasSources());
    });
  }

  @override
  void dispose() {
    generation++;
    timer?.cancel();
    sourceTimer?.cancel();
    sourceScanGeneration++;
    query.dispose();
    widget.library.removeListener(changed);
    super.dispose();
  }

  void changed() {
    if (widget.library.nasRefreshRequest != seenRefreshRequest) {
      seenRefreshRequest = widget.library.nasRefreshRequest;
      if (nasSources.isNotEmpty) unawaited(refreshNasSources());
    }
    if (mounted) setState(() => selected.retainAll(photos.map((e) => e.name)));
  }

  Future<void> readNasStates() async {
    if (checkingNasStates) return;
    checkingNasStates = true;
    final requestedFolder = folder, requestedScope = scope;
    try {
      final found = <String>{};
      final connection = widget.service.connection;
      if (connection == null) return;
      final mediaItems = entries.where(media).toList();
      for (var i = 0; i < mediaItems.length; i += 500) {
        final raw = await NasService.channel.invokeMethod<String>(
          'backupNasStates',
          {
            'host': connection.host,
            'user': connection.username,
            'remote': connection.remote,
            'share': widget.share,
            'items': [
              for (final e in mediaItems.skip(i).take(500))
                {
                  'path': child(e.name),
                  'size': e.size,
                  'modified': e.modified.millisecondsSinceEpoch,
                },
            ],
          },
        );
        found.addAll((jsonDecode(raw ?? '[]') as List).cast<String>());
      }
      if (mounted && folder == requestedFolder && scope == requestedScope) {
        setState(() => nasBacked = found);
      }
    } catch (_) {
      if (mounted) setState(() => nasBacked = {});
    } finally {
      checkingNasStates = false;
    }
  }

  Future<void> readBackup() async {
    try {
      final raw = await NasService.channel.invokeMethod<String>('backupGet');
      final data = jsonDecode(raw ?? '{}') as Map<String, dynamic>;
      if (mounted) {
        setState(() {
          backup = Map<String, dynamic>.from(data['profile'] as Map? ?? {});
          status = Map<String, dynamic>.from(data['status'] as Map? ?? {});
        });
      }
      if (mounted) await readNasStates();
    } catch (_) {
      /* A failed status read never disables the photo library. */
    }
  }

  Future<void> start() async {
    await readBackup();
    if (!mounted) return;
    try {
      nasSources = await NasMediaSourceStore(widget.service).load();
    } catch (_) {
      nasSources = const [];
    }
    String? remembered;
    try {
      remembered = await storage.read(key: sourceKey);
    } catch (_) {}
    if (!mounted) return;
    final connection = widget.service.connection;
    final matches =
        backup['host'] == connection?.host &&
        backup['user'] == connection?.username &&
        backup['remote'] == connection?.remote &&
        backup['share'] == widget.share;
    folder =
        widget.initialFolder ??
        remembered ??
        (matches ? backup['path'] as String? ?? '' : '');
    if (folder.isNotEmpty) {
      final first = folder.replaceAll('\\', '/').split('/').first.toLowerCase();
      if (!widget.rootEntries.any(
        (e) => e.isDirectory && e.name.toLowerCase() == first,
      )) {
        folder = '';
        sourceNotice = 'Thư mục cũ không còn. Đang xem gốc NAS.';
        if (remembered != null) {
          try {
            await storage.write(key: sourceKey, value: '');
          } catch (_) {}
        }
      }
    }
    if (widget.initialFolder != null) {
      try {
        await storage.write(key: sourceKey, value: folder);
      } catch (_) {}
    }
    if (!mounted) return;
    if (folder.isEmpty) {
      setState(() {
        entries = [...widget.rootEntries];
        loading = false;
      });
      unawaited(readNasStates());
    } else {
      await load();
    }
    if (nasSources.isNotEmpty && mounted) {
      unawaited(refreshNasSources());
    }
  }

  Future<void> refreshNasSources() {
    final token = ++sourceScanGeneration;
    final operation = sourceScanQueue.then((_) => _scanNasSources(token));
    sourceScanQueue = operation.catchError((Object _) {});
    return operation;
  }

  Future<void> _scanNasSources(int token) async {
    if (!mounted || token != sourceScanGeneration || nasSources.isEmpty) return;
    setState(() {
      scanningSources = true;
      sourceScanError = null;
    });
    final sessions = <String, String>{};
    var failedStarts = 0;
    try {
      for (final shareName
          in nasSources.map((source) => source.share).toSet()) {
        if (token != sourceScanGeneration || !mounted) return;
        try {
          sessions[shareName] = await widget.service.startMediaSource(
            shareName,
          );
        } catch (_) {
          failedStarts++;
        }
      }
      final result = await NasMediaScanner().scan(
        sources: nasSources.where(
          (source) => sessions.containsKey(source.share),
        ),
        list: (shareName, path, offset) {
          final session = sessions[shareName];
          if (session == null) throw StateError('NAS source unavailable');
          return widget.service.listMediaSource(session, path, offset: offset);
        },
        isCancelled: () => !mounted || token != sourceScanGeneration,
      );
      if (!mounted || token != sourceScanGeneration) return;
      widget.library.replaceNasMedia(result.items);
      setState(() {
        sourceScanTruncated = result.truncated;
        sourceScanError = failedStarts > 0 && result.items.isEmpty
            ? 'Chưa quét được thư mục NAS đã chọn. Kết nối lại rồi thử làm mới.'
            : (failedStarts > 0 || result.skippedDirectories > 0) &&
                  result.items.isNotEmpty
            ? 'Một số thư mục chưa đọc được. Kết quả có thể chưa đầy đủ.'
            : result.skippedDirectories > 0 && result.items.isEmpty
            ? 'Chưa đọc được các thư mục NAS đã chọn.'
            : null;
      });
    } catch (_) {
      if (mounted && token == sourceScanGeneration) {
        setState(
          () => sourceScanError =
              'Chưa làm mới được ảnh từ NAS đã chọn. Thử lại sau.',
        );
      }
    } finally {
      for (final session in sessions.values) {
        try {
          await widget.service.stopMediaSource(session);
        } catch (_) {}
      }
      if (mounted && token == sourceScanGeneration) {
        setState(() => scanningSources = false);
      }
    }
  }

  Future<void> manageNasSources() async {
    if (widget.busy || widget.availableShares.isEmpty) return;
    final selected = await showDialog<List<NasMediaSource>>(
      context: context,
      builder: (context) => _NasMediaSourceDialog(
        service: widget.service,
        shares: widget.availableShares,
        initial: nasSources,
      ),
    );
    if (selected == null || !mounted) return;
    try {
      await NasMediaSourceStore(widget.service).save(selected);
      if (!mounted) return;
      setState(() {
        nasSources = selected;
        sourceScanTruncated = false;
      });
      if (selected.isEmpty) {
        sourceScanGeneration++;
        widget.library.replaceNasMedia(const []);
      } else {
        await refreshNasSources();
      }
    } catch (error) {
      if (mounted) showAppNotice(context, readableError(error), error: true);
    }
  }

  Future<void> load() async {
    final token = ++generation;
    final requestedScope = scope;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final data =
          await (widget.loadFolder?.call(folder) ??
              widget.service.list(folder));
      if (!mounted || token != generation || requestedScope != scope) {
        return;
      }
      setState(() {
        entries = (data['entries'] as List? ?? [])
            .map((e) => NasEntry.fromJson(Map<String, dynamic>.from(e as Map)))
            .toList();
        selected.retainAll(photos.map((e) => e.name));
      });
      unawaited(readNasStates());
    } catch (e) {
      if (mounted && token == generation) {
        setState(() => error = readableError(e, operation: UserOperation.list));
      }
    } finally {
      if (mounted && token == generation) setState(() => loading = false);
    }
  }

  void choose(int value) {
    if (widget.busy) return;
    setState(() {
      section = value;
      searching = false;
      query.clear();
      selected.clear();
      kind = 'all';
    });
  }

  void filter(String value) {
    setState(() {
      section = 0;
      kind = value;
      searching = false;
      query.clear();
      selected.clear();
    });
  }

  void toggle(NasEntry e) {
    if (!widget.busy) {
      setState(() {
        if (!selected.add(e.name)) selected.remove(e.name);
      });
    }
  }

  Future<void> batch(bool remove) async {
    final items = [...picked];
    if (items.isEmpty || widget.busy) return;
    if (remove) {
      await widget.onRemove(folder, items);
      if (mounted) {
        setState(selected.clear);
        await load();
      }
    } else {
      await widget.onDownload(folder, items);
    }
  }

  Future<void> star() async {
    try {
      await widget.library.toggleAll(
        picked.map(
          (e) => mediaIdentity(widget.service, widget.share, child(e.name), e),
        ),
      );
    } catch (e) {
      if (mounted) showAppNotice(context, readableError(e), error: true);
    }
  }

  void back() {
    if (widget.busy) return;
    setState(() {
      if (selected.isNotEmpty) {
        selected.clear();
      } else if (searching) {
        searching = false;
        query.clear();
      } else {
        section = 0;
        kind = 'all';
      }
    });
  }

  String day(DateTime date) {
    final now = DateTime.now();
    final d = DateTime(date.year, date.month, date.day);
    if (d == DateTime(now.year, now.month, now.day)) return 'Hôm nay';
    if (d ==
        DateTime(
          now.year,
          now.month,
          now.day,
        ).subtract(const Duration(days: 1))) {
      return 'Hôm qua';
    }
    return MaterialLocalizations.of(context).formatMediumDate(d);
  }

  String get backupLabel => status['running'] == true
      ? 'Đang sao lưu'
      : backup['enabled'] == true
      ? 'Tự sao lưu bật'
      : 'Sao lưu đang tắt';
  Future<void> account() => showDialog<void>(
    context: context,
    builder: (dialog) => Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(28)),
      child: SingleChildScrollView(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                children: [
                  IconButton(
                    onPressed: () => Navigator.pop(dialog),
                    tooltip: 'Đóng',
                    icon: const Icon(Icons.close),
                  ),
                  const Expanded(
                    child: Center(
                      child: Text('My Nas', style: TextStyle(fontSize: 22)),
                    ),
                  ),
                  const SizedBox(width: 48),
                ],
              ),
              const SizedBox(height: 12),
              CircleAvatar(
                radius: 28,
                backgroundImage: const AssetImage('assets/github-avatar.png'),
              ),
              const SizedBox(height: 12),
              Text(
                widget.service.connection?.username ?? '',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              Text(
                widget.service.connection?.host ?? '',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 12),
              for (final item in [
                (
                  Icons.photo_library_outlined,
                  'Ảnh trên điện thoại',
                  'devicePhotos',
                ),
                (Icons.link, 'Kết nối NAS', 'connection'),
                (Icons.cloud_upload_outlined, 'Sao lưu', 'backup'),
                (Icons.storage_outlined, 'Quản lý ổ đĩa', 'disks'),
                (Icons.help_outline, 'Trợ giúp', 'help'),
              ])
                ListTile(
                  leading: Icon(item.$1),
                  title: Text(item.$2),
                  onTap: () {
                    Navigator.pop(dialog);
                    widget.onManage(item.$3);
                  },
                ),
              const Divider(),
              const Padding(
                padding: EdgeInsets.all(8),
                child: Text('© Trần Đăng Khoa', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  Widget thumbnail(NasEntry e) => NasPreview(
    service: widget.service,
    entry: e,
    path: child(e.name),
    large: true,
  );
  Future<void> openTile(NasEntry e) async {
    if (widget.busy) return;
    if (selected.isNotEmpty) {
      toggle(e);
      return;
    }
    await widget.onOpen(folder, e, photos);
    if (mounted) await load();
  }

  Widget tile(NasEntry e) {
    final checked = selected.contains(e.name);
    final selecting = selected.isNotEmpty;
    return Semantics(
      label:
          '${e.name}\n${nasBacked.contains(child(e.name)) ? 'Đã sao lưu' : 'Trên NAS'}',
      selected: checked,
      button: true,
      enabled: !widget.busy,
      excludeSemantics: true,
      onTap: widget.busy ? null : () => openTile(e),
      onLongPress: widget.busy ? null : () => toggle(e),
      child: Tooltip(
        message: e.name,
        child: InkWell(
          onLongPress: widget.busy ? null : () => toggle(e),
          onTap: widget.busy ? null : () => openTile(e),
          child: Stack(
            fit: StackFit.expand,
            children: [
              AnimatedPadding(
                duration: const Duration(milliseconds: 140),
                padding: EdgeInsets.all(checked ? 8 : 0),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(checked ? 18 : 0),
                  child: ColoredBox(
                    color: Theme.of(context)
                        .colorScheme
                        .surfaceContainerHighest,
                    child: thumbnail(e),
                  ),
                ),
              ),
              if (!selecting)
                Positioned(
                  top: 3,
                  right: 3,
                  child: PhotoBackupBadge(
                    nasBacked.contains(child(e.name))
                        ? PhotoBackupState.backedUp
                        : PhotoBackupState.onNas,
                    compact: true,
                  ),
                ),
              if (selecting)
                Positioned(
                  top: 3,
                  left: 3,
                  child: Icon(
                    checked ? Icons.check_circle : Icons.circle_outlined,
                    color: checked
                        ? Theme.of(context).colorScheme.primary
                        : Colors.white,
                    size: 24,
                    shadows: const [
                      Shadow(blurRadius: 3, color: Colors.black54),
                    ],
                  ),
                ),
              if (!selecting && favorite(e))
                const Positioned(
                  left: 5,
                  bottom: 5,
                  child: Icon(
                    Icons.star,
                    color: Colors.white,
                    size: 16,
                    shadows: [Shadow(blurRadius: 3, color: Colors.black54)],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget timeline() {
    final data = photos;
    if (error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(error!, textAlign: TextAlign.center),
              TextButton(onPressed: load, child: const Text('Thử lại')),
              TextButton(
                onPressed: () => widget.onBrowse(''),
                child: const Text('Chọn thư mục khác'),
              ),
            ],
          ),
        ),
      );
    }
    if (loading && entries.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (data.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                kind == 'favorite'
                    ? Icons.star_border
                    : Icons.photo_library_outlined,
                size: 56,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
              const SizedBox(height: 16),
              Text(
                query.text.isNotEmpty
                    ? 'Không tìm thấy ảnh hoặc video'
                    : kind == 'favorite'
                    ? 'Chưa có mục yêu thích'
                    : 'Thư mục này chưa có ảnh hoặc video',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 8),
              TextButton(
                onPressed: () => widget.onBrowse(folder),
                child: const Text('Chọn thư mục trên NAS'),
              ),
            ],
          ),
        ),
      );
    }
    final groups = <DateTime, List<NasEntry>>{};
    for (final e in data) {
      final d = e.modified.toLocal();
      (groups[DateTime(d.year, d.month, d.day)] ??= []).add(e);
    }
    return RefreshIndicator(
      onRefresh: load,
      child: CustomScrollView(
        key: PageStorageKey('photos:$scope:$folder:$kind'),
        slivers: [
          if (!searching && kind == 'all')
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.only(top: 4, bottom: 12),
                child: SizedBox(
                  height: 196,
                  child: ListView(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    children: [
                      moment('Gần đây', data.first, () => filter('all')),
                      if (data.any((e) => isVideo(e.name)))
                        moment(
                          'Video',
                          data.firstWhere((e) => isVideo(e.name)),
                          () => filter('video'),
                        ),
                      if (data.any(favorite))
                        moment(
                          'Yêu thích',
                          data.firstWhere(favorite),
                          () => filter('favorite'),
                        ),
                    ],
                  ),
                ),
              ),
            ),
          for (final group in groups.entries) ...[
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 14, 8, 10),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            day(group.key),
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          Text(
                            'Ngày sửa',
                            style: Theme.of(context).textTheme.labelSmall
                                ?.copyWith(
                                  color: Theme.of(context)
                                      .colorScheme
                                      .onSurfaceVariant,
                                ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: 'Chọn ngày ${day(group.key)}',
                      onPressed: widget.busy
                          ? null
                          : () => setState(() {
                              final all = group.value.every(
                                (e) => selected.contains(e.name),
                              );
                              for (final e in group.value) {
                                if (all) {
                                  selected.remove(e.name);
                                } else {
                                  selected.add(e.name);
                                }
                              }
                            }),
                      icon: Icon(
                        group.value.every((e) => selected.contains(e.name))
                            ? Icons.check_circle
                            : Icons.check_circle_outline,
                        size: 20,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            SliverLayoutBuilder(
              builder: (context, c) => SliverGrid(
                gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: (c.crossAxisExtent / 90).floor().clamp(3, 8),
                  mainAxisSpacing: 2,
                  crossAxisSpacing: 2,
                ),
                delegate: SliverChildBuilderDelegate(
                  (_, i) => tile(group.value[i]),
                  childCount: group.value.length,
                ),
              ),
            ),
          ],
          const SliverToBoxAdapter(child: SizedBox(height: 120)),
        ],
      ),
    );
  }

  Widget moment(String title, NasEntry e, VoidCallback onTap) => Padding(
    padding: const EdgeInsets.only(right: 8),
    child: SizedBox(
      width: 154,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(22),
        child: InkWell(
          onTap: widget.busy ? null : onTap,
          child: Stack(
            fit: StackFit.expand,
            children: [
              thumbnail(e),
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Colors.transparent, Colors.black54],
                  ),
                ),
              ),
              Positioned(
                left: 12,
                right: 8,
                bottom: 12,
                child: Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w600,
                    fontSize: 18,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  Widget collectionCard(IconData icon, String title, VoidCallback onTap) =>
      InkWell(
        onTap: widget.busy ? null : onTap,
        borderRadius: BorderRadius.circular(24),
        child: Container(
          width: 124,
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surfaceContainerHigh,
            borderRadius: BorderRadius.circular(24),
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              CircleAvatar(
                radius: 33,
                backgroundColor: Theme.of(context).colorScheme.surface,
                child: Icon(
                  icon,
                  size: 28,
                  color: Theme.of(context).colorScheme.onSurface,
                ),
              ),
              const SizedBox(height: 14),
              Text(
                title,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleSmall,
              ),
            ],
          ),
        ),
      );
  Widget collections() {
    final directories = widget.rootEntries
        .where((e) => e.isDirectory && !e.name.startsWith('.'))
        .toList();
    final textScale = MediaQuery.textScalerOf(context).scale(1.0);
    return ListView(
      padding: const EdgeInsets.only(bottom: 120),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(24, 16, 24, 20),
          child: Text('Đã ghim', style: Theme.of(context).textTheme.titleLarge),
        ),
        SizedBox(
          height: 160.0 + (textScale - 1.0).clamp(0.0, 3.0) * 64.0,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            children: [
              collectionCard(
                Icons.star_border,
                'Yêu thích',
                () => filter('favorite'),
              ),
              const SizedBox(width: 6),
              collectionCard(
                Icons.video_library_outlined,
                'Video',
                () => filter('video'),
              ),
              const SizedBox(width: 6),
              collectionCard(Icons.delete_outline, 'Thùng rác', () async {
                await widget.onTrash();
                if (mounted) await load();
              }),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(24, 8, 16, 8),
          child: Text(
            'Ảnh trên NAS',
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ),
        ListTile(
          leading: const Icon(Icons.photo_library_outlined),
          title: Text(
            nasSources.isEmpty
                ? 'Chọn ổ hoặc thư mục NAS'
                : 'Nguồn NAS (${nasSources.length})',
          ),
          subtitle: Text(
            sourceScanError ??
                (scanningSources
                    ? 'Đang tìm ảnh trong thư mục đã chọn…'
                    : sourceScanTruncated
                    ? '${widget.library.nasMedia.length} mục · đã chạm giới hạn quét'
                    : '${widget.library.nasMedia.length} ảnh và video'),
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
          trailing: IconButton(
            tooltip: 'Chọn ổ hoặc thư mục NAS',
            onPressed: widget.busy ? null : manageNasSources,
            icon: const Icon(Icons.tune),
          ),
          onTap: widget.busy || nasSources.isEmpty
              ? manageNasSources
              : openNasCollection,
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(24, 26, 16, 12),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  'Trên NAS',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              TextButton(
                onPressed: () => widget.onBrowse(''),
                child: const Text('Xem tất cả'),
              ),
            ],
          ),
        ),
        ListTile(
          leading: const Icon(Icons.photo_library_outlined),
          title: const Text('Thư viện ảnh'),
          subtitle: Text(
            '${widget.share}/${folder.isEmpty ? '' : folder}',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => widget.onBrowse(folder),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: LayoutBuilder(
            builder: (context, c) => GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: directories.length,
              gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: c.maxWidth > 650 ? 4 : 2,
                childAspectRatio: .95,
                crossAxisSpacing: 8,
                mainAxisSpacing: 8,
              ),
              itemBuilder: (_, i) {
                final e = directories[i];
                return InkWell(
                  onTap: widget.busy ? null : () => widget.onBrowse(e.name),
                  borderRadius: BorderRadius.circular(24),
                  child: Container(
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.surfaceContainerHigh,
                      borderRadius: BorderRadius.circular(24),
                    ),
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      children: [
                        Expanded(
                          child: Center(
                            child: Icon(
                              Icons.folder_outlined,
                              size: 64,
                              color: Theme.of(context).colorScheme.primary,
                            ),
                          ),
                        ),
                        Text(
                          e.name,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 6),
                      ],
                    ),
                  ),
                );
              },
            ),
          ),
        ),
        const SizedBox(height: 16),
        ListTile(
          leading: const Icon(Icons.photo_library_outlined),
          title: const Text('Ảnh trên điện thoại'),
          subtitle: const Text('Đã sao lưu và đang chờ'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => widget.onManage('devicePhotos'),
        ),
        ListTile(
          leading: const Icon(Icons.cloud_upload_outlined),
          title: const Text('Sao lưu điện thoại'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => widget.onManage('backup'),
        ),
        ListTile(
          leading: const Icon(Icons.storage_outlined),
          title: const Text('Ổ đĩa và BitLocker'),
          trailing: const Icon(Icons.chevron_right),
          onTap: () => widget.onManage('disks'),
        ),
      ],
    );
  }

  void openNasCollection() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => NasSourceCollectionPage(
          service: widget.service,
          sources: nasSources,
          library: widget.library,
          loading: scanningSources,
          truncated: sourceScanTruncated,
          error: sourceScanError,
          refresh: refreshNasSources,
          onOpen: widget.onOpenSource,
        ),
      ),
    );
  }

  Widget create() => ListView(
    padding: const EdgeInsets.fromLTRB(24, 24, 24, 120),
    children: [
      Text('Tạo', style: Theme.of(context).textTheme.headlineLarge),
      const SizedBox(height: 8),
      const Text('Thêm ảnh và sắp xếp dữ liệu trên NAS.'),
      const SizedBox(height: 24),
      for (final item in [
        (
          Icons.upload_outlined,
          'Tải lên NAS',
          'Chọn tệp từ điện thoại',
          'upload',
        ),
        (
          Icons.create_new_folder_outlined,
          'Tạo thư mục',
          'Sắp xếp ảnh và tài liệu',
          'folder',
        ),
        (Icons.crop_rotate, 'Chỉnh sửa ảnh', 'Mở ảnh để cắt và xoay', 'photos'),
        (
          Icons.add_to_photos_outlined,
          'Sao lưu tự động',
          'Gửi ảnh và video mới từ điện thoại',
          'backup',
        ),
      ])
        Card.filled(
          margin: const EdgeInsets.only(bottom: 12),
          child: ListTile(
            contentPadding: const EdgeInsets.all(18),
            leading: Icon(item.$1, size: 28),
            title: Text(item.$2),
            subtitle: Text(item.$3),
            onTap: widget.busy
                ? null
                : () async {
                    if (item.$4 == 'photos') {
                      choose(0);
                    } else if (item.$4 == 'upload' || item.$4 == 'folder') {
                      final manage = widget.onManage;
                      final reached = await widget.onBrowse(folder);
                      if (reached) manage(item.$4);
                    } else {
                      widget.onManage(item.$4);
                    }
                  },
          ),
        ),
    ],
  );
  Widget selectionBar() => SafeArea(
    top: false,
    child: Container(
      padding: const EdgeInsets.fromLTRB(12, 16, 12, 16),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHigh,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceEvenly,
        children: [
          action(Icons.download_outlined, 'Tải xuống', () => batch(false)),
          action(
            Icons.star_border,
            picked.every(favorite) ? 'Bỏ yêu thích' : 'Yêu thích',
            star,
          ),
          action(Icons.delete_outline, 'Xóa', () => batch(true)),
        ],
      ),
    ),
  );
  Widget action(IconData icon, String label, VoidCallback tap) => Flexible(
    child: TextButton(
      onPressed: widget.busy ? null : tap,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 28),
          const SizedBox(height: 8),
          Text(label, textAlign: TextAlign.center),
        ],
      ),
    ),
  );
  @override
  Widget build(BuildContext context) {
    final selecting = selected.isNotEmpty;
    return PopScope(
      canPop: section == 0 && !searching && !selecting,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) back();
      },
      child: Scaffold(
        extendBody: true,
        backgroundColor: Theme.of(context).colorScheme.surface,
        appBar: AppBar(
          automaticallyImplyLeading: false,
          backgroundColor: Theme.of(context).colorScheme.surface,
          title: selecting
              ? Align(
                  alignment: Alignment.centerLeft,
                  child: FilledButton.tonalIcon(
                    onPressed: widget.busy
                        ? null
                        : () => setState(selected.clear),
                    icon: const Icon(Icons.close),
                    label: Text('${selected.length}'),
                  ),
                )
              : searching
              ? TextField(
                  controller: query,
                  autofocus: true,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(
                    hintText: 'Tìm ảnh, video hoặc ngày',
                    border: InputBorder.none,
                  ),
                )
              : InkWell(
                  onTap: () => widget.onManage('backup'),
                  borderRadius: BorderRadius.circular(30),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          status['running'] == true
                              ? Icons.cloud_upload_outlined
                              : Icons.cloud_done_outlined,
                          size: 22,
                        ),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(
                            backupLabel,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.titleSmall,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
          leading: searching
              ? IconButton(
                  tooltip: 'Quay lại',
                  onPressed: back,
                  icon: const Icon(Icons.arrow_back),
                )
              : null,
          actions: selecting
              ? []
              : [
                  if (!searching)
                    IconButton(
                      tooltip: 'Ảnh trên điện thoại',
                      onPressed: () => widget.onManage('devicePhotos'),
                      icon: const Icon(Icons.photo_library_outlined),
                    ),
                  if (!searching)
                    IconButton(
                      tooltip: 'Tạo',
                      onPressed: () => choose(2),
                      icon: const Icon(Icons.add),
                    ),
                  IconButton(
                    tooltip: 'Tài khoản và cài đặt',
                    onPressed: account,
                    icon: const CircleAvatar(
                      radius: 18,
                      backgroundImage: AssetImage('assets/github-avatar.png'),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
        ),
        body: Column(
          children: [
            if (loading || widget.busy)
              const LinearProgressIndicator(minHeight: 2),
            if (sourceNotice != null)
              Padding(
                padding: const EdgeInsets.only(left: 16),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        sourceNotice!,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                    IconButton(
                      tooltip: 'Chọn thư mục',
                      onPressed: () => widget.onBrowse(''),
                      icon: const Icon(Icons.folder_open),
                    ),
                    IconButton(
                      tooltip: 'Ẩn thông báo',
                      onPressed: () => setState(() => sourceNotice = null),
                      icon: const Icon(Icons.close),
                    ),
                  ],
                ),
              ),
            if (kind != 'all' && !searching)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        kind == 'favorite' ? 'Yêu thích' : 'Video',
                        style: Theme.of(context).textTheme.headlineSmall,
                      ),
                    ),
                    IconButton(
                      tooltip: 'Xem tất cả ảnh',
                      onPressed: () => filter('all'),
                      icon: const Icon(Icons.close),
                    ),
                  ],
                ),
              ),
            Expanded(
              child: searching || section == 0
                  ? timeline()
                  : section == 1
                  ? collections()
                  : create(),
            ),
          ],
        ),
        bottomNavigationBar: selecting
            ? selectionBar()
            : searching
            ? null
            : PhotosNavigation(
                selected: section,
                onSelected: choose,
                onSearch: () => setState(() {
                  searching = true;
                  section = 0;
                  kind = 'all';
                }),
              ),
      ),
    );
  }
}

class PhotosNavigation extends StatelessWidget {
  const PhotosNavigation({
    super.key,
    required this.selected,
    required this.onSelected,
    required this.onSearch,
  });
  final int selected;
  final ValueChanged<int> onSelected;
  final VoidCallback onSearch;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: Row(
          children: [
            Expanded(
              child: Material(
                color: c.surfaceContainerHigh,
                elevation: 3,
                shadowColor: Colors.black26,
                shape: const StadiumBorder(),
                child: Padding(
                  padding: const EdgeInsets.all(6),
                  child: Row(
                    children: [
                      for (final item in [
                        (Icons.photo_outlined, 'Ảnh'),
                        (Icons.collections_bookmark_outlined, 'Bộ sưu tập'),
                        (Icons.add, 'Tạo'),
                      ].asMap().entries)
                        Expanded(
                          flex: item.key == 1 ? 5 : 3,
                          child: Semantics(
                            selected: selected == item.key,
                            button: true,
                            label: item.value.$2,
                            child: InkWell(
                              onTap: () => onSelected(item.key),
                              customBorder: const StadiumBorder(),
                              child: AnimatedContainer(
                                duration: const Duration(milliseconds: 150),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                  vertical: 14,
                                ),
                                decoration: ShapeDecoration(
                                  shape: const StadiumBorder(),
                                  color: selected == item.key
                                      ? c.secondaryContainer
                                      : Colors.transparent,
                                ),
                                child: Row(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    if (selected == item.key) ...[
                                      Icon(
                                        item.value.$1,
                                        size: 20,
                                        color: c.onSecondaryContainer,
                                      ),
                                      const SizedBox(width: 6),
                                    ],
                                    Flexible(
                                      child: Text(
                                        item.value.$2,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                          fontWeight: FontWeight.w600,
                                          color: selected == item.key
                                              ? c.onSecondaryContainer
                                              : c.onSurface,
                                        ),
                                      ),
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
            ),
            const SizedBox(width: 10),
            Material(
              elevation: 3,
              color: c.surfaceContainerHigh,
              shape: const CircleBorder(),
              child: IconButton(
                tooltip: 'Tìm kiếm',
                onPressed: onSearch,
                icon: const Icon(Icons.search, size: 27),
                padding: const EdgeInsets.all(16),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _NasMediaSourceDialog extends StatefulWidget {
  const _NasMediaSourceDialog({
    required this.service,
    required this.shares,
    required this.initial,
  });

  final NasService service;
  final List<String> shares;
  final List<NasMediaSource> initial;

  @override
  State<_NasMediaSourceDialog> createState() => _NasMediaSourceDialogState();
}

class _NasMediaSourceDialogState extends State<_NasMediaSourceDialog> {
  late final List<NasMediaSource> sources = [...widget.initial];
  bool adding = false;

  Future<void> add() async {
    if (adding || sources.length >= NasMediaSourceStore.maxSources) return;
    final share = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Chọn ổ NAS'),
        content: SizedBox(
          width: 360,
          height: 360,
          child: ListView(
            children: [
              for (final item in widget.shares)
                ListTile(
                  leading: const Icon(Icons.storage_outlined),
                  title: Text(
                    item,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  onTap: () => Navigator.pop(context, item),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Hủy'),
          ),
        ],
      ),
    );
    if (share == null || !mounted) return;
    setState(() => adding = true);
    try {
      final path = await showDialog<String>(
        context: context,
        builder: (context) =>
            _NasSourceFolderDialog(service: widget.service, share: share),
      );
      if (path == null || !mounted) return;
      final source = NasMediaSource(share: share, path: path);
      if (sources.any((item) => item.id == source.id)) return;
      if (sources.any(
        (item) =>
            item.share == share &&
            (item.path.isEmpty || source.path.startsWith('${item.path}/')),
      )) {
        return;
      }
      sources.removeWhere(
        (item) =>
            item.share == share &&
            source.path.isNotEmpty &&
            item.path.startsWith('${source.path}/'),
      );
      setState(() => sources.add(source));
    } catch (error) {
      if (mounted) {
        showAppNotice(context, readableError(error), error: true);
      }
    } finally {
      if (mounted) setState(() => adding = false);
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Nguồn ảnh trên NAS'),
    content: SizedBox(
      width: 420,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Flexible(
            child: sources.isEmpty
                ? const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: Text('Chọn ổ hoặc thư mục chứa ảnh và video.'),
                  )
                : ListView.builder(
                    shrinkWrap: true,
                    itemCount: sources.length,
                    itemBuilder: (context, index) {
                      final source = sources[index];
                      return ListTile(
                        leading: const Icon(Icons.folder_outlined),
                        title: Text(
                          source.label,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        trailing: IconButton(
                          tooltip: 'Bỏ nguồn',
                          onPressed: adding
                              ? null
                              : () => setState(() => sources.removeAt(index)),
                          icon: const Icon(Icons.remove_circle_outline),
                        ),
                      );
                    },
                  ),
          ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed:
                  adding ||
                      sources.length >= NasMediaSourceStore.maxSources ||
                      widget.shares.isEmpty
                  ? null
                  : add,
              icon: adding
                  ? const SizedBox.square(
                      dimension: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.add),
              label: const Text('Thêm thư mục NAS'),
            ),
          ),
          Text(
            'Tìm ảnh mới tự động trong các thư mục đã chọn.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Hủy'),
      ),
      FilledButton(
        onPressed: adding ? null : () => Navigator.pop(context, [...sources]),
        child: const Text('Lưu'),
      ),
    ],
  );
}

class _NasSourceFolderDialog extends StatefulWidget {
  const _NasSourceFolderDialog({required this.service, required this.share});

  final NasService service;
  final String share;

  @override
  State<_NasSourceFolderDialog> createState() => _NasSourceFolderDialogState();
}

class _NasSourceFolderDialogState extends State<_NasSourceFolderDialog> {
  String? sessionId, error;
  String path = '';
  bool loading = true, truncated = false;
  int? nextOffset;
  List<NasEntry> entries = const [];

  @override
  void initState() {
    super.initState();
    unawaited(open());
  }

  Future<void> open() async {
    try {
      final token = await widget.service.startMediaSource(widget.share);
      if (!mounted) {
        unawaited(widget.service.stopMediaSource(token));
        return;
      }
      sessionId = token;
      await load();
    } catch (e) {
      if (mounted) setState(() => error = readableError(e));
    }
  }

  Future<void> load({String? next, bool more = false}) async {
    final token = sessionId;
    if (token == null) return;
    final requested = next ?? path;
    final offset = more ? nextOffset ?? 0 : 0;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final result = await widget.service.listMediaSource(
        token,
        requested,
        offset: offset,
      );
      if (!mounted || token != sessionId) return;
      setState(() {
        path = requested;
        final page = (result['entries'] as List<NasEntry>)
            .where(
              (entry) =>
                  entry.isDirectory &&
                  !entry.name.startsWith('.') &&
                  isSafeNasEntryName(entry.name),
            )
            .toList(growable: false);
        entries = more ? [...entries, ...page] : page;
        nextOffset = (result['nextOffset'] as num?)?.toInt();
        truncated = nextOffset != null;
      });
    } catch (e) {
      if (mounted) setState(() => error = readableError(e));
    } finally {
      if (mounted && token == sessionId) setState(() => loading = false);
    }
  }

  @override
  void dispose() {
    final token = sessionId;
    if (token != null) unawaited(widget.service.stopMediaSource(token));
    super.dispose();
  }

  String parent() {
    final parts = path.split('/')..removeLast();
    return parts.join('/');
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.share, maxLines: 1, overflow: TextOverflow.ellipsis),
    content: SizedBox(
      width: 420,
      height: 440,
      child: Column(
        children: [
          Row(
            children: [
              IconButton(
                tooltip: 'Thư mục cha',
                onPressed: loading || path.isEmpty
                    ? null
                    : () => load(next: parent()),
                icon: const Icon(Icons.arrow_upward),
              ),
              Expanded(
                child: Text(
                  path.isEmpty ? widget.share : '${widget.share}/$path',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          if (truncated)
            TextButton.icon(
              onPressed: loading ? null : () => load(more: true),
              icon: const Icon(Icons.expand_more),
              label: const Text('Tải thêm thư mục'),
            ),
          if (error != null) Text(error!, textAlign: TextAlign.center),
          Expanded(
            child: loading
                ? const Center(child: CircularProgressIndicator())
                : ListView(
                    children: [
                      for (final entry in entries)
                        ListTile(
                          leading: const Icon(Icons.folder_outlined),
                          title: Text(
                            entry.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                          trailing: const Icon(Icons.chevron_right),
                          onTap: () => load(
                            next: path.isEmpty
                                ? entry.name
                                : '$path/${entry.name}',
                          ),
                        ),
                      if (entries.isEmpty && error == null)
                        const ListTile(title: Text('Không có thư mục con.')),
                    ],
                  ),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Hủy'),
      ),
      FilledButton(
        onPressed: loading || sessionId == null
            ? null
            : () => Navigator.pop(context, path),
        child: const Text('Chọn thư mục này'),
      ),
    ],
  );
}

class NasSourceCollectionPage extends StatefulWidget {
  const NasSourceCollectionPage({
    super.key,
    required this.service,
    required this.sources,
    required this.library,
    required this.loading,
    required this.truncated,
    required this.refresh,
    this.error,
    this.onOpen,
  });

  final NasService service;
  final List<NasMediaSource> sources;
  final MediaLibrary library;
  final bool loading, truncated;
  final String? error;
  final Future<void> Function() refresh;
  final Future<void> Function(
    NasIndexedMedia item,
    List<NasIndexedMedia> siblings,
  )?
  onOpen;

  @override
  State<NasSourceCollectionPage> createState() =>
      _NasSourceCollectionPageState();
}

class _NasSourceCollectionPageState extends State<NasSourceCollectionPage> {
  final sessions = <String, String>{};
  final metadata = <String, Future<Map<String, dynamic>>>{};
  bool grid = true;

  @override
  void initState() {
    super.initState();
    widget.library.addListener(changed);
    unawaited(startSessions());
  }

  Future<void> startSessions() async {
    for (final share in widget.sources.map((source) => source.share).toSet()) {
      try {
        final token = await widget.service.startMediaSource(share);
        if (!mounted) {
          await widget.service.stopMediaSource(token);
          return;
        }
        sessions[share] = token;
        setState(() {});
      } catch (_) {}
    }
  }

  @override
  void didUpdateWidget(covariant NasSourceCollectionPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.library != widget.library) {
      oldWidget.library.removeListener(changed);
      widget.library.addListener(changed);
    }
  }

  @override
  void dispose() {
    widget.library.removeListener(changed);
    for (final token in sessions.values) {
      unawaited(widget.service.stopMediaSource(token).catchError((_) {}));
    }
    super.dispose();
  }

  void changed() {
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final items = [...widget.library.nasMedia]
      ..sort((a, b) => b.entry.modified.compareTo(a.entry.modified));
    final hasNotice = widget.truncated || widget.error != null;
    final itemCount = items.length + (hasNotice ? 1 : 0);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Ảnh trên NAS'),
        actions: [
          IconButton(
            tooltip: grid ? 'Danh sách' : 'Lưới ảnh',
            onPressed: () => setState(() => grid = !grid),
            icon: Icon(grid ? Icons.view_list : Icons.grid_view),
          ),
          IconButton(
            tooltip: 'Làm mới',
            onPressed: widget.loading ? null : widget.refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: items.isEmpty && widget.loading
          ? const Center(child: CircularProgressIndicator())
          : items.isEmpty
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Text(
                  widget.error ??
                      'Chưa tìm thấy ảnh hoặc video trong thư mục đã chọn.',
                  textAlign: TextAlign.center,
                ),
              ),
            )
          : RefreshIndicator(
              onRefresh: widget.refresh,
              child: grid
                  ? LayoutBuilder(
                      builder: (context, constraints) => GridView.builder(
                        padding: const EdgeInsets.all(4),
                        gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                          crossAxisCount: constraints.maxWidth < 600 ? 3 : 5,
                          childAspectRatio: 1,
                          crossAxisSpacing: 4,
                          mainAxisSpacing: 4,
                        ),
                        itemCount: itemCount,
                        itemBuilder: (context, index) => _item(
                          context,
                          items,
                          index,
                          hasNotice: hasNotice,
                          grid: true,
                        ),
                      ),
                    )
                  : ListView.builder(
                      itemCount: itemCount,
                      itemBuilder: (context, index) => _item(
                        context,
                        items,
                        index,
                        hasNotice: hasNotice,
                        grid: false,
                      ),
                    ),
            ),
    );
  }

  Widget _item(
    BuildContext context,
    List<NasIndexedMedia> items,
    int index, {
    required bool hasNotice,
    required bool grid,
  }) {
    if (index == 0 && hasNotice) {
      final text =
          widget.error ??
          'Đã đạt giới hạn quét. Chọn thư mục con trong Thiết lập nguồn NAS để xem thêm.';
      return grid
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: Text(text, textAlign: TextAlign.center),
              ),
            )
          : ListTile(
              leading: Icon(
                widget.truncated ? Icons.info_outline : Icons.warning_amber,
              ),
              title: Text(text),
            );
    }
    final item = items[index - (hasNotice ? 1 : 0)];
    final parent = item.path.contains('/')
        ? item.path.substring(0, item.path.lastIndexOf('/'))
        : '';
    final siblings = items
        .where(
          (other) =>
              other.share == item.share &&
              (other.path.contains('/')
                      ? other.path.substring(0, other.path.lastIndexOf('/'))
                      : '') ==
                  parent &&
              isImage(other.entry.name) == isImage(item.entry.name),
        )
        .toList(growable: false);
    final token = sessions[item.share];
    final connection = widget.service.connection;
    final cacheKey = jsonEncode([
      connection?.host,
      connection?.username,
      connection?.remote,
      item.share,
      item.path,
      item.entry.size,
      item.entry.modified.millisecondsSinceEpoch,
    ]);
    final details = token == null
        ? null
        : () => metadata.putIfAbsent(
            jsonEncode([token, item.path]),
            () => widget.service
                .sourceMetadata(token, item.path)
                .catchError((_) => <String, dynamic>{}),
          );
    return _NasSourceMediaTile(
      item: item,
      service: widget.service,
      token: token,
      cacheKey: cacheKey,
      metadata: details,
      grid: grid,
      onTap: widget.onOpen == null
          ? null
          : () => widget.onOpen!(item, siblings),
    );
  }
}

class _NasSourceMediaTile extends StatefulWidget {
  const _NasSourceMediaTile({
    required this.item,
    required this.service,
    required this.token,
    required this.cacheKey,
    required this.metadata,
    required this.grid,
    required this.onTap,
  });

  final NasIndexedMedia item;
  final NasService service;
  final String? token;
  final String cacheKey;
  final Future<Map<String, dynamic>> Function()? metadata;
  final bool grid;
  final VoidCallback? onTap;

  @override
  State<_NasSourceMediaTile> createState() => _NasSourceMediaTileState();
}

class _NasSourceMediaTileState extends State<_NasSourceMediaTile> {
  NasIndexedMedia get item => widget.item;
  NasService get service => widget.service;
  String? get token => widget.token;
  String get cacheKey => widget.cacheKey;
  Future<Map<String, dynamic>>? metadata;
  bool get grid => widget.grid;
  VoidCallback? get onTap => widget.onTap;
  Future<Map<String, dynamic>>? previewFuture;
  int request = 0;

  void load() {
    final current = ++request;
    previewFuture = token == null
        ? null
        : service.requestSourcePreview(
            sessionId: token!,
            path: item.path,
            entry: item.entry,
            cacheKey: cacheKey,
            isCurrent: () => mounted && current == request,
          );
    metadata = previewFuture?.then((_) {
      if (!mounted || current != request || widget.metadata == null) {
        return <String, dynamic>{};
      }
      return service.requestPreviewMetadata(
        widget.metadata!,
        isCurrent: () => mounted && current == request,
      );
    });
  }

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(covariant _NasSourceMediaTile oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.cacheKey != cacheKey ||
        oldWidget.token != token ||
        oldWidget.service != service) {
      load();
    }
  }

  @override
  void dispose() {
    request++;
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(
    future: metadata,
    builder: (context, snapshot) {
      final displayName = safeBackupFilename(
        snapshot.data?['originalName'],
        item.entry.name,
      );
      final fallback = Icon(
        isVideo(item.entry.name)
            ? Icons.play_circle_outline
            : Icons.image_outlined,
      );
      return FutureBuilder<Map<String, dynamic>>(
        future: previewFuture,
        builder: (context, preview) {
          Widget picture = fallback;
          final thumbnailPath = preview.data?['thumbnail'];
          if (thumbnailPath is String && thumbnailPath.isNotEmpty) {
            picture = Image.file(
              File(thumbnailPath),
              fit: BoxFit.cover,
              cacheWidth: 320,
              errorBuilder: (_, _, _) =>
                  const Icon(Icons.broken_image_outlined),
            );
          }
          if (!grid) {
            return ListTile(
              leading: SizedBox(width: 64, height: 64, child: picture),
              title: Text(
                displayName,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              subtitle: Text(
                '${item.share}/${item.path}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              onTap: onTap,
            );
          }
          final durationMs = preview.data?['durationMs'];
          final duration = durationMs is num && durationMs > 0
              ? Duration(milliseconds: durationMs.toInt())
              : null;
          return InkWell(
            onTap: onTap,
            child: Semantics(
              label: '$displayName · ${item.share}/${item.path}',
              button: true,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  ColoredBox(
                    color: Theme.of(context)
                        .colorScheme
                        .surfaceContainerHighest,
                    child: picture,
                  ),
                  if (isVideo(item.entry.name))
                    const Center(
                      child: Icon(
                        Icons.play_circle_fill,
                        size: 38,
                        color: Colors.white,
                      ),
                    ),
                  if (duration != null)
                    Positioned(
                      right: 5,
                      bottom: 5,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          color: Colors.black54,
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 5,
                            vertical: 2,
                          ),
                          child: Text(
                            _durationLabel(duration),
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 11,
                            ),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          );
        },
      );
    },
  );
}

String _durationLabel(Duration value) {
  String two(int n) => n.toString().padLeft(2, '0');
  final hours = value.inHours;
  return hours > 0
      ? '$hours:${two(value.inMinutes.remainder(60))}:${two(value.inSeconds.remainder(60))}'
      : '${value.inMinutes}:${two(value.inSeconds.remainder(60))}';
}
