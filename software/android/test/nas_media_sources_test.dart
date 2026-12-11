import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/nas_media_sources.dart';
import 'package:nas_client/smb_service.dart';

NasEntry _entry(String name, {bool directory = false, int size = 10}) =>
    NasEntry.fromJson({
      'name': name,
      'directory': directory,
      'size': size,
      'modified': 1796342400,
    });

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const secure = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  tearDown(() {
    messenger.setMockMethodCallHandler(secure, null);
    messenger.setMockMethodCallHandler(NasService.channel, null);
  });

  test('NAS source paths normalize separators and reject traversal', () {
    expect(normalizeNasPath(r'//Photos\\./2026//Trips/'), 'Photos/2026/Trips');
    expect(() => normalizeNasPath('../secret'), throwsFormatException);
    expect(
      () => NasMediaSource.fromJson({'share': '../share', 'path': ''}),
      throwsFormatException,
    );
  });

  test(
    'Selected NAS sources persist by endpoint without storing credentials',
    () async {
      final records = <String, String>{};
      messenger.setMockMethodCallHandler(secure, (call) async {
        final args = call.arguments as Map;
        if (call.method == 'read') return records[args['key']];
        if (call.method == 'write') {
          records[args['key'] as String] = args['value'] as String;
        }
        return null;
      });
      final service = NasService()
        ..connection = const NasConnection(
          host: '100.64.0.2',
          username: 'viewer',
          password: '',
          remote: true,
        );
      final store = NasMediaSourceStore(service);
      await store.save([
        const NasMediaSource(share: 'PHOTOS', path: 'Camera'),
        const NasMediaSource(share: 'PHOTOS', path: r'Camera\\'),
        const NasMediaSource(share: 'ARCHIVE'),
      ]);
      expect(await store.load(), [
        const NasMediaSource(share: 'PHOTOS', path: 'Camera'),
        const NasMediaSource(share: 'ARCHIVE'),
      ]);
      expect(
        records[NasMediaSourceStore.storageKey],
        isNot(contains('secret')),
      );
      service.connection = const NasConnection(
        host: '100.64.0.2',
        username: 'other-user',
        password: '',
        remote: true,
      );
      expect(await store.load(), isEmpty);
    },
  );

  test(
    'queued saves keep the identity captured before awaiting storage',
    () async {
      final blockedRead = Completer<void>();
      final records = <String, String>{};
      messenger.setMockMethodCallHandler(secure, (call) async {
        final args = call.arguments as Map;
        if (call.method == 'read') {
          await blockedRead.future;
          return records[args['key']];
        }
        if (call.method == 'write') {
          records[args['key'] as String] = args['value'] as String;
        }
        return null;
      });
      final service = NasService()
        ..connection = const NasConnection(
          host: 'nas-a',
          username: 'viewer',
          password: '',
          remote: false,
        );
      final store = NasMediaSourceStore(service);
      final saving = store.save(const [NasMediaSource(share: 'PHOTOS')]);
      service.connection = const NasConnection(
        host: 'nas-b',
        username: 'viewer',
        password: '',
        remote: false,
      );
      blockedRead.complete();
      await saving;
      final saved = jsonDecode(records[NasMediaSourceStore.storageKey]!) as Map;
      expect(saved.keys.single, contains('nas-a'));
    },
  );

  test('NAS scanner visits only selected roots, ignores hidden folders, dedupes and bounds work', () async {
    final requests = <String>[];
    final scanner = NasMediaScanner(maxDirectories: 10, maxItems: 10);
    final result = await scanner.scan(
      sources: const [NasMediaSource(share: 'PHOTOS', path: 'Camera')],
      list: (share, path, offset) async {
        requests.add('$share/$path');
        return {
          'entries': switch (path) {
            'Camera' => [
              _entry('2026', directory: true),
              _entry('.internal', directory: true),
              _entry('../outside.jpg'),
              _entry(r'bad\name.jpg'),
              _entry('readme.txt'),
            ],
            'Camera/2026' => [_entry('a.jpg'), _entry('b.mp4')],
            _ => <NasEntry>[],
          },
          'truncated': false,
        };
      },
      isCancelled: () => false,
    );
    expect(requests, ['PHOTOS/Camera', 'PHOTOS/Camera/2026']);
    expect(result.items.map((item) => item.path), [
      'Camera/2026/a.jpg',
      'Camera/2026/b.mp4',
    ]);
    expect(result.visitedDirectories, 2);
    expect(result.truncated, isFalse);
    expect(isSafeNasEntryName('../outside.jpg'), isFalse);
    expect(safeBackupFilename('../escaped.jpg', 'hashed.jpg'), 'hashed.jpg');
    expect(safeBackupFilename(r'C:\secret.jpg', 'hashed.jpg'), 'hashed.jpg');
    expect(safeBackupFilename('NUL.jpg', 'hashed.jpg'), 'hashed.jpg');
    expect(safeBackupFilename('IMG_1001.jpg', 'hashed.jpg'), 'IMG_1001.jpg');
  });

  test(
    'NAS scanner enforces directory and item caps and exits on cancellation',
    () async {
      final scanner = NasMediaScanner(maxDirectories: 2, maxItems: 1);
      var calls = 0;
      final limited = await scanner.scan(
        sources: const [
          NasMediaSource(share: 'A'),
          NasMediaSource(share: 'B'),
        ],
        list: (share, path, offset) async {
          calls++;
          return {
            'entries': [_entry('$share.jpg'), _entry('${share}2.jpg')],
            'truncated': false,
          };
        },
        isCancelled: () => false,
      );
      expect(calls, 1);
      expect(limited.items, hasLength(1));
      expect(limited.truncated, isTrue);

      calls = 0;
      final directoryLimited = await NasMediaScanner(maxDirectories: 1).scan(
        sources: const [NasMediaSource(share: 'A')],
        list: (share, path, offset) async {
          calls++;
          return {
            'entries': [
              _entry('one', directory: true),
              _entry('two', directory: true),
            ],
            'truncated': false,
          };
        },
        isCancelled: () => false,
      );
      expect(calls, 1);
      expect(directoryLimited.visitedDirectories, 1);
      expect(directoryLimited.truncated, isTrue);

      final stopped = await scanner.scan(
        sources: const [NasMediaSource(share: 'A')],
        list: (share, path, offset) async => {
          'entries': [_entry('ignored.jpg')],
        },
        isCancelled: () => true,
      );
      expect(stopped.items, isEmpty);
      expect(stopped.visitedDirectories, 0);
    },
  );

  test(
    'NAS scanner paginates selected folders past the first 500 entries',
    () async {
      final offsets = <int>[];
      final result = await NasMediaScanner(maxItems: 2500).scan(
        sources: const [NasMediaSource(share: 'ALBUMS', path: 'Trips')],
        list: (share, path, offset) async {
          offsets.add(offset);
          final count = offset == 1000 ? 93 : 500;
          return {
            'entries': List.generate(
              count,
              (index) => _entry('photo-${offset + index}.jpg'),
            ),
            'nextOffset': offset == 1000 ? null : offset + count,
            'truncated': offset != 1000,
          };
        },
        isCancelled: () => false,
      );
      expect(offsets, [0, 500, 1000]);
      expect(result.items, hasLength(1093));
      expect(result.truncated, isFalse);
    },
  );

  test(
    'source wrappers use separate token and preserve bounded response state',
    () async {
      final calls = <MethodCall>[];
      messenger.setMockMethodCallHandler(NasService.channel, (call) async {
        calls.add(call);
        return switch (call.method) {
          'sourceStart' => 'opaque-token',
          'sourceList' => jsonEncode({
            'entries': [
              {
                'name': 'a.jpg',
                'path': 'Folder/a.jpg',
                'directory': false,
                'size': 4,
                'modified': 10,
              },
            ],
            'truncated': false,
            'nextOffset': 500,
          }),
          _ => null,
        };
      });
      final service = NasService();
      final token = await service.startMediaSource('PHOTOS');
      final result = await service.listMediaSource(
        token,
        'Folder',
        offset: 500,
      );
      expect(token, 'opaque-token');
      expect(calls[0].arguments, {'share': 'PHOTOS'});
      expect(calls[1].arguments, {
        'sessionId': token,
        'path': 'Folder',
        'offset': 500,
        'limit': 500,
      });
      expect((result['entries'] as List<NasEntry>).single.name, 'a.jpg');
      expect(result['truncated'], isFalse);
      expect(result['nextOffset'], 500);
      await service.stopMediaSource(token);
      expect(calls.last.arguments, {'sessionId': token});
    },
  );
}
