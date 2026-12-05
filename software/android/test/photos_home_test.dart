import 'dart:ui' show SemanticsAction;
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart' show appTheme;
import 'package:nas_client/media_library.dart';
import 'package:nas_client/photos_home.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  const secure = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  late NasService service;
  late MediaLibrary library;
  setUp(() {
    messenger.setMockMethodCallHandler(secure, (_) async => null);
    messenger.setMockMethodCallHandler(
      NasService.channel,
      (c) async =>
          c.method == 'mediaCachedPreview' || c.method == 'mediaPreview'
          ? <String, dynamic>{}
          : jsonEncode(
              c.method == 'backupGet'
                  ? {'profile': {}, 'status': {}}
                  : {'entries': []},
            ),
    );
    service = NasService()
      ..connection = const NasConnection(
        host: '100.64.1.2',
        username: 'fixture',
        password: '',
        remote: true,
      );
    library = MediaLibrary();
  });
  tearDown(() {
    library.dispose();
    messenger.setMockMethodCallHandler(secure, null);
    messenger.setMockMethodCallHandler(NasService.channel, null);
  });
  final entries = ['a.jpg', 'b.jpg', 'clip.mp4', 'Folder']
      .map(
        (name) => NasEntry.fromJson({
          'name': name,
          'directory': name == 'Folder',
          'size': 100,
          'modified': DateTime(2026, 12, 4).millisecondsSinceEpoch ~/ 1000,
        }),
      )
      .toList();
  Future<void> open(
    WidgetTester tester, {
    List<String>? managed,
    bool canBrowse = true,
  }) async {
    tester.view.physicalSize = const Size(360, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        theme: appTheme(Brightness.light),
        home: NasPhotosHome(
          service: service,
          library: library,
          share: 'PHOTOS',
          rootEntries: entries,
          busy: false,
          onManage: (s) => managed?.add(s),
          onBrowse: (_) async => canBrowse,
          onOpen: (_, _, _) async {},
          onRemove: (_, _) async {},
          onDownload: (_, _) async {},
          onTrash: () async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets(
    'NAS badge uses receipt lookup with account, path, size and revision',
    (tester) async {
      Map<dynamic, dynamic>? lookup;
      messenger.setMockMethodCallHandler(NasService.channel, (call) async {
        if (call.method == 'backupNasStates') {
          lookup = call.arguments as Map;
          return jsonEncode(['a.jpg']);
        }
        return call.method == 'mediaCachedPreview' ||
                call.method == 'mediaPreview'
            ? <String, dynamic>{}
            : jsonEncode({'profile': {}, 'status': {}});
      });
      await open(tester);
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel('a.jpg\nĐã sao lưu'), findsOneWidget);
      expect(find.bySemanticsLabel('b.jpg\nTrên NAS'), findsOneWidget);
      expect(lookup?['user'], 'fixture');
      expect((lookup?['items'] as List).first['size'], 100);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'Photo-first home uses floating navigation, real media and four columns; long press selects',
    (tester) async {
      await open(tester);
      final semantics = tester.ensureSemantics();
      final video = tester.getSemantics(
        find.bySemanticsLabel('clip.mp4\nTrên NAS'),
      );
      expect(video.getSemanticsData().hasAction(SemanticsAction.tap), isTrue);
      expect(
        video.getSemanticsData().hasAction(SemanticsAction.longPress),
        isTrue,
      );
      semantics.dispose();
      expect(find.byType(PhotosNavigation), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(find.byTooltip('Folder'), findsNothing);
      final grid = tester.widget<SliverGrid>(find.byType(SliverGrid));
      expect(
        (grid.gridDelegate as SliverGridDelegateWithFixedCrossAxisCount)
            .crossAxisCount,
        4,
      );
      await tester.longPress(find.byTooltip('a.jpg'));
      await tester.pumpAndSettle();
      expect(find.byType(PhotosNavigation), findsNothing);
      expect(find.text('Xóa'), findsOneWidget);
      expect(find.text('1'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(PhotosNavigation), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 200));
    },
  );
  testWidgets(
    'Search is a separate screen; collections and account expose real NAS actions',
    (tester) async {
      final actions = <String>[];
      await open(tester, managed: actions);
      await tester.tap(find.byTooltip('Tìm kiếm'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField), 'a.jpg');
      await tester.pumpAndSettle();
      expect(find.byTooltip('a.jpg'), findsOneWidget);
      expect(find.byTooltip('b.jpg'), findsNothing);
      await tester.tap(find.byTooltip('Quay lại'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Bộ sưu tập'));
      await tester.pumpAndSettle();
      expect(find.text('Thùng rác'), findsOneWidget);
      expect(find.text('Folder'), findsOneWidget);
      await tester.tap(find.byTooltip('Tài khoản và cài đặt'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Quản lý ổ đĩa'));
      await tester.pumpAndSettle();
      expect(actions, ['disks']);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 200));
    },
  );
  testWidgets(
    'Creating never writes to a different folder after failed navigation',
    (tester) async {
      final actions = <String>[];
      await open(tester, managed: actions, canBrowse: false);
      await tester.tap(find.text('Tạo').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Tạo thư mục'));
      await tester.pumpAndSettle();
      expect(actions, isEmpty);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 200));
    },
  );
  testWidgets(
    'Photo layout supports dark mode and large text on a narrow screen',
    (tester) async {
      await open(tester);
      await tester.pumpWidget(
        MediaQuery(
          data: const MediaQueryData(textScaler: TextScaler.linear(2)),
          child: MaterialApp(
            theme: appTheme(Brightness.dark),
            builder: (context, child) => MediaQuery(
              data: MediaQuery.of(context)
                  .copyWith(textScaler: const TextScaler.linear(2)),
              child: child!,
            ),
            home: NasPhotosHome(
              service: service,
              library: library,
              share: 'PHOTOS',
              rootEntries: entries,
              busy: false,
              onManage: (_) {},
              onBrowse: (_) async => true,
              onOpen: (_, _, _) async {},
              onRemove: (_, _) async {},
              onDownload: (_, _) async {},
              onTrash: () async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 200));
    },
  );
  testWidgets(
    'A removed photo source falls back to the mounted share, with a clear explanation',
    (tester) async {
      messenger.setMockMethodCallHandler(
        NasService.channel,
        (c) async =>
            c.method == 'mediaPreview' || c.method == 'mediaCachedPreview'
            ? <String, dynamic>{}
            : jsonEncode({
                'profile': {
                  'host': '100.64.1.2',
                  'user': 'fixture',
                  'remote': true,
                  'share': 'PHOTOS',
                  'path': 'Removed',
                },
                'status': {},
              }),
      );
      await open(tester);
      expect(
        find.text('Thư mục cũ không còn. Đang xem gốc NAS.'),
        findsOneWidget,
      );
      expect(find.byTooltip('a.jpg'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 200));
    },
  );
}
