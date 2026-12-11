import 'dart:async';
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'smb_service.dart';

/// A user-selected NAS folder to include in the Android photo collection.
class NasMediaSource {
  const NasMediaSource({required this.share, this.path = ''});

  final String share;
  final String path;

  @override
  bool operator ==(Object other) =>
      other is NasMediaSource && other.share == share && other.path == path;

  @override
  int get hashCode => Object.hash(share, path);

  String get id => jsonEncode([share, path]);
  String get label => path.isEmpty ? share : '$share/$path';

  factory NasMediaSource.fromJson(Object? value) {
    if (value is! Map) throw const FormatException('invalid NAS source');
    final share = value['share'];
    final path = value['path'];
    if (share is! String ||
        share.isEmpty ||
        share.contains('/') ||
        share.contains('\\') ||
        path is! String) {
      throw const FormatException('invalid NAS source');
    }
    return NasMediaSource(share: share, path: normalizeNasPath(path));
  }

  Map<String, String> toJson() => {'share': share, 'path': path};
}

String normalizeNasPath(String path) {
  final parts = path
      .replaceAll('\\', '/')
      .split('/')
      .where((part) => part.isNotEmpty && part != '.');
  if (parts.any((part) => part == '..' || part.contains('\u0000'))) {
    throw const FormatException('invalid NAS path');
  }
  return parts.join('/');
}

bool isSafeNasEntryName(String name) =>
    name.isNotEmpty &&
    name != '.' &&
    name != '..' &&
    !name.contains('/') &&
    !name.contains('\\') &&
    !name.contains('\u0000') &&
    !name.contains(':') &&
    !name.contains('*') &&
    !name.contains('?') &&
    !name.contains('"') &&
    !name.contains('<') &&
    !name.contains('>') &&
    !name.contains('|') &&
    name == name.trimRight() &&
    !name.endsWith('.') &&
    !RegExp(
      r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$',
      caseSensitive: false,
    ).hasMatch(name) &&
    !name.codeUnits.any((code) => code < 32);

String safeBackupFilename(Object? originalName, String fallback) =>
    originalName is String && isSafeNasEntryName(originalName)
    ? originalName
    : fallback;

/// Persists selected roots per NAS identity; passwords never enter this record.
class NasMediaSourceStore {
  NasMediaSourceStore(this.service, {FlutterSecureStorage? storage})
    : _storage = storage ?? const FlutterSecureStorage();

  static const storageKey = 'nas-media-sources-v1';
  static const maxSources = 32;
  final NasService service;
  final FlutterSecureStorage _storage;
  Future<void> _queue = Future.value();

  List<String> get _identity => [
    service.connection?.host ?? '',
    service.connection?.username ?? '',
    service.connection?.remote == true ? 'remote' : 'lan',
  ];
  String get _identityKey => jsonEncode(_identity);

  Future<List<NasMediaSource>> load() async {
    final identityKey = _identityKey;
    final raw = await _storage.read(key: storageKey);
    if (identityKey != _identityKey || raw == null || raw.isEmpty) {
      return const [];
    }
    try {
      final all = jsonDecode(raw) as Map<String, dynamic>;
      final scoped = all[identityKey];
      if (scoped is! List) return const [];
      return scoped
          .take(maxSources)
          .map(NasMediaSource.fromJson)
          .toList(growable: false);
    } catch (_) {
      return const [];
    }
  }

  Future<void> save(Iterable<NasMediaSource> sources) {
    final identityKey = _identityKey;
    final cleaned = <NasMediaSource>[];
    final seen = <String>{};
    for (final source in sources) {
      final normalized = NasMediaSource(
        share: source.share.trim(),
        path: normalizeNasPath(source.path),
      );
      if (normalized.share.isEmpty ||
          normalized.share.contains('/') ||
          normalized.share.contains('\\')) {
        throw const FormatException('invalid NAS share');
      }
      if (seen.add(normalized.id)) cleaned.add(normalized);
      if (cleaned.length == maxSources) break;
    }
    final operation = _queue.then((_) async {
      final raw = await _storage.read(key: storageKey);
      final all = raw == null || raw.isEmpty
          ? <String, dynamic>{}
          : Map<String, dynamic>.from(jsonDecode(raw) as Map);
      all[identityKey] = cleaned.map((item) => item.toJson()).toList();
      await _storage.write(key: storageKey, value: jsonEncode(all));
    });
    _queue = operation.catchError((Object _) {});
    return operation;
  }
}

class NasIndexedMedia {
  const NasIndexedMedia({
    required this.share,
    required this.path,
    required this.entry,
  });

