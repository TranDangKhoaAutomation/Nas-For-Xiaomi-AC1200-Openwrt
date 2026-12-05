import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/backup_page.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'recheck requires confirmation, keeps history and sends one native request',
    (t) async {
      var requests = 0;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (c) async {
            if (c.method == 'backupRecheck') {
              requests++;
              return null;
            }
            if (c.method == 'backupGet') {
              return jsonEncode({
                'profile': {
                  'id': 'fixture',
                  'host': '100.64.1.2',
                  'user': 'fixture',
                  'share': 'PHOTOS',
                  'path': 'Backup',
                  'enabled': true,
                  'continuous': true,
                  'hasPassword': true,
                  'sourceMode': 'library',
                },
                'status': {'running': false},
                'completed': {'count': 700, 'items': []},
              });
            }
            return null;
          });
      t.view.physicalSize = const Size(400, 1000);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      await t.pumpWidget(const MaterialApp(home: Scaffold(body: BackupPage())));
      await t.pumpAndSettle();
      final button = find.text('Sao lưu lại từ đầu');
      await t.ensureVisible(button);
      await t.tap(button);
      await t.pumpAndSettle();
      expect(find.textContaining('Gửi bù bản đã xóa trên NAS'), findsOneWidget);
      expect(requests, 0);
      await t.tap(find.text('Hủy'));
      await t.pumpAndSettle();
      expect(requests, 0);
      await t.tap(button);
      await t.pumpAndSettle();
      await t.tap(find.text('Kiểm tra và sao lưu lại'));
      await t.pumpAndSettle();
      expect(requests, 1);
      expect(find.text('700 tệp đã ghi nhận'), findsOneWidget);
      await t.pumpWidget(const SizedBox());
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, null);
    },
  );
}
