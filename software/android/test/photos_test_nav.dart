import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/photos_home.dart';

Future<void> openFiles(WidgetTester tester) async {
  if (find.byType(NasPhotosHome).evaluate().isEmpty) return;
  await tester.tap(find.text('Bộ sưu tập'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Xem tất cả'));
  await tester.pumpAndSettle();
}

Future<void> openManage(WidgetTester tester, String label) async {
  final photos = find.byTooltip('Tài khoản và cài đặt');
  await tester.tap(
    photos.evaluate().isNotEmpty ? photos : find.byTooltip('Quản lý NAS'),
  );
  await tester.pumpAndSettle();
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}
