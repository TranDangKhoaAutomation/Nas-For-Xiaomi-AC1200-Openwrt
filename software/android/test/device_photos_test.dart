import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/backup_badge.dart';
import 'package:nas_client/device_photos.dart';
import 'package:nas_client/main.dart' show appTheme;
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  final pixel = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=',
  );
  Map<String, dynamic> item(int id, String state) => {
    'uri': 'content://media/external/images/media/$id',
    'name': 'photo-$id.jpg',
    'key': '$id',
    'size': 1024,
    'modified': 1796400000000,
    'state': state,
  };
  setUp(() {
    messenger.setMockMethodCallHandler(NasService.channel, (call) async {
      if (call.method == 'deviceMediaThumbnail') {
        return pixel;
      }
      if (call.method == 'deviceMediaStates') {
        return jsonEncode({
          'items': {
            'content://media/external/images/media/2': {
              'state': 'backed_up',
              'target': 'Backup/two.jpg',
            },
          },
        });
      }
      return jsonEncode({
        'items': [
          item(1, 'backed_up'),
          item(2, 'pending'),
          item(3, 'uploading'),
          item(4, 'unknown'),
        ],
        'signature': 'fixture',
        'enabled': true,
        'access': {'images': 'full', 'videos': 'full'},
      });
    });
  });
  tearDown(() {
    messenger.setMockMethodCallHandler(NasService.channel, null);
    DevicePhoto.thumbnails.clear();
  });
  Future<void> open(WidgetTester tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: appTheme(Brightness.light),
        home: const DevicePhotosPage(),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('library errors float with details and retain a retry action', (
    tester,
  ) async {
    messenger.setMockMethodCallHandler(
      NasService.channel,
      (_) async =>
          throw PlatformException(code: 'MEDIA', message: 'Permission denied'),
    );
    await tester.pumpWidget(
      MaterialApp(
        theme: appTheme(Brightness.light),
        home: const DevicePhotosPage(),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.byType(SnackBar), findsOneWidget);
    expect(
      tester.widget<SnackBar>(find.byType(SnackBar)).behavior,
      SnackBarBehavior.floating,
    );
    expect(find.text('Thử lại'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });
  testWidgets(
    'each tile names its own completion state; unknown is not saved',
    (tester) async {
      await open(tester);
      expect(find.bySemanticsLabel('photo-1.jpg\nĐã sao lưu'), findsOneWidget);
      expect(
        find.bySemanticsLabel('photo-2.jpg\nChưa sao lưu'),
        findsOneWidget,
      );
      expect(find.bySemanticsLabel('photo-3.jpg\nĐang gửi'), findsOneWidget);
      await tester.tap(find.widgetWithText(FilterChip, 'Chưa sao lưu'));
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel('photo-1.jpg\nĐã sao lưu'), findsNothing);
      expect(
        find.bySemanticsLabel('photo-2.jpg\nChưa sao lưu'),
        findsOneWidget,
      );
      expect(find.bySemanticsLabel('photo-4.jpg\nChưa xác minh'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'completion badge updates without reconnect or opening backup settings',
    (tester) async {
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await open(tester);
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel('photo-2.jpg\nĐã sao lưu'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'long press selects and locks filters until back clears selection',
    (tester) async {
      await open(tester);
      await tester.longPress(
        find.bySemanticsLabel('photo-2.jpg\nChưa sao lưu'),
      );
      await tester.pumpAndSettle();
      expect(find.text('1 đã chọn'), findsOneWidget);
      expect(
        tester
            .widget<FilterChip>(find.widgetWithText(FilterChip, 'Đã sao lưu'))
            .onSelected,
        isNull,
      );
      await tester.tap(find.byTooltip('Bỏ chọn'));
      await tester.pumpAndSettle();
      expect(find.text('Ảnh trên điện thoại'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'image opens locally with backup details instead of downloading',
    (tester) async {
      await open(tester);
      await tester.tap(find.bySemanticsLabel('photo-2.jpg\nChưa sao lưu'));
      await tester.pumpAndSettle();
      expect(find.byType(DevicePhotoViewer), findsOneWidget);
      await tester.tap(find.byTooltip('Thông tin sao lưu'));
      await tester.pumpAndSettle();
      expect(find.text('Chưa sao lưu'), findsWidgets);
      await tester.pumpWidget(const SizedBox());
    },
  );
  test(
    'local thumbnail cache is bounded and revisions do not reuse old bytes',
    () async {
      for (var i = 0; i < 190; i++) {
        await DevicePhoto(item(i, 'pending')).image();
      }
      expect(DevicePhoto.thumbnails.length, 160);
      final changed = item(189, 'pending')..['modified'] = 1796400001000;
      await DevicePhoto(changed).image();
      expect(
        DevicePhoto.thumbnails.keys.any((k) => k.endsWith(':1796400001000')),
        isTrue,
      );
      expect(PhotoBackupState.parse('unexpected'), PhotoBackupState.unknown);
    },
  );
}
