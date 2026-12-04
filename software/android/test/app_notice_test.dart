import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/app_notice.dart';

void main() {
  testWidgets(
    'Floating notice does not move content, keeps full details and dismisses',
    (tester) async {
      tester.view.physicalSize = const Size(360, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      const detail =
          'Chưa xóa xong thư mục. Tệp đang được sử dụng. Đóng phần xem trước rồi thử lại. Một số tệp bên trong có thể đã bị xóa; làm mới để kiểm tra nội dung còn lại.';
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            bottomNavigationBar: NavigationBar(
              destinations: const [
                NavigationDestination(icon: Icon(Icons.folder), label: 'Tệp'),
                NavigationDestination(
                  icon: Icon(Icons.backup),
                  label: 'Sao lưu',
                ),
              ],
            ),
            body: Builder(
              builder: (context) => Column(
                children: [
                  FilledButton(
                    onPressed: () =>
                        showAppNotice(context, detail, error: true),
                    child: const Text('Thử thông báo'),
                  ),
                  const Expanded(child: SizedBox(key: ValueKey('content'))),
                ],
              ),
            ),
          ),
        ),
      );
      final before = tester.getRect(find.byKey(const ValueKey('content')));
      await tester.tap(find.text('Thử thông báo'));
      await tester.pumpAndSettle();
      expect(tester.getRect(find.byKey(const ValueKey('content'))), before);
      expect(
        tester.widget<SnackBar>(find.byType(SnackBar)).behavior,
        SnackBarBehavior.floating,
      );
      expect(tester.widget<Text>(find.text(detail)).maxLines, 2);
      expect(find.byType(AlertDialog), findsNothing);
      await tester.tap(find.text('Chi tiết'));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget);
      expect(find.text(detail), findsOneWidget);
      await tester.tap(find.text('Đóng'));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsNothing);
      await tester.tap(find.text('Thử thông báo'));
      await tester.pumpAndSettle();
      await tester.pump(const Duration(seconds: 11));
      await tester.pumpAndSettle();
      expect(find.byType(SnackBar), findsNothing);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
