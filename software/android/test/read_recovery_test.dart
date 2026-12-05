import 'photos_test_nav.dart';

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  for (final remembered in [true, false]) {
    testWidgets(
      'Expired read session preserves folder or requests credentials, remembered=$remembered',
      (tester) async {
        tester.view.physicalSize = const Size(500, 1100);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final messenger =
            TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
        const secure = MethodChannel(
          'plugins.it_nomads.com/flutter_secure_storage',
        );
        messenger.setMockMethodCallHandler(secure, (_) async => null);
        var connects = 0;
        final paths = <String>[];
        final mutations = <String>[];
        messenger.setMockMethodCallHandler(NasService.channel, (c) async {
          if (c.method == 'networkState') return '{"state":"Running"}';
          if (c.method == 'connect') {
            connects++;
            return '{"shares":["TEST"]}';
          }
          if (c.method == 'mount') {
            return jsonEncode({
              'entries': [
                {'name': 'Folder', 'directory': true, 'size': 0, 'modified': 0},
              ],
            });
          }
          if (c.method == 'list') {
            paths.add((c.arguments as Map)['path'] as String);
            if (paths.length == 1) {
              throw PlatformException(
                code: 'NAS',
                message: 'connection error: EOF',
              );
            }
            return jsonEncode({
              'entries': [
                {
                  'name': 'inside.txt',
                  'directory': false,
                  'size': 20,
                  'modified': 0,
                },
              ],
            });
          }
          if ([
            'upload',
            'trash',
            'remove',
            'removeTree',
            'rename',
          ].contains(c.method)) {
            mutations.add(c.method);
          }
          return null;
        });
        addTearDown(() {
          messenger.setMockMethodCallHandler(secure, null);
          messenger.setMockMethodCallHandler(NasService.channel, null);
        });
        await tester.pumpWidget(const NasApp());
        await tester.pumpAndSettle();
        for (final pair in [
          ('IP router', '100.64.1.2'),
          ('Tài khoản SMB', 'fixture'),
          ('Mật khẩu SMB', 'fixture'),
        ]) {
          await tester.enterText(
            find.widgetWithText(TextField, pair.$1),
            pair.$2,
          );
        }
        if (remembered) {
          await tester.ensureVisible(find.text('Nhớ đăng nhập'));
          await tester.tap(find.text('Nhớ đăng nhập'));
          await tester.pumpAndSettle();
        }
        await tester.ensureVisible(
          find.widgetWithText(FilledButton, 'Kết nối NAS'),
        );
        await tester.tap(find.widgetWithText(FilledButton, 'Kết nối NAS'));
        await tester.pumpAndSettle();
        await openFiles(tester);
        await tester.tap(find.text('Folder'));
        await tester.pumpAndSettle();
        expect(connects, remembered ? 2 : 1);
        expect(paths, remembered ? ['Folder', 'Folder'] : ['Folder']);
        expect(mutations, isEmpty);
        if (remembered) {
          expect(find.text('inside.txt'), findsOneWidget);
        } else {
          expect(
            find.widgetWithText(FilledButton, 'Kết nối NAS'),
            findsOneWidget,
          );
        }
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox());
      },
    );
  }
}