  final String share;
  final String path;
  final NasEntry entry;
}

class NasMediaScanResult {
  const NasMediaScanResult({
    required this.items,
    required this.visitedDirectories,
    required this.truncated,
    required this.skippedDirectories,
  });

  final List<NasIndexedMedia> items;
  final int visitedDirectories;
  final bool truncated;
  final int skippedDirectories;
}

/// Bounded breadth-first scanner. It only traverses selected roots and stops
/// promptly when the owner cancels or the source session becomes stale.
class NasMediaScanner {
  NasMediaScanner({
    this.maxDirectories = 300,
    this.maxItems = 5000,
    this.maxDepth = 12,
    this.maxPages = 200,
  });

  final int maxDirectories;
  final int maxItems;
  final int maxDepth;
  final int maxPages;

  Future<NasMediaScanResult> scan({
    required Iterable<NasMediaSource> sources,
    required Future<Map<String, dynamic>> Function(
      String share,
      String path,
      int offset,
    )
    list,
    required bool Function() isCancelled,
  }) async {
    final selected = sources.toList(growable: false);
    final queuedSources = selected.take(maxDirectories).toList(growable: false);
    final queue = <({String share, String path, int depth})>[
      for (final source in queuedSources)
        (share: source.share, path: source.path, depth: 0),
    ];
    final visited = <String>{};
    final queued = <String>{
      for (final source in queuedSources)
        jsonEncode([source.share, source.path]),
    };
    final media = <String, NasIndexedMedia>{};
    var head = 0;
    var directories = 0;
    var skipped = 0;
    var pages = 0;
    var truncated = selected.length > queuedSources.length;
    scanLoop:
    while (head < queue.length) {
      if (isCancelled()) break;
      final current = queue[head++];
      final key = jsonEncode([current.share, current.path]);
      if (!visited.add(key)) continue;
      if (directories >= maxDirectories) {
        truncated = true;
        break;
      }
      directories++;
      var offset = 0;
      while (true) {
        if (isCancelled()) break scanLoop;
        if (pages >= maxPages) {
          truncated = true;
          break scanLoop;
        }
        pages++;
        Map<String, dynamic> response;
        try {
          response = await list(current.share, current.path, offset);
        } catch (_) {
          skipped++;
          break;
        }
        final entries = response['entries'] as List<NasEntry>? ?? const [];
        if (isCancelled()) break scanLoop;
        for (final entry in entries) {
          if (!isSafeNasEntryName(entry.name)) continue;
          if (entry.isDirectory) {
            if (current.depth >= maxDepth || entry.name.startsWith('.')) {
              continue;
            }
            final path = current.path.isEmpty
                ? entry.name
                : '${current.path}/${entry.name}';
            final childKey = jsonEncode([current.share, path]);
            if (!visited.contains(childKey) && queued.add(childKey)) {
              if (queued.length > maxDirectories) {
                queued.remove(childKey);
                truncated = true;
                continue;
              }
              queue.add((
                share: current.share,
                path: path,
                depth: current.depth + 1,
              ));
            }
            continue;
          }
          final name = entry.name.toLowerCase();
          if (!const {
            '.jpg',
            '.jpeg',
            '.png',
            '.gif',
            '.webp',
            '.bmp',
            '.heic',
            '.heif',
            '.mp4',
            '.mov',
            '.mkv',
            '.m4v',
            '.webm',
            '.avi',
            '.3gp',
          }.any(name.endsWith)) {
            continue;
          }
          final path = current.path.isEmpty
              ? entry.name
              : '${current.path}/${entry.name}';
          final id = jsonEncode([
            current.share,
            path,
            entry.size,
            entry.modified.millisecondsSinceEpoch,
          ]);
          if (!media.containsKey(id) && media.length >= maxItems) {
            truncated = true;
            break scanLoop;
          }
          media.putIfAbsent(
            id,
            () =>
                NasIndexedMedia(share: current.share, path: path, entry: entry),
          );
        }
        if (media.length >= maxItems) {
          truncated |= head < queue.length;
          break scanLoop;
        }
        final next = response['nextOffset'];
        if (next is num) {
          final nextOffset = next.toInt();
          if (nextOffset <= offset) {
            truncated = true;
            break;
          }
          offset = nextOffset;
          continue;
        }
        if (response['truncated'] == true) truncated = true;
        break;
      }
    }
    return NasMediaScanResult(
      items: media.values.toList(growable: false),
      visitedDirectories: directories,
      truncated: truncated,
      skippedDirectories: skipped,
    );
  }
}
