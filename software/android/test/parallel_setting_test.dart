import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/backup_page.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'parallel limit is independent of the backup account and saved immediately',
    (t) async {
      final changes = <int>[];
      var profileWrites = 0;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            if (call.method == 'backupGet') {
              return jsonEncode({
                'parallel': 2,
                'profile': {'id': 'own-fixture', 'hasPassword': true},
                'status': {},
              });
            }
            if (call.method == 'transferParallelSet') {
              changes.add((call.arguments as Map)['count'] as int);
            }
            if (call.method == 'backupSave') {
              profileWrites++;
            }
            return null;
          });
      await t.pumpWidget(const MaterialApp(home: Scaffold(body: BackupPage())));
      await t.pumpAndSettle();
      final control = find.byType(DropdownButton<int>);
      await t.scrollUntilVisible(find.text('Luồng truyền dữ liệu'), 350);
      await t.ensureVisible(control);
      await t.tap(control);
      await t.pumpAndSettle();
      await t.tap(find.text('4 luồng').last);
      await t.pumpAndSettle();
      expect(changes, [4]);
      expect(profileWrites, 0);
      expect(find.text('4 luồng'), findsOneWidget);
      await t.pumpWidget(const SizedBox());
    },
  );
}
