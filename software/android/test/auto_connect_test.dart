import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/photos_home.dart';
import 'package:nas_client/smb_service.dart';

import 'photos_test_nav.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  const storage = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final calls = <String>[];
  Future<void> open(
    WidgetTester t, {
    bool remote = true,
    bool signedOut = false,
    String password = 'fixture',
    String? link,
    Completer<String>? network,
    String state = 'Running',
  }) async {
    calls.clear();
    t.view.physicalSize = const Size(400, 1000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    messenger.setMockMethodCallHandler(storage, (c) async {
      final key = (c.arguments as Map?)?['key'];
      if (c.method != 'read') return null;
      if (key == 'connection-v2') {
        return jsonEncode({
          'host': remote ? '100.64.1.2' : '192.168.1.1',
          'user': 'fixture',
          'password': password,
          'remote': remote,
          'share': 'PHOTOS',
        });
      }
      if (key == 'tailscale-signed-out-v1') return signedOut ? '1' : null;
      return null;
    });
    messenger.setMockMethodCallHandler(NasService.channel, (c) async {
      calls.add(c.method);
      switch (c.method) {
        case 'networkHasSession':
          return true;
        case 'networkState':
          return network?.future ?? jsonEncode({'state': state});
        case 'initialLink':
          return link;
        case 'connect':
          expect(
            (c.arguments as Map)['host'],
            remote ? '100.64.1.2' : '192.168.1.1',
          );
          expect((c.arguments as Map)['password'], 'fixture');
          return jsonEncode({
            'shares': ['PHOTOS'],
          });
        case 'mount':
          return jsonEncode({'entries': []});
        default:
          return null;
      }
    });
    await t.pumpWidget(const NasApp());
    await t.pump();
    await t.pump(const Duration(milliseconds: 50));
  }

  tearDown(() {
    messenger.setMockMethodCallHandler(storage, null);
    messenger.setMockMethodCallHandler(NasService.channel, null);
  });
  Future<void> close(WidgetTester t) async {
    await t.pumpWidget(const SizedBox());
    await t.pump();
    expect(t.takeException(), isNull);
  }

  testWidgets(
    'remembered LAN profile connects and mounts without button press',
    (t) async {
      await open(t, remote: false);
      await t.pumpAndSettle();
      expect(find.byType(NasPhotosHome), findsOneWidget);
      expect(calls.where((c) => c == 'connect'), hasLength(1));
      expect(calls, isNot(contains('networkStart')));
      await close(t);
    },
  );
  testWidgets(
    'remote connection waits for Tailscale then connects once despite polls',
    (t) async {
      final pending = Completer<String>();
      await open(t, network: pending);
      expect(calls, isNot(contains('connect')));
      pending.complete('{"state":"Running"}');
      await t.pumpAndSettle();
      expect(find.byType(NasPhotosHome), findsOneWidget);
      await t.pump(const Duration(seconds: 9));
      await t.pumpAndSettle();
      expect(calls.where((c) => c == 'connect'), hasLength(1));
      await close(t);
    },
  );
  testWidgets('missing saved password never attempts an empty login', (
    t,
  ) async {
    await open(t, password: '');
    await t.pumpAndSettle();
    expect(calls, isNot(contains('connect')));
    expect(find.text('Kết nối NAS'), findsOneWidget);
    await close(t);
  });
  testWidgets('signed out and NeedsLogin remain on setup without NAS login', (
    t,
  ) async {
    await open(t, signedOut: true);
    await t.pumpAndSettle();
    await t.pump(const Duration(seconds: 4));
    expect(calls, isNot(contains('connect')));
    await close(t);
    await open(t, state: 'NeedsLogin');
    await t.pumpAndSettle();
    expect(calls, isNot(contains('connect')));
    await close(t);
  });
  testWidgets(
    'incoming NAS link still requires review and cancels saved auto login',
    (t) async {
      await open(t, link: 'smb://100.64.9.9/Other');
      await t.pumpAndSettle();
      expect(calls, isNot(contains('connect')));
      expect(find.textContaining('Kiểm tra rồi nhấn Kết nối'), findsOneWidget);
      await close(t);
    },
  );
  testWidgets('manual disconnect does not reconnect on timer or resume', (
    t,
  ) async {
    await open(t);
    await t.pumpAndSettle();
    await openManage(t, 'Kết nối NAS');
    await t.pumpAndSettle();
    final button = find.widgetWithText(FilledButton, 'Ngắt kết nối');
    await t.ensureVisible(button);
    await t.tap(button);
    await t.pumpAndSettle();
    await t.pump(const Duration(seconds: 9));
    await t.pumpAndSettle();
    expect(calls.where((c) => c == 'connect'), hasLength(1));
    await close(t);
  });
}
