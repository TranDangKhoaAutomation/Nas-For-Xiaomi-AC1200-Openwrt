import 'dart:convert';

import 'package:flutter/services.dart';

import 'user_errors.dart';
import 'preview_requests.dart';
export 'user_errors.dart';

class NasConnection {
  const NasConnection({
    required this.host,
    this.share = '',
    required this.username,
    required this.password,
    this.domain = '',
    this.remote = true,
  });
  final String host, share, username, password, domain;
  final bool remote;
}

class NasEntry {
  NasEntry.fromJson(Map<String, dynamic> data)
    : name = data['name'] as String,
      isDirectory = data['directory'] as bool,
      size = (data['size'] as num).toInt(),
      modified = DateTime.fromMillisecondsSinceEpoch(
        (data['modified'] as num).toInt() * 1000,
      );
  final String name;
  final bool isDirectory;
  final int size;
  final DateTime modified;
}

class NasService {
  static const channel = MethodChannel('com.trandangkhoa.nas/native');
  NasConnection? connection;
  String _mountedShare = '';
  int _connectionEpoch = 0;
  final Map<String, Future<Map<String, dynamic>>> _previews = {};
  final Map<String, Future<Map<String, dynamic>>> _sourcePreviews = {};
  final _previewRequests = PreviewRequestQueue();
  Future<void>? _startingNetwork;
  Future<Map<String, dynamic>>? _readingNetwork;
  bool get isConnected => connection != null;

  Future<Map<String, dynamic>> _json(
    String method, [
    Map<String, dynamic>? args,
  ]) async {
    final value = await channel.invokeMethod<String>(method, args);
    return jsonDecode(value ?? '{}') as Map<String, dynamic>;
  }

  Future<void> startNetwork() => _startingNetwork ??= channel
      .invokeMethod<void>('networkStart')
      .whenComplete(() => _startingNetwork = null);
  Future<void> loginNetwork() => channel.invokeMethod<void>('networkLogin');
  Future<bool?> hasNetworkSession() =>
      channel.invokeMethod<bool>('networkHasSession');
  Future<void> logoutNetwork() async {
    _previews.clear();
    try {
      await channel.invokeMethod<void>('networkLogout');
    } finally {
      connection = null;
    }
  }

  Future<Map<String, dynamic>> networkState() =>
      _readingNetwork ??= _json('networkState')
          .whenComplete(() => _readingNetwork = null);
  Future<List<TailnetDevice>> discoverDevices() async {
    final result = await _json('networkDiscover');
    return (result['devices'] as List? ?? [])
        .map((d) => TailnetDevice.fromJson(Map<String, dynamic>.from(d as Map)))
        .where((d) => d.ip.isNotEmpty)
        .toList();
  }

  Future<Map<String, dynamic>> transferState() => _json('transferState');
  Future<void> cancelTransfer() => channel.invokeMethod<void>('cancelTransfer');
  Future<void> cancelConnection() async {
    _connectionEpoch++;
    connection = null;
    _previews.clear();
    _sourcePreviews.clear();
    try {
      await channel
          .invokeMethod<void>('cancelConnection')
          .timeout(const Duration(seconds: 2));
    } catch (_) {}
  }

  Future<List<String>> connect(NasConnection config) async {
    final epoch = ++_connectionEpoch;
    _previews.clear();
    _sourcePreviews.clear();
    connection = null;
    final result = await _json('connect', {
      'host': config.host.trim(),
      'user': config.username.trim(),
      'password': config.password,
      'domain': config.domain.trim(),
      'remote': config.remote,
    });
    if (epoch != _connectionEpoch) throw StateError('Đã hủy kết nối NAS.');
    connection = NasConnection(
      host: config.host.trim(),
      username: config.username.trim(),
      password: '',
      domain: config.domain.trim(),
      remote: config.remote,
    );
    return (result['shares'] as List).cast<String>();
  }

  Future<void> disconnect() async {
    _connectionEpoch++;
    _previews.clear();
    _sourcePreviews.clear();
    try {
      await channel.invokeMethod<void>('disconnect');
    } finally {
      connection = null;
    }
  }

  Future<Map<String, dynamic>> trash(String path) async {
    _previews.clear();
    return _json('trash', {'path': path});
  }

  Future<void> probeFile(String path) =>
      channel.invokeMethod<void>('probeFile', {'path': path});

  Future<String> startMediaSource(String share) async {
    final session = await channel.invokeMethod<String>('sourceStart', {
      'share': share,
    });
    if (session == null || session.isEmpty) {
      throw StateError('Chưa mở được thư mục nguồn trên NAS.');
    }
    return session;
  }

