import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/services.dart';
import 'package:nas_client/preview_requests.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('Many grid tiles issue at most two concurrent requests', () async {
    final queue = PreviewRequestQueue();
    final gates = List.generate(8, (_) => Completer<Map<String, dynamic>>());
    var started = 0;
    final requests = [
      for (final gate in gates)
        queue.run(() {
          started++;
          return gate.future;
        }, isCurrent: () => true),
    ];
    expect(started, 2);
    for (var i = 0; i < gates.length; i++) {
      gates[i].complete({'thumbnail': '$i.jpg'});
      await Future<void>.delayed(Duration.zero);
      expect(started, (i + 3).clamp(0, gates.length));
    }
    expect((await Future.wait(requests)).length, 8);
  });

  test('Tiles scrolled away never start their queued NAS read', () async {
    final queue = PreviewRequestQueue(parallel: 1);
    final first = Completer<Map<String, dynamic>>();
    final a = queue.run(() => first.future, isCurrent: () => true);
    var visible = true, contactedNas = false;
    final b = queue.run(() async {
      contactedNas = true;
      return {};
    }, isCurrent: () => visible);
    visible = false;
    first.complete({});
    await a;
    expect(await b, isEmpty);
    expect(contactedNas, isFalse);
  });

  test(
    'An upload pauses queued network reads and resumes after failure',
    () async {
      final queue = PreviewRequestQueue();
      queue.pause();
      var started = false;
      final request = queue.run(() async {
        started = true;
        return {};
      }, isCurrent: () => true);
      await Future<void>.delayed(Duration.zero);
      expect(started, isFalse);
      queue.resume();
      await request;
      expect(started, isTrue);
      await expectLater(
        queue.run(
          () async => throw StateError('fixture'),
          isCurrent: () => true,
        ),
        throwsStateError,
      );
      expect(await queue.run(() async => {'ok': true}, isCurrent: () => true), {
        'ok': true,
      });
    },
  );

  test('Pending work is bounded when a whole album is built', () async {
    final queue = PreviewRequestQueue(maxQueued: 2)..pause();
    final first = queue.run(() async => {}, isCurrent: () => true);
    final second = queue.run(() async => {}, isCurrent: () => true);
    expect(
      await queue.run(
        () async => throw StateError('must not start'),
        isCurrent: () => true,
      ),
      isEmpty,
    );
    queue.resume();
    await Future.wait([first, second]);
  });

  test(
    'Canceled offscreen tiles release queue capacity for the new viewport',
    () async {
      final queue = PreviewRequestQueue(parallel: 1, maxQueued: 1);
      final blocker = Completer<Map<String, dynamic>>();
      final active = queue.run(() => blocker.future, isCurrent: () => true);
      var oldVisible = true;
      final old = queue.run(
        () async => throw StateError('offscreen read'),
        isCurrent: () => oldVisible,
      );
      oldVisible = false;
      final current = queue.run(
        () async => {'thumbnail': 'current.jpg'},
        isCurrent: () => true,
      );
      expect(await old, isEmpty);
      blocker.complete({});
      await active;
      expect(await current, {'thumbnail': 'current.jpg'});
    },
  );

  test('Warm cache stays visible while uploads defer cold NAS reads', () async {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    final upload = Completer<Map<String, dynamic>>();
    final reads = <String>[];
    messenger.setMockMethodCallHandler(NasService.channel, (call) async {
      if (call.method == 'uploadSelection') {
        return upload.future;
      }
      if (call.method == 'mediaCachedPreview') {
        final key = (call.arguments as Map)['cacheKey'] as String;
        return key.contains('warm.jpg')
            ? {'thumbnail': 'cached-warm.jpg'}
            : <String, dynamic>{};
      }
      if (call.method == 'mediaPreview') {
        reads.add((call.arguments as Map)['path'] as String);
        return {'thumbnail': 'cold-now-cached.jpg'};
      }
      return null;
    });
    addTearDown(
      () => messenger.setMockMethodCallHandler(NasService.channel, null),
    );
    final service = NasService()
      ..connection = const NasConnection(
        host: '100.64.1.2',
        username: 'fixture',
        password: '',
      );
    NasEntry image(String name) => NasEntry.fromJson({
      'name': name,
      'directory': false,
      'size': 123,
      'modified': 12345,
    });
    final transfer = service.uploadSelection([
      {'source': 'fixture.jpg', 'path': 'fixture.jpg'},
    ]);
    final cold = service.requestPreview(
      'cold.jpg',
      image('cold.jpg'),
      isCurrent: () => true,
    );
    expect(
      await service.requestPreview(
        'warm.jpg',
        image('warm.jpg'),
        isCurrent: () => true,
      ),
      {'thumbnail': 'cached-warm.jpg'},
    );
    expect(reads, isEmpty);
    upload.complete({'saved': 1});
    await transfer;
    expect((await cold)['thumbnail'], 'cold-now-cached.jpg');
    expect(reads, ['cold.jpg']);
  });

  test('A failed upload cannot leave album previews paused', () async {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(NasService.channel, (call) async {
      if (call.method == 'uploadSelection') {
        throw PlatformException(code: 'NAS', message: 'fixture failure');
      }
      if (call.method == 'mediaPreview') {
        return {'thumbnail': 'resumed.jpg'};
      }
      return <String, dynamic>{};
    });
    addTearDown(
      () => messenger.setMockMethodCallHandler(NasService.channel, null),
    );
    final service = NasService();
    await expectLater(
      service.uploadSelection([
        {'source': 'fixture', 'path': 'fixture'},
      ]),
      throwsA(isA<PlatformException>()),
    );
    final entry = NasEntry.fromJson({
      'name': 'fixture.jpg',
      'directory': false,
      'size': 10,
      'modified': 123,
    });
    expect(
      (await service
          .requestPreview('fixture.jpg', entry, isCurrent: () => true)
          .timeout(const Duration(seconds: 2)))['thumbnail'],
      'resumed.jpg',
    );
  });

  test('Source session changes do not reuse a pending request from the old session', () async {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    final old = Completer<Map<String, dynamic>>();
    final sessions = <String>[];
    messenger.setMockMethodCallHandler(NasService.channel, (call) async {
      if (call.method == 'sourcePreview') {
        final session = (call.arguments as Map)['sessionId'] as String;
        sessions.add(session);
        return session == 'old' ? old.future : {'thumbnail': 'new-session.jpg'};
      }
      return null;
    });
    addTearDown(
      () => messenger.setMockMethodCallHandler(NasService.channel, null),
    );
    final service = NasService();
    final entry = NasEntry.fromJson({
      'name': 'fixture.jpg',
      'directory': false,
      'size': 10,
      'modified': 123,
    });
    final pending = service.sourcePreview(
      sessionId: 'old',
      path: 'fixture.jpg',
      entry: entry,
      cacheKey: 'same-file',
    );
    final next = await service.sourcePreview(
      sessionId: 'new',
      path: 'fixture.jpg',
      entry: entry,
      cacheKey: 'same-file',
    );
    expect(next['thumbnail'], 'new-session.jpg');
    expect(sessions, ['old', 'new']);
    old.complete({});
    await pending;
  });

  test(
    'Completed thumbnail paths are revalidated after OS cache eviction',
    () async {
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      var calls = 0;
      messenger.setMockMethodCallHandler(NasService.channel, (call) async {
        if (call.method == 'mediaPreview') {
          calls++;
          return {'thumbnail': 'cache-generation-$calls.jpg'};
        }
        return null;
      });
      addTearDown(
        () => messenger.setMockMethodCallHandler(NasService.channel, null),
      );
      final service = NasService();
      final entry = NasEntry.fromJson({
        'name': 'fixture.jpg',
        'directory': false,
        'size': 10,
        'modified': 123,
      });
      expect(
        (await service.preview('fixture.jpg', entry))['thumbnail'],
        'cache-generation-1.jpg',
      );
      expect(
        (await service.preview('fixture.jpg', entry))['thumbnail'],
        'cache-generation-2.jpg',
      );
      expect(calls, 2);
    },
  );
}
