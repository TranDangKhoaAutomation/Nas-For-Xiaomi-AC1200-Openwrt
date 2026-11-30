import 'dart:io';

import 'package:flutter/material.dart';

import 'smb_service.dart';

export 'media_player.dart' show MediaViewer;

class NasPreview extends StatelessWidget {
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
            : const Color(0xff07898d),
      ),
    );
    if (entry.isDirectory || (!isImage(entry.name) && !isVideo(entry.name))) {
      return placeholder();
    }
    return FutureBuilder<Map<String, dynamic>>(
      future: isVideo(entry.name)
          ? service.cachedPreview(path, entry)
          : service.preview(path, entry),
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
            if (isVideo(entry.name) && large)
              Positioned(
                right: 6,
                bottom: 6,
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
                    style: const TextStyle(color: Colors.white, fontSize: 11),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}
