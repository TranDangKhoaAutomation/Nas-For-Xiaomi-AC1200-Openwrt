import 'package:flutter/material.dart';

enum PhotoBackupState {
  backedUp('Đã sao lưu', Icons.cloud_done, Color(0xff81c995)),
  pending('Chưa sao lưu', Icons.cloud_upload_outlined, Color(0xfffdd663)),
  uploading('Đang gửi', Icons.cloud_upload, Color(0xff8ab4f8)),
  outsideSource('Ngoài nguồn', Icons.cloud_off_outlined, Color(0xffdadce0)),
  unconfigured('Chưa thiết lập', Icons.cloud_off_outlined, Color(0xffdadce0)),
  unknown('Chưa xác minh', Icons.cloud_queue, Color(0xffdadce0)),
  onNas('Trên NAS', Icons.storage_outlined, Color(0xffdadce0));

  const PhotoBackupState(this.label, this.icon, this.color);
  final String label;
  final IconData icon;
  final Color color;
  static PhotoBackupState parse(String? value) => switch (value) {
    'backed_up' => backedUp,
    'pending' => pending,
    'uploading' => uploading,
    'outside_source' => outsideSource,
    'unconfigured' => unconfigured,
    _ => unknown,
  };
}

class PhotoBackupBadge extends StatelessWidget {
  const PhotoBackupBadge(this.state, {super.key, this.compact = false});
  final PhotoBackupState state;
  final bool compact;
  @override
  Widget build(BuildContext context) => Tooltip(
    message: state.label,
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: Colors.black.withValues(alpha: .78),
        borderRadius: BorderRadius.circular(5),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 3),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(state.icon, size: compact ? 18 : 12, color: state.color),
            if (!compact) ...[
              const SizedBox(width: 3),
              Flexible(
                child: Text(
                  state.label,
                  maxLines: 2,
                  style: const TextStyle(color: Colors.white, fontSize: 10),
                ),
              ),
            ],
          ],
        ),
      ),
    ),
  );
}
