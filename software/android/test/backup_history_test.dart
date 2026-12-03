import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/backup_history.dart';
import 'package:nas_client/backup_page.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  test(
    'Capture date takes priority; missing capture date is labeled as modified',
    () {
      final taken = DateTime(2021, 4, 12, 12).millisecondsSinceEpoch;
      final modified = DateTime(2026, 12, 3, 12).millisecondsSinceEpoch;
      expect(
        backupMediaDate({'taken': taken, 'modified': modified}),
        startsWith('Chụp/quay: 12/04/2021'),
      );
      expect(
        backupMediaDate({'taken': 0, 'modified': modified}),
        startsWith('Sửa: 03/12/2026'),
      );
      expect(backupMediaDate({}), 'Chưa có thông tin ngày');
    },
  );

  testWidgets(
    'History distinguishes completed media without starting or changing backup',
    (tester) async {
      final calls = <String>[];
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            calls.add(call.method);
            return call.method == 'backupGet'
                ? jsonEncode({
                    'profile': {},
                    'status': {},
                    'completed': {
                      'count': 2,
                      'items': [
                        {
                          'name': 'anh-mau.jpg',
                          'path': 'Photos/anh_revision.jpg',
                          'size': 2000,
                          'taken': DateTime(
                            2021,
                            4,
                            12,
                            12,
                          ).millisecondsSinceEpoch,
                        },
                        {
                          'name': 'video-mau.mp4',
                          'path': 'Photos/video_revision.mp4',
                          'size': 9000,
                          'modified': DateTime(
                            2020,
                            5,
                            11,
                            12,
                          ).millisecondsSinceEpoch,
                        },
                      ],
                    },
                  })
                : null;
          });
      await tester.pumpWidget(
        const MaterialApp(home: Scaffold(body: BackupPage())),
      );
      await tester.pumpAndSettle();
      expect(find.text('2 tệp đã ghi nhận'), findsOneWidget);
      await tester.tap(find.text('Đã sao lưu'));
      await tester.pumpAndSettle();
      expect(find.text('anh-mau.jpg'), findsOneWidget);
      expect(find.textContaining('Chụp/quay: 12/04/2021'), findsOneWidget);
      expect(find.textContaining('Sửa: 11/05/2020'), findsOneWidget);
      await tester.tap(find.text('anh-mau.jpg'));
      await tester.pumpAndSettle();
      expect(find.text('Photos/anh_revision.jpg'), findsOneWidget);
      expect(calls.toSet(), {'backupGet'});
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
