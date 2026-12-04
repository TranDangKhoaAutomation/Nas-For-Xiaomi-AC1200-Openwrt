import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/file_browser.dart';
import 'package:nas_client/smb_service.dart';

NasEntry entry(String name, {bool folder = false}) => NasEntry.fromJson({
  'name': name,
  'directory': folder,
  'size': 100,
  'modified': 0,
});

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('Search ignores case/accents and combines with type without losing folders from all', () {
    final data = [
      entry('Ảnh.jpg'),
      entry('ảnh.MP4'),
      entry('Báo cáo.PDF'),
      entry('Ảnh', folder: true),
    ];
    expect(filterNasEntries(data, 'ANH', 'all'), hasLength(3));
    expect(filterNasEntries(data, 'anh', 'image').single.name, 'Ảnh.jpg');
    expect(filterNasEntries(data, 'anh', 'video').single.name, 'ảnh.MP4');
    expect(
      filterNasEntries(data, 'bao cao', 'document').single.name,
      'Báo cáo.PDF',
    );
    expect(filterNasEntries(data, '', 'folder').single.isDirectory, isTrue);
    expect(filterNasEntries(data, 'missing', 'all'), isEmpty);
  });
  test(
    'Transient connection retries exactly once; authentication is not retried',
    () async {
      var attempts = 0;
      var resets = 0;
      final result = await retryNasConnection(
        () async {
          if (++attempts == 1) {
            throw PlatformException(
              code: 'NAS',
              message: 'connection error: read tcp: i/o timeout',
            );
          }
          return 'connected';
        },
        beforeRetry: () async {
          resets++;
        },
      );
      expect(result, 'connected');
      expect(attempts, 2);
      expect(resets, 1);
      attempts = 0;
      await expectLater(
        retryNasConnection(
          () async {
            attempts++;
            throw PlatformException(
              code: 'NAS',
              message:
                  'Không đăng nhập được SMB. Kiểm tra tài khoản và mật khẩu.',
            );
          },
          beforeRetry: () async {
            fail('must not retry authentication');
          },
        ),
        throwsA(isA<PlatformException>()),
      );
      expect(attempts, 1);
    },
  );
  test('Cancellation prevents retry and repeated network failures stop after two attempts', () async {
    var attempts = 0;
    Future<void> broken() async {
      attempts++;
      throw PlatformException(
        code: 'NAS',
        message: 'Mất kết nối NAS. Hãy kết nối lại',
      );
    }

    await expectLater(
      retryNasConnection(
        broken,
        beforeRetry: () async {
          throw StateError('Đã hủy');
        },
      ),
      throwsStateError,
    );
    expect(attempts, 1);
    attempts = 0;
    await expectLater(
      retryNasConnection(broken, beforeRetry: () async {}),
      throwsA(isA<PlatformException>()),
    );
    expect(attempts, 2);
  });
  test(
    'Visible errors explain timeout and a nonempty directory in Vietnamese',
    () {
      expect(
        readableError(
          PlatformException(
            code: 'NAS',
            message: 'connection error: read tcp 1.2.3.4:445: i/o timeout',
          ),
        ),
        isNot(contains('1.2.3.4')),
      );
      expect(
        readableError(
          PlatformException(
            code: 'NAS',
            message: 'remove folder: response error: directory is not empty',
          ),
        ),
        contains('Thư mục vẫn còn dữ liệu'),
      );
    },
  );
  testWidgets(
    'Long press selects; select all and download use only filtered visible files',
    (tester) async {
      tester.view.physicalSize = const Size(500, 1100);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (_) async => '{}');
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
            const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
            (_) async => null,
          );
      List<NasEntry>? downloaded;
      var opens = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: NasFileBrowser(
              service: NasService(),
              shares: const ['PHOTOS'],
              share: 'PHOTOS',
              path: '',
              entries: [
                entry('ảnh-1.jpg'),
                entry('ảnh-2.jpg'),
                entry('report.pdf'),
                entry('Folder', folder: true),
              ],
              busy: false,
              onShare: (_) {},
              onOpen: (_) {
                opens++;
              },
              onDownload: (_) {},
              onRename: (_) {},
              onRemove: (_) {},
              onUp: () {},
              onNewFolder: () {},
              onUpload: () {},
              onRefresh: () async {},
              onDownloadSelection: (items) {
                downloaded = items;
              },
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(
        find.widgetWithText(TextField, 'Tìm trong thư mục'),
        'anh',
      );
      await tester.pumpAndSettle();
      expect(find.text('report.pdf'), findsNothing);
      await tester.longPress(find.text('ảnh-1.jpg'));
      await tester.pumpAndSettle();
      expect(find.text('1 đã chọn'), findsOneWidget);
      final query = tester.widget<TextField>(
        find.widgetWithText(TextField, 'Tìm trong thư mục'),
      );
      expect(query.canRequestFocus, isFalse);
      expect(query.readOnly, isTrue);
      expect(opens, 0);
      await tester.tap(find.byTooltip('Chọn tất cả mục đang hiển thị'));
      await tester.pumpAndSettle();
      expect(find.text('2 đã chọn'), findsOneWidget);
      await tester.tap(find.byTooltip('Tải các tệp đã chọn'));
      expect(downloaded!.map((e) => e.name), ['ảnh-1.jpg', 'ảnh-2.jpg']);
      await tester.tap(find.byTooltip('Bỏ chọn'));
      await tester.pumpAndSettle();
      expect(find.text('2 đã chọn'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
