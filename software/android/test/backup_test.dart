import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/backup_page.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  test(
    'Saved NAS credentials are reused only for the same host, user and route',
    () {
      final saved = <String, dynamic>{
        'host': '192.168.1.1',
        'user': 'fixture',
        'remote': false,
        'password': 'fixture-only',
      };
      expect(
        rememberedBackupPassword(saved, '192.168.1.1', 'fixture', false),
        'fixture-only',
      );
      expect(
        rememberedBackupPassword(saved, '192.168.1.2', 'fixture', false),
        '',
      );
      expect(
        rememberedBackupPassword(saved, '192.168.1.1', 'another', false),
        '',
      );
      expect(
        rememberedBackupPassword(saved, '192.168.1.1', 'fixture', true),
        '',
      );
    },
  );
  testWidgets(
    'Backup defaults off, scopes folders and saves editable settings before running',
    (tester) async {
      tester.view.physicalSize = const Size(360, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final calls = <String>[];
      Map<String, dynamic>? saved;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            calls.add(call.method);
            switch (call.method) {
              case 'backupGet':
                return jsonEncode({'profile': {}, 'status': {}});
              case 'backupPickFolder':
                return {'uri': 'content://test/tree/camera', 'name': 'Camera'};
              case 'backupSave':
                saved = jsonDecode(
                  (call.arguments as Map)['profile'] as String,
                ) as Map<String, dynamic>;
                return null;
              default:
                return null;
            }
          });
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: const BackupPage(
              host: '192.168.1.1',
              user: 'nas',
              share: 'PHOTOS',
              remote: false,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Tự sao lưu đang tắt'), findsOneWidget);
      expect(calls, ['backupGet']);
      final run = find.widgetWithText(FilledButton, 'Sao lưu ngay');
      expect(tester.widget<FilledButton>(run).onPressed, isNull);
      expect(find.text('Toàn bộ ảnh và video'), findsOneWidget);
      await tester.ensureVisible(find.byType(DropdownButtonFormField<String>));
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Thư mục tự chọn').last);
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView), const Offset(0, 500));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Thêm thư mục'));
      await tester.pumpAndSettle();
      expect(find.text('Camera'), findsOneWidget);
      final password = find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == 'Mật khẩu SMB',
      );
      await tester.ensureVisible(password);
      await tester.enterText(password, 'fixture-password-not-a-real-secret');
      final save = find.widgetWithText(FilledButton, 'Lưu thiết lập');
      await tester.ensureVisible(save);
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(saved?['enabled'], false);
      expect(saved?['continuous'], true);
      expect(saved?['wifi'], true);
      expect(saved?['sourceMode'], 'folders');
      expect(saved?['sources'], [
        {'uri': 'content://test/tree/camera', 'name': 'Camera'},
      ]);
      expect(saved?['share'], 'PHOTOS');
      expect(saved?['password'], 'fixture-password-not-a-real-secret');
      expect(calls.where((c) => c == 'backupRun'), isEmpty);
      expect(calls.where((c) => c == 'backupContinuousStart'), isEmpty);
      expect(tester.widget<TextField>(password).controller?.text, '');
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Whole library requests permission only on tap and reports partial access honestly',
    (tester) async {
      tester.view.physicalSize = const Size(400, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var granted = false;
      Map<String, dynamic>? saved;
      final calls = <String>[];
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            calls.add(call.method);
            if (call.method == 'backupGet') {
              return jsonEncode({
                'profile': {},
                'status': {
                  'mediaAccess': {
                    'images': granted ? 'partial' : 'none',
                    'videos': granted ? 'partial' : 'none',
                  },
                },
              });
            }
            if (call.method == 'backupMediaPermission') granted = true;
            if (call.method == 'backupSave') {
              saved = jsonDecode(
                (call.arguments as Map)['profile'] as String,
              ) as Map<String, dynamic>;
            }
            return null;
          });
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: BackupPage(
              host: '192.168.1.1',
              user: 'nas',
              share: 'PHOTOS',
              remote: false,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(calls, ['backupGet']);
      final grant = find.text('Cấp quyền ảnh và video');
      await tester.ensureVisible(grant);
      await tester.tap(grant);
      await tester.pumpAndSettle();
      expect(calls.where((c) => c == 'backupMediaPermission'), hasLength(1));
      expect(find.textContaining('Chỉ các mục được cấp quyền'), findsOneWidget);
      expect(find.textContaining('Đã cấp quyền toàn bộ'), findsNothing);
      final password = find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == 'Mật khẩu SMB',
      );
      await tester.ensureVisible(password);
      await tester.enterText(password, 'fixture-only');
      final save = find.widgetWithText(FilledButton, 'Lưu thiết lập');
      await tester.ensureVisible(save);
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(saved?['sourceMode'], 'library');
      expect(saved?['sources'], isEmpty);
      expect(saved?['enabled'], false);
      expect(calls.where((c) => c == 'backupContinuousStart'), isEmpty);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Existing scheduled backup stays scheduled until continuous mode is explicitly saved',
    (tester) async {
      tester.view.physicalSize = const Size(400, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final calls = <String>[];
      Map<String, dynamic>? saved;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            calls.add(call.method);
            if (call.method == 'backupGet') {
              return jsonEncode({
                'profile': {
                  'id': 'existing',
                  'host': '192.168.1.1',
                  'user': 'fixture',
                  'share': 'PHOTOS',
                  'enabled': true,
                  'hasPassword': true,
                  'sources': [
                    {'uri': 'content://fixture/tree/camera', 'name': 'Camera'},
                  ],
                },
                'status': {},
              });
            }
            if (call.method == 'backupSave') {
              saved = jsonDecode(
                (call.arguments as Map)['profile'] as String,
              ) as Map<String, dynamic>;
            }
            return null;
          });
      await tester.pumpWidget(
        const MaterialApp(home: Scaffold(body: BackupPage())),
      );
      await tester.pumpAndSettle();
      expect(calls.where((c) => c == 'backupContinuousStart'), isEmpty);
      await tester.ensureVisible(find.text('Thiết lập sao lưu'));
      await tester.tap(find.text('Thiết lập sao lưu'));
      await tester.pumpAndSettle();
      final mode = find.byType(DropdownButtonFormField<bool>);
      await tester.ensureVisible(mode);
      await tester.pumpAndSettle();
      expect(
        tester.widget<DropdownButtonFormField<bool>>(mode).initialValue,
        false,
      );
      await tester.tap(mode);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Khi có ảnh mới').last);
      await tester.pumpAndSettle();
      final save = find.widgetWithText(FilledButton, 'Lưu thiết lập');
      await tester.ensureVisible(save);
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(saved?['enabled'], true);
      expect(saved?['continuous'], true);
      expect(calls.where((c) => c == 'backupContinuousStart'), hasLength(1));
      expect(
        calls.indexOf('backupSave'),
        lessThan(calls.indexOf('backupContinuousStart')),
      );
      final stop = find.widgetWithText(SwitchListTile, 'Tự động sao lưu');
      await tester.drag(find.byType(ListView), const Offset(0, 2500));
      await tester.pumpAndSettle();
      await tester.ensureVisible(stop);
      await tester.tap(stop);
      await tester.pumpAndSettle();
      expect(calls.where((c) => c == 'backupStop'), hasLength(1));
      await tester.pumpWidget(const SizedBox());
    },
  );
}
