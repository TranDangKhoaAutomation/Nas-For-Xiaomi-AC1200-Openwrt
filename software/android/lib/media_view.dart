import 'dart:io';

import 'package:flutter/material.dart';

import 'smb_service.dart';

export 'media_player.dart' show MediaViewer;

class NasPreview extends StatefulWidget {
  const NasPreview({
    super.key,
    required this.service,
    required this.entry,
    required this.path,
    this.large = false,
  });
  final NasService service;
  final NasEntry entry;
  final String path;
  final bool large;
  @override
  State<NasPreview> createState() => _NasPreviewState();
}

class _NasPreviewState extends State<NasPreview> {
  late Future<Map<String, dynamic>> data;
  NasEntry get entry => widget.entry;
  bool get large => widget.large;

  @override
  void initState() {
    super.initState();
    data = load();
  }

  @override
  void didUpdateWidget(covariant NasPreview oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path ||
        oldWidget.entry != entry ||
        oldWidget.service != widget.service) {
      data = load();
    }
  }

  Future<Map<String, dynamic>> load() async {
    if (entry.isDirectory || (!isImage(entry.name) && !isVideo(entry.name))) {
      return {};
    }
    final current = widget;
    // Avoid queuing remote work for tiles skipped during a quick scroll.
    await Future<void>.delayed(const Duration(milliseconds: 150));
    if (!mounted ||
        current.path != widget.path ||
        current.entry != entry ||
        current.service != widget.service) {
      return {};
    }
    return widget.service.requestPreview(
      widget.path,
      entry,
      isCurrent: () =>
          mounted &&
          current.path == widget.path &&
          current.entry == entry &&
          current.service == widget.service,
    );
  }

  @override
  Widget build(BuildContext context) {
    Widget placeholder() => Center(
      child: Icon(
        entry.isDirectory
            ? Icons.folder
            : isVideo(entry.name)
            ? Icons.movie_outlined
            : isImage(entry.name)
            ? Icons.image_outlined
            : Icons.insert_drive_file_outlined,
        size: large ? 54 : 30,
        color: entry.isDirectory
            ? const Color(0xffdfa439)
            : Theme.of(context).colorScheme.primary,
      ),
    );
    if (entry.isDirectory || (!isImage(entry.name) && !isVideo(entry.name))) {
      return placeholder();
    }
    return FutureBuilder<Map<String, dynamic>>(
      key: ObjectKey(data),
      future: data,
      builder: (context, snapshot) {
        final data = snapshot.data ?? {};
        final file = data['thumbnail'] as String?;
        final duration = (data['durationMs'] as num?)?.toInt() ?? 0;
        return Stack(
          fit: StackFit.expand,
          children: [
            if (file != null)
              Image.file(
                File(file),
                fit: BoxFit.cover,
                cacheWidth: 320,
                errorBuilder: (_, _, _) => placeholder(),
              )
            else
              placeholder(),
            if (isVideo(entry.name))
              Positioned(
                right: large ? 6 : 1,
                bottom: large ? 6 : 1,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 5,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.black87,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    duration > 0
                        ? formatDuration(Duration(milliseconds: duration))
                        : 'Video',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: large ? 11 : 9,
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}