  Future<Map<String, dynamic>> listMediaSource(
    String sessionId,
    String path, {
    int offset = 0,
    int limit = 500,
  }) async {
    final raw = await channel.invokeMethod<String>('sourceList', {
      'sessionId': sessionId,
      'path': path,
      'offset': offset,
      'limit': limit.clamp(1, 500),
    });
    final result = jsonDecode(raw ?? '{}') as Map<String, dynamic>;
    return {
      'entries': (result['entries'] as List? ?? [])
          .map(
            (entry) =>
                NasEntry.fromJson(Map<String, dynamic>.from(entry as Map)),
          )
          .toList(growable: false),
      'truncated': result['truncated'] == true,
      'nextOffset': result['nextOffset'],
    };
  }

  Future<void> stopMediaSource(String sessionId) =>
      channel.invokeMethod<void>('sourceStop', {'sessionId': sessionId});

  Future<Map<String, dynamic>> backupMetadata(String path) async {
    final raw = await channel.invokeMethod<String>('backupMetadata', {
      'path': path,
    });
    final value = jsonDecode(raw ?? '{}');
    return value is Map ? Map<String, dynamic>.from(value) : const {};
  }

  Future<Map<String, dynamic>> sourceMetadata(
    String sessionId,
    String path,
  ) async {
    final raw = await channel.invokeMethod<String>('sourceMetadata', {
      'sessionId': sessionId,
      'path': path,
    });
    final value = jsonDecode(raw ?? '{}');
    return value is Map ? Map<String, dynamic>.from(value) : const {};
  }

  Future<Map<String, dynamic>> _previewOnce(
    Map<String, Future<Map<String, dynamic>>> pending,
    String key,
    Future<Map<String, dynamic>> Function() load,
  ) {
    final existing = pending[key];
    if (existing != null) return existing;
    if (pending.length >= 512) return Future.value(<String, dynamic>{});
    late final Future<Map<String, dynamic>> request;
    request = Future.sync(load).whenComplete(() {
      if (identical(pending[key], request)) pending.remove(key);
    });
    pending[key] = request;
    return request;
  }

  Future<Map<String, dynamic>> sourcePreview({
    required String sessionId,
    required String path,
    required NasEntry entry,
    required String cacheKey,
  }) {
    final requestKey = '$sessionId:$cacheKey';
    return _previewOnce(_sourcePreviews, requestKey, () async {
      try {
        final result =
            await channel
                .invokeMapMethod<String, dynamic>('sourcePreview', {
                  'sessionId': sessionId,
                  'path': path,
                  'kind': isVideo(entry.name) ? 'video' : 'image',
                  'cacheKey': cacheKey,
                })
                .timeout(const Duration(seconds: 20)) ??
            <String, dynamic>{};
        return result;
      } catch (_) {
        return {};
      }
    });
  }

  Future<Map<String, dynamic>> trashList({int offset = 0}) =>
      _json('trashList', {'offset': offset});
  Future<Map<String, dynamic>> trashRestore(String id) =>
      _json('trashRestore', {'id': id});
  Future<void> trashPurge(String id) =>
      channel.invokeMethod<void>('trashPurge', {'id': id});

  Future<Map<String, dynamic>> mount(String share) async {
    final epoch = _connectionEpoch;
    _previews.clear();
    _mountedShare = share;
    final result = await _json('mount', {'share': share});
    if (epoch != _connectionEpoch) throw StateError('Đã hủy kết nối NAS.');
    return result;
  }

  Future<String> mediaUrl(String path) async {
    final value =
        await channel.invokeMethod<String>('mediaURL', {'path': path}) ?? '';
    final uri = Uri.tryParse(value);
    if (uri == null ||
        uri.scheme != 'http' ||
        uri.host != '127.0.0.1' ||
        !uri.hasPort ||
        uri.userInfo.isNotEmpty) {
      throw StateError('Đường dẫn xem trực tuyến không hợp lệ.');
    }
    return value;
  }

  String _previewKey(String path, NasEntry entry) =>
      '${connection?.host}:${connection?.username}:${connection?.remote}:$_mountedShare:$path:${entry.size}:${entry.modified.millisecondsSinceEpoch}';

