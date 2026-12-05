import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/smb_service.dart';
import 'package:nas_client/trash_page.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  final entry = {
    'id': 'fixture-id',
    'name': 'photo.jpg',
    'path': 'Album/photo.jpg',
    'deleted': 1796385000000,
    'directory': false,
  };
  tearDown(() => messenger.setMockMethodCallHandler(NasService.channel, null));
  testWidgets(
    'Restore refreshes pagination instead of skipping the item shifted into the previous page',
    (tester) async {
      final calls = <String>[];
      var restored = false;
      messenger.setMockMethodCallHandler(NasService.channel, (c) async {
        calls.add(c.method);
        if (c.method == 'trashList') {
          return jsonEncode({
            'items': restored ? [] : [entry],
            'next': restored ? -1 : 25,
          });
        }
        if (c.method == 'trashRestore') {
          restored = true;
          return '{}';
        }
        return null;
      });
      await tester.pumpWidget(
        MaterialApp(
          home: NasTrashPage(service: NasService(), share: 'PHOTOS'),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Thao tác thùng rác'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Khôi phục'));
      await tester.pumpAndSettle();
      expect(restored, isTrue);
      expect(find.text('Thùng rác trống'), findsOneWidget);
      expect(calls, ['trashList', 'trashRestore', 'trashList']);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets('Permanent deletion requires a separate explicit confirmation', (
    tester,
  ) async {
    var purges = 0;
    messenger.setMockMethodCallHandler(NasService.channel, (c) async {
      if (c.method == 'trashList') {
        return jsonEncode({
          'items': [entry],
          'next': -1,
        });
      }
      if (c.method == 'trashPurge') purges++;
      return null;
    });
    await tester.pumpWidget(
      MaterialApp(
        home: NasTrashPage(service: NasService(), share: 'PHOTOS'),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Thao tác thùng rác'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa vĩnh viễn'));
    await tester.pumpAndSettle();
    expect(purges, 0);
    await tester.tap(find.text('Hủy'));
    await tester.pumpAndSettle();
    expect(purges, 0);
    await tester.tap(find.byTooltip('Thao tác thùng rác'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa vĩnh viễn'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Xóa vĩnh viễn'));
    await tester.pumpAndSettle();
    expect(purges, 1);
    await tester.pumpWidget(const SizedBox());
  });
  test('Restore conflict says what to do and never describes it as a failed deletion', () {
    final text = readableError(
      PlatformException(
        code: 'NAS',
        message:
            'Đã có mục cùng tên ở vị trí cũ. Đổi tên mục đó rồi khôi phục lại',
      ),
      operation: UserOperation.restore,
    );
    expect(text, contains('khôi phục'));
    expect(text, contains('trùng tên'));
    expect(text, contains('Cả hai bản được giữ nguyên'));
    expect(text, isNot(contains('Chưa xóa')));
  });
}
