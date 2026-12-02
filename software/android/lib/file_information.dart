import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import 'smb_service.dart';

Map<String, String> mediaFileInformation({
  required String name,
  NasEntry? entry,
  String? path,
  VideoPlayerValue? playback,
  VideoTrack? track,
}) {
  final rows = <String, String>{'Tên tệp': name};
  if (path != null && path.isNotEmpty) rows['Vị trí trên NAS'] = path;
  if (name.contains('.')) rows['Loại tệp'] = name.split('.').last.toUpperCase();
  if (entry != null) {
    rows['Dung lượng'] = formatBytes(entry.size);
    if (entry.modified.millisecondsSinceEpoch > 0) {
      final date = entry.modified.toLocal();
      String two(int n) => n.toString().padLeft(2, '0');
      rows['Sửa đổi'] =
          '${two(date.day)}/${two(date.month)}/${date.year} '
          '${two(date.hour)}:${two(date.minute)}';
    }
  }
  if (playback != null && playback.isInitialized) {
    if (playback.duration > Duration.zero) {
      rows['Thời lượng'] = formatDuration(playback.duration);
    }
    if (playback.size.width > 0 && playback.size.height > 0) {
      rows['Độ phân giải'] =
          '${playback.size.width.round()} × '
          '${playback.size.height.round()}';
    }
  }
  if (track?.codec?.isNotEmpty == true) rows['Codec hình'] = track!.codec!;
  if ((track?.frameRate ?? 0) > 0) {
    rows['Tốc độ khung hình'] = '${track!.frameRate!.toStringAsFixed(2)} fps';
  }
  if ((track?.bitrate ?? 0) > 0) {
    rows['Bitrate hình'] =
        '${(track!.bitrate! / 1000000).toStringAsFixed(2)} Mb/s';
  }
  return rows;
}

class FileInformationSheet extends StatelessWidget {
  const FileInformationSheet({super.key, required this.rows, this.heading});
  final Map<String, String> rows;
  final Widget? heading;

  @override
  Widget build(BuildContext context) => SafeArea(
    top: false,
    bottom: false,
    child: SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          if (heading != null)
            heading!
          else
            Text(
              'Thông tin tệp',
              style: Theme.of(context).textTheme.titleLarge,
            ),
          const SizedBox(height: 12),
          for (final row in rows.entries)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    row.key,
                    style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 2),
                  SelectableText(
                    row.value,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: Theme.of(context).colorScheme.onSurface,
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    ),
  );
}
