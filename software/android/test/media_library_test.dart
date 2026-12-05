import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/file_browser.dart';
import 'package:nas_client/media_library.dart';
import 'package:nas_client/photo_gallery.dart';
import 'package:nas_client/smb_service.dart';
import 'package:nas_client/backup_history.dart';

NasEntry photo(String name, {int day = 4, bool folder = false}) =>
    NasEntry.fromJson({
      'name': name,
      'directory': folder,
      'size': 100,
      'modified': DateTime(2026, 12, day).millisecondsSinceEpoch ~/ 1000,
    });

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const secure = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  setUp(() {
    messenger.setMockMethodCallHandler(secure, (_) async => null);
    messenger.setMockMethodCallHandler(NasService.channel, (_) async => '{}');
  });
  tearDown(() {
    messenger.setMockMethodCallHandler(secure, null);
    messenger.setMockMethodCallHandler(NasService.channel, null);
  });
  test(
    'Media sorting and date search preserve folders and deterministic order',
    () {
      final entries = [
        photo('b.jpg', day: 1),
        photo('a.jpg', day: 4),
        photo('Folder', folder: true),
      ];
      expect(sortMediaEntries(entries, MediaSort.newest).map((e) => e.name), [
        'Folder',
        'a.jpg',
        'b.jpg',
      ]);
      expect(sortMediaEntries(entries, MediaSort.oldest).map((e) => e.name), [
        'Folder',
        'b.jpg',
        'a.jpg',
      ]);
      expect(
        filterNasEntries(entries, '01/12/2026', 'image').single.name,
        'b.jpg',
      );
      expect(
        filterNasEntries(entries, '2026-12-04', 'image').single.name,
        'a.jpg',
      );
    },
  );
  test(
    'Concurrent favorites persist both records and survive a folder rename',
    () async {
      String? saved;
      messenger.setMockMethodCallHandler(secure, (c) async {
        if (c.method == 'write') {
          saved = (c.arguments as Map)['value'] as String;
        }
        return null;
      });
      final lib = MediaLibrary();
      final service = NasService()
        ..connection = const NasConnection(
          host: '100.64.1.2',
          username: 'fixture',
          password: '',
        );
      final a = mediaIdentity(service, 'PHOTOS', 'Album/a.jpg', photo('a.jpg'));
      final b = mediaIdentity(service, 'PHOTOS', 'Album/b.jpg', photo('b.jpg'));
      await Future.wait([
        lib.toggleAll([a]),
        lib.toggleAll([b]),
      ]);
      expect(lib.contains(a) && lib.contains(b), isTrue);
      expect((jsonDecode(saved!) as List).length, 2);
      await lib.renamePrefix(service, 'PHOTOS', 'Album', 'Renamed');
      expect(lib.contains(a), isFalse);
      expect(
        lib.contains(
          mediaIdentity(service, 'PHOTOS', 'Renamed/a.jpg', photo('a.jpg')),
        ),
        isTrue,
      );
      expect(
        lib.contains(
          mediaIdentity(service, 'OTHER', 'Renamed/a.jpg', photo('a.jpg')),
        ),
        isFalse,
      );
      lib.dispose();
    },
  );
  test(
    'Unreadable favorites never overwrite the existing saved value',
    () async {
      var writes = 0;
      messenger.setMockMethodCallHandler(secure, (c) async {
        if (c.method == 'read') throw PlatformException(code: 'KEYSTORE');
        if (c.method == 'write') writes++;
        return null;
      });
      final lib = MediaLibrary();
      await expectLater(lib.toggleAll(['test']), throwsA(isA<UserMessage>()));
      expect(writes, 0);
      lib.dispose();
    },
  );
  testWidgets(
    'Selection disables filters and clear-search that could hide selected files',
    (tester) async {
      tester.view.physicalSize = const Size(440, 1100);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: NasFileBrowser(
              service: NasService(),
              shares: const ['PHOTOS'],
              share: 'PHOTOS',
              path: '',
              entries: [photo('a.jpg'), photo('b.jpg')],
              busy: false,
              onShare: (_) {},
              onOpen: (_) {},
              onDownload: (_) {},
              onRename: (_) {},
              onRemove: (_) {},
              onUp: () {},
              onNewFolder: () {},
              onUpload: () {},
              onRefresh: () async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(
        find.widgetWithText(TextField, 'Tìm trong thư mục'),
        'jpg',
      );
      await tester.pumpAndSettle();
      await tester.longPress(find.text('a.jpg'));
      await tester.pumpAndSettle();
      expect(
        tester
            .widget<PopupMenuButton<String>>(
              find.byWidgetPredicate(
                (w) =>
                    w is PopupMenuButton<String> && w.tooltip == 'Lọc loại tệp',
              ),
            )
            .enabled,
        isFalse,
      );
      expect(
        tester
            .widget<IconButton>(
              find.byWidgetPredicate(
                (w) => w is IconButton && w.tooltip == 'Xóa tìm kiếm',
              ),
            )
            .onPressed,
        isNull,
      );
      expect(find.text('1 đã chọn'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'Removing a selected favorite exits selection when it disappears',
    (tester) async {
      tester.view.physicalSize = const Size(440, 1100);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final library = MediaLibrary();
      final service = NasService();
      final entry = photo('a.jpg');
      await library.toggleAll([
        mediaIdentity(service, 'PHOTOS', 'a.jpg', entry),
      ]);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: NasFileBrowser(
              service: service,
              shares: const ['PHOTOS'],
              share: 'PHOTOS',
              path: '',
              entries: [entry, photo('b.jpg')],
              busy: false,
              library: library,
              onShare: (_) {},
              onOpen: (_) {},
              onDownload: (_) {},
              onRename: (_) {},
              onRemove: (_) {},
              onUp: () {},
              onNewFolder: () {},
              onUpload: () {},
              onRefresh: () async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Lọc loại tệp'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(
        find.widgetWithText(CheckedPopupMenuItem<String>, 'Yêu thích'),
      );
      await tester.tap(
        find.widgetWithText(CheckedPopupMenuItem<String>, 'Yêu thích'),
      );
      await tester.pumpAndSettle();
      expect(find.text('b.jpg'), findsNothing);
      await tester.longPress(find.text('a.jpg'));
      await tester.pumpAndSettle();
      expect(find.text('1 đã chọn'), findsOneWidget);
      await tester.tap(find.byTooltip('Bỏ yêu thích các mục đã chọn'));
      await tester.pumpAndSettle();
      expect(find.text('1 đã chọn'), findsNothing);
      expect(find.text('a.jpg'), findsNothing);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
      library.dispose();
    },
  );
  testWidgets(
    'Photo viewer swipes between images, favorites current image, and shows file info',
    (tester) async {
      tester.view.physicalSize = const Size(440, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final lib = MediaLibrary();
      final service = NasService();
      await tester.pumpWidget(
        MaterialApp(
          home: NasPhotoGallery(
            service: service,
            share: 'PHOTOS',
            folder: 'Album',
            entries: [photo('a.jpg'), photo('b.jpg')],
            initial: 'a.jpg',
            library: lib,
            resolveUrl: (_) async => 'http://127.0.0.1:19000/test/token',
            download: (_) async {},
            edit: (_) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('1 / 2'), findsOneWidget);
      await tester.drag(find.byType(PageView), const Offset(-380, 0));
      await tester.pumpAndSettle();
      expect(find.text('2 / 2'), findsOneWidget);
      await tester.tap(find.text('Thông tin'));
      await tester.pumpAndSettle();
      expect(find.text('PHOTOS/Album/b.jpg'), findsOneWidget);
      await tester.tap(find.text('Đóng'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Yêu thích'));
      await tester.pumpAndSettle();
      expect(
        lib.contains(
          mediaIdentity(service, 'PHOTOS', 'Album/b.jpg', photo('b.jpg')),
        ),
        isTrue,
      );
      await tester.tap(find.byTooltip('Tùy chọn ảnh'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Thông tin tệp'));
      await tester.pumpAndSettle();
      expect(find.text('PHOTOS/Album/b.jpg'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
      lib.dispose();
    },
  );
  testWidgets(
    'History searches beyond initial 50 rows and ignores stale search results',
    (tester) async {
      tester.view.physicalSize = const Size(500, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final queries = <String>[];
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () => showDialog<void>(
                  context: context,
                  builder: (_) => BackupHistoryDialog(
                    items: const [],
                    count: 657,
                    loadPage: (q, offset, snapshot) async {
                      queries.add(q);
                      return {
                        'items': [
                          {
                            'name': 'old-photo.jpg',
                            'path': 'Archive/old-photo.jpg',
                            'modified': 1,
                          },
                        ],
                        'count': 1,
                        'total': 657,
                        'next': -1,
                      };
                    },
                  ),
                ),
                child: const Text('History'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('History'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.widgetWithText(TextField, 'Tìm tên hoặc đường dẫn'),
        'old-photo',
      );
      await tester.pump(const Duration(milliseconds: 350));
      await tester.pumpAndSettle();
      expect(queries, ['old-photo']);
      expect(find.text('old-photo.jpg'), findsOneWidget);
      expect(find.text('1 kết quả / 657 tệp đã ghi nhận'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