  Future<Map<String, dynamic>> requestPreview(
    String path,
    NasEntry entry, {
    required bool Function() isCurrent,
  }) async {
    final epoch = _connectionEpoch;
    final key = _previewKey(path, entry);
    bool current() =>
        isCurrent() &&
        epoch == _connectionEpoch &&
        key == _previewKey(path, entry);
    final cached = await cachedPreview(path, entry);
    if (!current()) return {};
    if (cached['thumbnail'] is String) return cached;
    return _previewRequests.run(() => preview(path, entry), isCurrent: current);
  }

  Future<Map<String, dynamic>> requestSourcePreview({
    required String sessionId,
    required String path,
    required NasEntry entry,
    required String cacheKey,
    required bool Function() isCurrent,
  }) async {
    final epoch = _connectionEpoch;
    final connectionAtRequest = connection;
    bool current() =>
        isCurrent() &&
        epoch == _connectionEpoch &&
        identical(connectionAtRequest, connection);
    Map<String, dynamic> cached = {};
    try {
      cached =
          await channel
              .invokeMapMethod<String, dynamic>('mediaCachedPreview', {
                'cacheKey': cacheKey,
              })
              .timeout(const Duration(seconds: 2)) ??
          {};
    } catch (_) {
      /* A missing cache entry queues a bounded NAS read. */
    }
    if (!current()) return {};
    if (cached['thumbnail'] is String) return cached;
    return _previewRequests.run(
      () => sourcePreview(
        sessionId: sessionId,
        path: path,
        entry: entry,
        cacheKey: cacheKey,
      ),
      isCurrent: current,
    );
  }

  Future<Map<String, dynamic>> requestPreviewMetadata(
    Future<Map<String, dynamic>> Function() load, {
    required bool Function() isCurrent,
  }) {
    final epoch = _connectionEpoch;
    final connectionAtRequest = connection;
    return _previewRequests.run(
      load,
      isCurrent: () =>
          isCurrent() &&
          epoch == _connectionEpoch &&
          identical(connectionAtRequest, connection),
    );
  }

  Future<Map<String, dynamic>> cachedPreview(
    String path,
    NasEntry entry,
  ) async {
    try {
      return await channel
              .invokeMapMethod<String, dynamic>('mediaCachedPreview', {
                'cacheKey': _previewKey(path, entry),
              })
              .timeout(const Duration(seconds: 2)) ??
          {};
    } catch (_) {
      return {};
    }
  }

  Future<Map<String, dynamic>> preview(String path, NasEntry entry) {
    final key = _previewKey(path, entry);
    return _previewOnce(_previews, key, () async {
      try {
        final result = await channel
            .invokeMapMethod<String, dynamic>('mediaPreview', {
              'path': path,
              'kind': isVideo(entry.name) ? 'video' : 'image',
              'cacheKey': key,
            })
            .timeout(const Duration(seconds: 20));
        return result ?? {};
      } catch (_) {
        return {};
      }
    });
  }

  Future<Map<String, dynamic>> list(String path) =>
      _json('list', {'path': path});
  Future<void> mkdir(String path) =>
      channel.invokeMethod<void>('mkdir', {'path': path});
  Future<void> rename(String from, String to) =>
      channel.invokeMethod<void>('rename', {'from': from, 'to': to});
  Future<void> remove(String path) =>
      channel.invokeMethod<void>('remove', {'path': path});
  Future<void> removeTree(String path) =>
      channel.invokeMethod<void>('removeTree', {'path': path});
  Future<Map<String, dynamic>> downloadSelection(
    List<Map<String, dynamic>> items,
  ) async => Map<String, dynamic>.from(
    await channel.invokeMapMethod<String, dynamic>('downloadSelection', {
          'items': items,
        }) ??
        {},
  );
  Future<Map<String, dynamic>> uploadSelection(
    List<Map<String, String>> items,
  ) async {
    _previewRequests.pause();
    try {
      return await channel.invokeMapMethod<String, dynamic>('uploadSelection', {
            'items': items,
          }) ??
          {};
    } finally {
      _previewRequests.resume();
    }
  }

  Future<void> upload(String source, String path) async {
    _previewRequests.pause();
    try {
      await channel.invokeMethod<void>('upload', {
        'source': source,
        'path': path,
      });
    } finally {
      _previewRequests.resume();
    }
  }

