import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/network_startup.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const storage = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final boundaryKey = GlobalKey();

  Future<void> capture(WidgetTester tester, String name) async {
    final output = Platform.environment['KHOANAS_PLAYER_VISUALS'];
    if (output == null) return;
    await tester.pump();
    await tester.runAsync(() async {
      final boundary =
          boundaryKey.currentContext!.findRenderObject()
              as RenderRepaintBoundary;
      final image = await boundary.toImage(pixelRatio: 2);
      final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
      await Directory(output).create(recursive: true);
      await File('$output/$name.png').writeAsBytes(bytes!.buffer.asUint8List());
      image.dispose();
    });
  }

  Future<void> open(
    WidgetTester tester, {
    bool signedOut = false,
    bool session = true,
    String state = 'Starting',
    Completer<String>? pending,
    List<String>? calls,
    bool savedProfile = true,
    bool remote = true,
  }) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    if (Platform.environment['KHOANAS_PLAYER_VISUALS'] != null) {
      await tester.runAsync(() async {
        for (final item in {
          'Roboto': 'roboto-regular.ttf',
          'MaterialIcons': 'MaterialIcons-Regular.otf',
        }.entries) {
          await (FontLoader(item.key)..addFont(
                File(
                  'C:/flutter/bin/cache/artifacts/material_fonts/${item.value}',
                ).readAsBytes().then(ByteData.sublistView),
              ))
              .load();
        }
      });
    }
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(storage, (call) async {
          final key = (call.arguments as Map?)?['key'];
          if (key == 'tailscale-signed-out-v1') return signedOut ? '1' : null;
          return savedProfile
              ? jsonEncode({'host': '100.64.1.2', 'remote': remote})
              : null;
        });
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(NasService.channel, (call) async {
          calls?.add(call.method);
          switch (call.method) {
            case 'networkHasSession':
              return session;
            case 'networkState':
              return pending?.future ?? jsonEncode({'state': state});
            default:
              return null;
          }
        });
    await tester.pumpWidget(
      RepaintBoundary(key: boundaryKey, child: const NasApp()),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    if (Platform.environment['KHOANAS_PLAYER_VISUALS'] != null) {
      await tester.runAsync(
        () => precacheImage(
          const AssetImage('assets/github-avatar.png'),
          tester.element(find.byType(NasHome)),
        ).timeout(const Duration(seconds: 2), onTimeout: () {}),
      );
      await tester.pump();
    }
  }

  Future<void> close(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
    expect(tester.takeException(), null);
  }

  testWidgets('Saved session waits for Running before showing main app', (
    tester,
  ) async {
    final pending = Completer<String>();
    await open(tester, pending: pending);
    expect(find.byType(NetworkStartupView), findsOneWidget);
    expect(find.byTooltip('Trợ giúp'), findsNothing);
    await capture(tester, '05-restoring-tailscale-illustration');
    pending.complete('{"state":"Running"}');
    await tester.pumpAndSettle();
    expect(find.byType(NetworkStartupView), findsNothing);
    expect(find.byTooltip('Trợ giúp'), findsOneWidget);
    await close(tester);
  });

  testWidgets(
    'Signed-out session and fresh install enter immediately without starting network',
    (tester) async {
      for (final signedOut in [true, false]) {
        final calls = <String>[];
        await open(
          tester,
          signedOut: signedOut,
          session: signedOut,
          calls: calls,
        );
        await tester.pumpAndSettle();
        expect(find.byTooltip('Trợ giúp'), findsOneWidget);
        expect(calls, isNot(contains('networkStart')));
        await close(tester);
      }
    },
  );

  testWidgets(
    'Expired login enters immediately; session restores even without SMB profile',
    (tester) async {
      final calls = <String>[];
      await open(
        tester,
        state: 'NeedsLogin',
        savedProfile: false,
        calls: calls,
      );
      await tester.pumpAndSettle();
      expect(calls, contains('networkStart'));
      expect(find.byTooltip('Trợ giúp'), findsOneWidget);
      expect(find.text('Cần đăng nhập'), findsOneWidget);
      await close(tester);
    },
  );

  testWidgets('LAN profile skips Tailscale startup', (tester) async {
    final calls = <String>[];
    await open(tester, remote: false, calls: calls);
    await tester.pumpAndSettle();
    expect(find.byTooltip('Trợ giúp'), findsOneWidget);
    expect(calls, isNot(contains('networkStart')));
    await close(tester);
  });

  testWidgets(
    'Slow network exposes recovery after 20 seconds; late reply cannot reopen gate',
    (tester) async {
      final pending = Completer<String>();
      final calls = <String>[];
      await open(tester, pending: pending, calls: calls);
      await tester.pump(const Duration(seconds: 21));
      await tester.pump();
      expect(find.text('Chưa kết nối được Tailscale'), findsOneWidget);
      await capture(tester, '06-tailscale-recovery-illustration');
      expect(calls.where((method) => method == 'networkState').length, 1);
      await tester.tap(find.text('Vào ứng dụng'));
      await tester.pumpAndSettle();
      expect(find.byTooltip('Trợ giúp'), findsOneWidget);
      pending.complete('{"state":"Running"}');
      await tester.pump();
      expect(find.byType(NetworkStartupView), findsNothing);
      await close(tester);
    },
  );

  test(
    'Repeated network starts and status reads coalesce pending native calls',
    () async {
      final start = Completer<void>(), status = Completer<String>();
      var starts = 0, reads = 0;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            if (call.method == 'networkStart') {
              starts++;
              await start.future;
              return null;
            }
            if (call.method == 'networkState') {
              reads++;
              return status.future;
            }
            return null;
          });
      final service = NasService();
      final first = service.startNetwork(), second = service.startNetwork();
      final one = service.networkState(), two = service.networkState();
      start.complete();
      status.complete('{"state":"Running"}');
      await Future.wait([first, second, one, two]);
      expect(starts, 1);
      expect(reads, 1);
    },
  );
}
