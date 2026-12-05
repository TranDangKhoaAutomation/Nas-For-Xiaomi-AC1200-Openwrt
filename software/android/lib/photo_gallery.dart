import 'dart:async';

import 'package:flutter/material.dart';

import 'app_notice.dart';
import 'file_information.dart';
import 'media_library.dart';
import 'media_view.dart';
import 'smb_service.dart';

class NasPhotoGallery extends StatefulWidget {
  const NasPhotoGallery({
    super.key,
    required this.service,
    required this.share,
    required this.folder,
    required this.entries,
    required this.initial,
    required this.library,
    required this.download,
    required this.edit,
    this.resolveUrl,
    this.remove,
  });
  final NasService service;
  final String share, folder, initial;
  final List<NasEntry> entries;
  final MediaLibrary library;
  final Future<void> Function(NasEntry) download, edit;
  final Future<String> Function(NasEntry)? resolveUrl;
  final Future<bool> Function(NasEntry)? remove;
  @override
  State<NasPhotoGallery> createState() => _NasPhotoGalleryState();
}

class _NasPhotoGalleryState extends State<NasPhotoGallery> {
  late int index;
  late final PageController pages;
  bool working = false, zoomed = false, controls = true;
  final urls = <String, Future<String>>{};
  NasEntry get current => widget.entries[index];
  String remotePath(NasEntry e) =>
      widget.folder.isEmpty ? e.name : '${widget.folder}/${e.name}';
  String identity(NasEntry e) =>
      mediaIdentity(widget.service, widget.share, remotePath(e), e);
  @override
  void initState() {
    super.initState();
    index = widget.entries.indexWhere((e) => e.name == widget.initial);
    if (index < 0) index = 0;
    pages = PageController(initialPage: index);
    unawaited(widget.library.ready);
  }

  @override
  void dispose() {
    pages.dispose();
    super.dispose();
  }

  Future<void> action(Future<void> Function() run) async {
    if (working) return;
    setState(() => working = true);
    try {
      await run();
    } catch (e) {
      if (mounted) {
        showAppNotice(
          context,
          readableError(e, operation: UserOperation.preview),
          error: true,
        );
      }
    } finally {
      if (mounted) setState(() => working = false);
    }
  }

  void step(int delta) {
    if (zoomed || working) return;
    final next = index + delta;
    if (next >= 0 && next < widget.entries.length) {
      pages.animateToPage(
        next,
        duration: const Duration(milliseconds: 220),
        curve: Curves.easeOut,
      );
    }
  }