  Future<void> download(String path, String destination) =>
      channel.invokeMethod<void>('download', {
        'path': path,
        'destination': destination,
      });
  Future<bool> exportFile(
    String path,
    String name, {
    int? modifiedMillis,
    int? takenMillis,
  }) async =>
      await channel.invokeMethod<bool>('exportFile', {
        'path': path,
        'name': name,
        'modifiedMillis': ?modifiedMillis,
        'takenMillis': ?takenMillis,
      }) ??
      false;
  Future<Map<String, dynamic>> rpc(
    String host,
    bool remote,
    String session,
    String object,
    String method,
    Map<String, dynamic> params,
  ) async {
    final body = jsonEncode({
      'jsonrpc': '2.0',
      'id': 1,
      'method': 'call',
      'params': [session, object, method, params],
    });
    final response = await _json('routerRequest', {
      'host': host.trim(),
      'body': body,
      'remote': remote,
    });
    final result = response['result'];
    if (response['error'] != null ||
        result is! List ||
        result.isEmpty ||
        result.first != 0) {
      throw UserMessage(
        method == 'login'
            ? 'Chưa đăng nhập được router. Kiểm tra tài khoản và mật khẩu quản trị router; đây không phải mật khẩu SMB.'
            : 'Router chưa cho phép thao tác này. Đăng nhập lại mục Ổ đĩa; nếu vẫn lỗi, kiểm tra quyền quản trị trên router.',
      );
    }
    return result.length > 1 && result[1] is Map
        ? Map<String, dynamic>.from(result[1] as Map)
        : {};
  }
}

class TailnetDevice {
  TailnetDevice.fromJson(Map<String, dynamic> data)
    : name = data['name'] as String? ?? '',
      ip = data['ip'] as String? ?? '',
      online = data['online'] == true;
  final String name, ip;
  final bool online;
}

Future<T> retryNasConnection<T>(
  Future<T> Function() connect, {
  required Future<void> Function() beforeRetry,
}) async {
  try {
    return await connect();
  } catch (error) {
    if (!isTransientNasFailure(error)) rethrow;
    await beforeRetry();
    return connect(); // One fresh attempt; the caller retains its overall deadline.
  }
}

bool isVideo(String name) => const {
  'mp4',
  'm4v',
  'mov',
  'webm',
  'mkv',
  '3gp',
  'avi',
  'ts',
  'm2ts',
  'mpeg',
  'mpg',
}.contains(name.toLowerCase().split('.').last);
bool isImage(String name) => const {
  'jpg',
  'jpeg',
  'png',
  'gif',
  'webp',
  'bmp',
  'heic',
  'heif',
  'avif',
}.contains(name.toLowerCase().split('.').last);

enum FilePreviewKind { image, video, audio, text, pdf, office, unsupported }

FilePreviewKind filePreviewKind(String name) {
  if (isImage(name)) return FilePreviewKind.image;
  if (isVideo(name)) return FilePreviewKind.video;
  final extension = name.toLowerCase().split('.').last;
  if (extension == 'pdf') return FilePreviewKind.pdf;
  if (const {'docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp'}.contains(extension)) {
    return FilePreviewKind.office;
  }
  if (const {
    'mp3',
    'm4a',
    'aac',
    'wav',
    'ogg',
    'opus',
    'flac',
  }.contains(extension)) {
    return FilePreviewKind.audio;
  }
  if (const {
    'txt',
    'md',
    'csv',
    'tsv',
    'json',
    'log',
    'yaml',
    'yml',
    'ini',
    'conf',
    'xml',
    'html',
    'htm',
    'sql',
    'py',
    'js',
    'dart',
    'c',
    'cpp',
    'h',
    'hpp',
    'rs',
    'go',
    'java',
    'kt',
    'sh',
    'ps1',
    'css',
    'toml',
    'srt',
    'vtt',
  }.contains(extension)) {
    return FilePreviewKind.text;
  }
  return FilePreviewKind.unsupported;
}

String formatDuration(Duration duration) {
  final seconds = duration.inSeconds;
  final minutes = (seconds ~/ 60) % 60;
  final s = (seconds % 60).toString().padLeft(2, '0');
  return seconds >= 3600
      ? '${seconds ~/ 3600}:${minutes.toString().padLeft(2, '0')}:$s'
      : '${seconds ~/ 60}:$s';
}

String formatBytes(num? value) {
  if (value == null) return '—';
  var n = value.toDouble();
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
  var i = 0;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return '${n.toStringAsFixed(i == 0 ? 0 : 1)} ${units[i]}';
}

bool validEntryName(String name) =>
    name.isNotEmpty &&
    name != '.' &&
    name != '..' &&
    name.trim() == name &&
    !name.endsWith('.') &&
    !RegExp(r'[\\/:*?"<>|\x00-\x1f]').hasMatch(name);
