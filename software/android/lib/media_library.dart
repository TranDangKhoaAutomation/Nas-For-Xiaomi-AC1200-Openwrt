import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'smb_service.dart';
import 'nas_media_sources.dart';

String mediaIdentity(
  NasService service,
  String share,
  String path,
  NasEntry entry,
) => jsonEncode([
  service.connection?.host,
  service.connection?.username,
  service.connection?.remote,
  share,
  path,
  entry.size,
  entry.modified.millisecondsSinceEpoch,
]);

class MediaLibrary extends ChangeNotifier {
  static const key = 'media-favorites-v1';
  static const storage = FlutterSecureStorage();
  final _favorites = <String>{};
  List<NasIndexedMedia> _nasMedia = const [];
  int _nasRefreshRequest = 0;
  bool _disposed = false;
  Object? _readFailure;
  Future<void> _queue = Future.value();
  late final Future<void> ready = _load();
  Future<void> _load() async {
    try {
      final raw = await storage.read(key: key);
      if (raw != null) {
        _favorites.addAll((jsonDecode(raw) as List).whereType<String>());
      }
    } catch (e) {
      _readFailure = e;
    }
    if (!_disposed) notifyListeners();
  }

  bool contains(String id) => _favorites.contains(id);
  List<NasIndexedMedia> get nasMedia => _nasMedia;
  int get nasRefreshRequest => _nasRefreshRequest;

  void requestNasRefresh() {
    _nasRefreshRequest++;
    if (!_disposed) notifyListeners();
  }

  void replaceNasMedia(Iterable<NasIndexedMedia> items) {
    _nasMedia = List.unmodifiable(items);
    if (!_disposed) notifyListeners();
  }

  Future<void> renamePrefix(
    NasService service,
    String share,
    String from,
    String to,
  ) {
    final scope = jsonEncode([
      service.connection?.host,
      service.connection?.username,
      service.connection?.remote,
      share,
    ]);
    final operation = _queue.then((_) async {
      await ready;
      if (_readFailure != null) {
        throw UserMessage('Chưa đọc được mục yêu thích đã lưu.');
      }
      final next = <String>{};
      for (final id in _favorites) {
        try {
          final fields = jsonDecode(id) as List;
          final original = fields[4] as String;
          if (jsonEncode(fields.take(4).toList()) == scope &&
              (original == from || original.startsWith('$from/'))) {
            fields[4] = '$to${original.substring(from.length)}';
            next.add(jsonEncode(fields));
          } else {
            next.add(id);
          }
        } catch (_) {
          next.add(id);
        }
      }
      await storage.write(key: key, value: jsonEncode(next.toList()));
      _favorites
        ..clear()
        ..addAll(next);
      if (!_disposed) notifyListeners();
    });
    _queue = operation.catchError((Object _) {});
    return operation;
  }

  Future<void> toggleAll(Iterable<String> identities) {
    final ids = identities.toSet();
    final operation = _queue.then((_) async {
      await ready;
      if (_readFailure != null) {
        throw UserMessage(
          'Chưa đọc được mục yêu thích đã lưu. Mở lại app rồi thử lại để tránh mất danh sách cũ.',
        );
      }
      final next = {..._favorites};
      if (ids.every(next.contains)) {
        next.removeAll(ids);
      } else {
        next.addAll(ids);
      }
      await storage.write(key: key, value: jsonEncode(next.toList()));
      _favorites
        ..clear()
        ..addAll(next);
      if (!_disposed) notifyListeners();
    });
    _queue = operation.catchError((Object _) {});
    return operation;
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}

enum MediaSort { name, newest, oldest, size }

const mediaSortNames = {
  MediaSort.name: 'Tên A–Z',
  MediaSort.newest: 'Mới nhất',
  MediaSort.oldest: 'Cũ nhất',
  MediaSort.size: 'Dung lượng lớn nhất',
};
List<NasEntry> sortMediaEntries(Iterable<NasEntry> source, MediaSort order) {
  final entries = source.toList();
  entries.sort((a, b) {
    if (a.isDirectory != b.isDirectory) return a.isDirectory ? -1 : 1;
    final result = switch (order) {
      MediaSort.name => 0,
      MediaSort.newest => b.modified.compareTo(a.modified),
      MediaSort.oldest => a.modified.compareTo(b.modified),
      MediaSort.size => b.size.compareTo(a.size),
    };
    return result != 0
        ? result
        : a.name.toLowerCase().compareTo(b.name.toLowerCase());
  });
  return entries;
}