  void info(NasEntry entry) => showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Thông tin tệp'),
      scrollable: true,
      content: FileInformationSheet(
        heading: const SizedBox.shrink(),
        rows: mediaFileInformation(
          name: entry.name,
          entry: entry,
          path: '${widget.share}/${remotePath(entry)}',
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Đóng'),
        ),
      ],
    ),
  );
  void save() {
    final entry = current;
    Navigator.pop(context);
    unawaited(widget.download(entry));
  }

  Future<void> deleteCurrent() => action(() async {
    final done = await widget.remove?.call(current);
    if (done == true && mounted) Navigator.pop(context);
  });
  Widget photoAction(IconData icon, String label, VoidCallback? run) =>
      Expanded(
        child: TextButton(
          style: TextButton.styleFrom(foregroundColor: Colors.white),
          onPressed: working ? null : run,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 26),
              const SizedBox(height: 8),
              Text(label, textAlign: TextAlign.center, maxLines: 2),
            ],
          ),
        ),
      );

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !working,
    child: AnimatedBuilder(
      animation: widget.library,
      builder: (context, _) => Scaffold(
        backgroundColor: Colors.black,
        appBar: !controls
            ? null
            : AppBar(
                toolbarHeight:
                    (MediaQuery.textScalerOf(context).scale(30) * 1.2 + 16)
                        .clamp(56, 160),
                backgroundColor: Colors.black,
                foregroundColor: Colors.white,
                centerTitle: true,
                title: Column(
                  children: [
                    Text(
                      MaterialLocalizations.of(context)
                          .formatMediumDate(current.modified),
                      style: const TextStyle(fontSize: 18),
                    ),
                    Text(
                      '${index + 1} / ${widget.entries.length}',
                      style: const TextStyle(
                        fontSize: 12,
                        color: Colors.white70,
                      ),
                    ),
                  ],
                ),
                actions: [
                  IconButton(
                    tooltip: widget.library.contains(identity(current))
                        ? 'Bỏ yêu thích'
                        : 'Yêu thích',
                    onPressed: working
                        ? null
                        : () => action(
                            () => widget.library.toggleAll([identity(current)]),
                          ),
                    icon: Icon(
                      widget.library.contains(identity(current))
                          ? Icons.star
                          : Icons.star_border,
                    ),
                  ),
                  PopupMenuButton<String>(
                    tooltip: 'Tùy chọn ảnh',
                    enabled: !working,
                    onSelected: (value) {
                      final entry = current;
                      if (value == 'download') {
                        Navigator.pop(context);
                        unawaited(widget.download(entry));
                      }
                      if (value == 'edit') {
                        unawaited(action(() => widget.edit(entry)));
                      }
                      if (value == 'info') info(entry);
                      if (value == 'delete') unawaited(deleteCurrent());
                    },
                    itemBuilder: (_) => [
                      PopupMenuItem(
                        value: 'info',
                        child: Text('Thông tin tệp'),
                      ),
                      PopupMenuItem(
                        value: 'edit',
                        child: Text('Cắt và xoay ảnh'),
                      ),
                      const PopupMenuItem(
                        value: 'download',
                        child: Text('Tải xuống'),
                      ),
                      if (widget.remove != null)
                        const PopupMenuItem(
                          value: 'delete',
                          child: Text('Xóa'),
                        ),
                    ],
                  ),
                ],
              ),
        body: Column(
          children: [
            if (working) const LinearProgressIndicator(),
            Expanded(
              child: PageView.builder(
                controller: pages,
                physics: working || zoomed
                    ? const NeverScrollableScrollPhysics()
                    : const PageScrollPhysics(),
                itemCount: widget.entries.length,
                onPageChanged: (value) => setState(() {
                  index = value;
                  zoomed = false;
                }),
                itemBuilder: (context, i) {
                  final entry = widget.entries[i];
                  if (i != index) {
                    return const Center(
                      child: Icon(Icons.image_outlined, color: Colors.white54),
                    );
                  }
                  return FutureBuilder<String>(
                    future: urls.putIfAbsent(
                      entry.name,
                      () =>
                          widget.resolveUrl?.call(entry) ??
                          widget.service.mediaUrl(remotePath(entry)),
                    ),
                    builder: (context, snapshot) {
                      if (snapshot.hasError) {
                        return Center(
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                readableError(
                                  snapshot.error!,
                                  operation: UserOperation.preview,
                                ),
                                style: const TextStyle(color: Colors.white),
                              ),
                              TextButton(
                                onPressed: () =>
                                    setState(() => urls.remove(entry.name)),
                                child: const Text('Thử lại'),
                              ),
                            ],
                          ),
                        );
                      }
                      if (!snapshot.hasData) {
                        return const Center(child: CircularProgressIndicator());
                      }
                      return _ZoomPhoto(
                        key: ValueKey(entry.name),
                        url: snapshot.data!,
                        onRetry: () => setState(urls.clear),
                        placeholder: NasPreview(
                          service: widget.service,
                          entry: entry,
                          path: remotePath(entry),
                          large: true,
                        ),
                        onTap: () => setState(() => controls = !controls),
                        onZoom: (value) {
                          if (value != zoomed && mounted) {
                            setState(() => zoomed = value);
                          }
                        },
                      );
                    },
                  );
                },
              ),
            ),
            if (controls)
              SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(4, 8, 4, 12),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Row(
                        children: [
                          IconButton(
                            tooltip: 'Ảnh trước',
                            onPressed: index == 0 || working || zoomed
                                ? null
                                : () => step(-1),
                            icon: const Icon(
                              Icons.chevron_left,
                              color: Colors.white70,
                            ),
                          ),
                          Expanded(
                            child: Text(
                              current.name,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                color: Colors.white54,
                                fontSize: 12,
                              ),
                            ),
                          ),
                          IconButton(
                            tooltip: 'Ảnh tiếp',
                            onPressed:
                                index + 1 == widget.entries.length ||
                                    working ||
                                    zoomed
                                ? null
                                : () => step(1),
                            icon: const Icon(
                              Icons.chevron_right,
                              color: Colors.white70,
                            ),
                          ),
                        ],
                      ),
                      Row(
                        children: [
                          photoAction(
                            Icons.download_outlined,
                            'Tải xuống',
                            save,
                          ),
                          photoAction(
                            Icons.tune,
                            'Chỉnh sửa',
                            () => action(() => widget.edit(current)),
                          ),
                          photoAction(
                            Icons.info_outline,
                            'Thông tin',
                            () => info(current),
                          ),
                          if (widget.remove != null)
                            photoAction(
                              Icons.delete_outline,
                              'Xóa',
                              deleteCurrent,
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    ),
  );
}

class _ZoomPhoto extends StatefulWidget {
  const _ZoomPhoto({
    super.key,
    required this.url,
    required this.placeholder,
    required this.onZoom,
    this.onTap,
    required this.onRetry,
  });
  final String url;
  final Widget placeholder;
  final ValueChanged<bool> onZoom;
  final VoidCallback? onTap;
  final VoidCallback onRetry;
  @override
  State<_ZoomPhoto> createState() => _ZoomPhotoState();
}

class _ZoomPhotoState extends State<_ZoomPhoto> {
  final transform = TransformationController();
  Offset tapPosition = Offset.zero;
  bool zoomed = false;
  void changed() {
    final next = transform.value.getMaxScaleOnAxis() > 1.01;
    if (zoomed != next) {
      setState(() => zoomed = next);
      widget.onZoom(next);
    }
  }

  @override
  void initState() {
    super.initState();
    transform.addListener(changed);
  }

  @override
  void dispose() {
    transform.removeListener(changed);
    transform.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: widget.onTap,
    onDoubleTapDown: (d) => tapPosition = d.localPosition,
    onDoubleTap: () => transform.value = zoomed
        ? Matrix4.identity()
        : (Matrix4.identity()
            ..translateByDouble(-tapPosition.dx, -tapPosition.dy, 0, 1)
            ..scaleByDouble(2, 2, 1, 1)),
    child: InteractiveViewer(
      transformationController: transform,
      panEnabled: zoomed,
      minScale: 1,
      maxScale: 5,
      child: Center(
        child: Image.network(
          widget.url,
          cacheWidth: 2048,
          fit: BoxFit.contain,
          loadingBuilder: (context, child, progress) => progress == null
              ? child
              : Stack(
                  fit: StackFit.expand,
                  children: [
                    widget.placeholder,
                    const Center(child: CircularProgressIndicator()),
                  ],
                ),
          errorBuilder: (_, e, _) => Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  readableError(e, operation: UserOperation.preview),
                  style: const TextStyle(color: Colors.white),
                ),
                TextButton(
                  onPressed: widget.onRetry,
                  child: const Text('Thử tải lại ảnh'),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
