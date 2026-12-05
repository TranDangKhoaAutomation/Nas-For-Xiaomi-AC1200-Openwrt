import 'photos_test_nav.dart';

import 'package:nas_client/photos_home.dart';

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/file_browser.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('Late native connection cannot restore a canceled session', () async {
    final pending = Completer<String>();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          NasService.channel,
          (call) async => call.method == 'connect' ? pending.future : null,
        );
    final service = NasService();
    final connection = service.connect(
      const NasConnection(
        host: '192.168.1.1',
        username: 'fixture',
        password: 'fixture',
        remote: false,
      ),
    );
    final result = expectLater(connection, throwsStateError);
    await service.cancelConnection();
    pending.complete('{"shares":["PHOTOS"]}');
    await result;
    expect(service.isConnected, false);
  });

  Future<Completer<String>> startPending(
    WidgetTester tester,
    List<String> calls, {
    String mountResult = '{"entries":[]}',
    Future<String> Function(String)? listing,
    Future<String> Function()? retryConnect,
  }) async {
    tester.view.physicalSize = const Size(400, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final pending = Completer<String>();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
          (_) async => null,
        );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(NasService.channel, (call) async {
          calls.add(call.method);
          if (call.method == 'networkState') return '{"state":"Running"}';
          if (call.method == 'connect') {
            if (retryConnect != null &&
                calls.where((c) => c == 'connect').length > 1) {
              return retryConnect();
            }
            return pending.future;
          }
          if (call.method == 'mount') return mountResult;
          if (call.method == 'list' && listing != null) {
            return listing((call.arguments as Map)['path'] as String);
          }
          return null;
        });
    await tester.pumpWidget(const NasApp());
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'IP router'),
      '100.64.1.2',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Tài khoản SMB'),
      'fixture',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Mật khẩu SMB'),
      'fixture',
    );
    final connect = find.widgetWithText(FilledButton, 'Kết nối NAS');
    await tester.ensureVisible(connect);
    await tester.pumpAndSettle();
    await tester.tap(connect);
    await tester.pump();
    return pending;
  }

  testWidgets('Stalled NAS has Cancel and exits after an overall deadline', (
    tester,
  ) async {
    final calls = <String>[];
    final pending = await startPending(tester, calls);
    expect(find.text('Hủy kết nối'), findsOneWidget);
    await tester.pump(const Duration(seconds: 36));
    await tester.pump();
    expect(find.textContaining('35 giây'), findsOneWidget);
    expect(find.text('Hủy kết nối'), findsNothing);
    expect(calls, contains('cancelConnection'));
    pending.complete('{"shares":["PHOTOS"]}');
    await tester.pump();
    expect(calls.where((c) => c == 'mount'), isEmpty);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('One connection button changes to Disconnect and back', (
    tester,
  ) async {
    final calls = <String>[];
    final pending = await startPending(tester, calls);
    pending.complete('{"shares":["PHOTOS"]}');
    await tester.pumpAndSettle();
    await openManage(tester, 'Kết nối NAS');
    await tester.pumpAndSettle();
    final disconnect = find.widgetWithText(FilledButton, 'Ngắt kết nối');
    await tester.ensureVisible(disconnect);
    await tester.pumpAndSettle();
    expect(disconnect, findsOneWidget);
    expect(find.text('Kết nối NAS'), findsNothing);
    expect(find.text('Ngắt kết nối NAS'), findsNothing);
    await tester.tap(disconnect);
    await tester.pumpAndSettle();
    expect(calls.where((call) => call == 'disconnect'), hasLength(1));
    expect(find.widgetWithText(FilledButton, 'Kết nối NAS'), findsOneWidget);
    expect(find.text('Ngắt kết nối'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
    'A transient connection failure retries and opens the share without another tap',
    (tester) async {
      final calls = <String>[];
      final pending = await startPending(
        tester,
        calls,
        retryConnect: () async => '{"shares":["PHOTOS"]}',
      );
      pending.completeError(
        PlatformException(
          code: 'NAS',
          message: 'connection error: read tcp: i/o timeout',
        ),
      );
      await tester.pumpAndSettle();
      expect(calls.where((c) => c == 'connect'), hasLength(2));
      expect(calls.where((c) => c == 'mount'), hasLength(1));
      await openFiles(tester);
      expect(find.byType(NasFileBrowser), findsOneWidget);
      expect(find.textContaining('i/o timeout'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Android Back clears selection and returns to Photos at the share root',
    (tester) async {
      final pending = await startPending(
        tester,
        [],
        mountResult: '{"entries":[{"name":"one.txt","directory":false,"size":1,"modified":0}]}',
      );
      pending.complete('{"shares":["PHOTOS"]}');
      await tester.pumpAndSettle();
      await openFiles(tester);
      await tester.longPress(find.text('one.txt'));
      await tester.pumpAndSettle();
      expect(find.text('1 đã chọn'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(NasFileBrowser), findsOneWidget);
      expect(find.text('1 đã chọn'), findsNothing);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(NasPhotosHome), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets('Cancel releases spinner and ignores a late successful reply', (
    tester,
  ) async {
    final calls = <String>[];
    final pending = await startPending(tester, calls);
    await tester.tap(find.text('Hủy kết nối'));
    await tester.pump();
    await tester.pump();
    expect(find.text('Đã hủy kết nối NAS.'), findsOneWidget);
    expect(find.text('Hủy kết nối'), findsNothing);
    pending.complete('{"shares":["PHOTOS"]}');
    await tester.pump();
    expect(calls.where((c) => c == 'mount'), isEmpty);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
    'Android Back closes dialogs, then goes up one folder without exiting or duplicating requests',
    (tester) async {
      const root =
          '{"entries":[{"name":"Album","directory":true,"size":0,"modified":0}]}';
      const album =
          '{"entries":[{"name":"Day","directory":true,"size":0,"modified":0}]}';
      final paths = <String>[];
      Completer<String>? pendingUp;
      final pending = await startPending(
        tester,
        [],
        mountResult: root,
        listing: (path) async {
          paths.add(path);
          if (path == 'Album') return pendingUp?.future ?? Future.value(album);
          return path.isEmpty ? root : '{"entries":[]}';
        },
      );
      pending.complete('{"shares":["PHOTOS"]}');
      await tester.pumpAndSettle();
      await openFiles(tester);
      await tester.tap(find.text('Album'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Day'));
      await tester.pumpAndSettle();
      NasFileBrowser browser() => tester.widget(find.byType(NasFileBrowser));
      expect(browser().path, 'Album/Day');
      await tester.tap(find.byTooltip('Trợ giúp'));
      await tester.pumpAndSettle();
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsNothing);
      expect(browser().path, 'Album/Day');
      expect(paths, ['Album', 'Album/Day']);
      pendingUp = Completer<String>();
      await tester.binding.handlePopRoute();
      await tester.pump();
      await tester.binding.handlePopRoute();
      await tester.pump();
      expect(paths, ['Album', 'Album/Day', 'Album']);
      expect(browser().path, 'Album/Day');
      pendingUp.complete(album);
      await tester.pumpAndSettle();
      expect(browser().path, 'Album');
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(browser().path, isEmpty);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(NasPhotosHome), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
