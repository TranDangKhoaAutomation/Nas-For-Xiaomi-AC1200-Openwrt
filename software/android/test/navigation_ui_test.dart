import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/disk_view.dart';
import 'package:nas_client/file_browser.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
          (_) async => null,
        );
  });

  testWidgets('Breadcrumb jumps to ancestors and restores parent scroll', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 700);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var path = '';
    late StateSetter update;
    void navigate(String next) => update(() => path = next);
    final directories = List.generate(
      60,
      (i) => NasEntry.fromJson({
        'name': 'Album $i',
        'directory': true,
        'size': 0,
        'modified': 0,
      }),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: StatefulBuilder(
            builder: (context, setState) {
              update = setState;
              return NasFileBrowser(
                service: NasService(),
                shares: const ['PHOTOS'],
                share: 'PHOTOS',
                path: path,
                entries: directories,
                busy: false,
                onNavigate: navigate,
                onShare: (_) {},
                onOpen: (entry) =>
                    navigate(path.isEmpty ? entry.name : '$path/${entry.name}'),
                onDownload: (_) {},
                onRename: (_) {},
                onRemove: (_) {},
                onUp: () {},
                onNewFolder: () {},
                onUpload: () {},
                onRefresh: () async {},
              );
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.drag(find.byType(GridView), const Offset(0, -900));
    await tester.pumpAndSettle();
    final parentOffset = tester
        .state<ScrollableState>(
          find.descendant(
            of: find.byType(GridView),
            matching: find.byType(Scrollable),
          ),
        )
        .position
        .pixels;
    expect(parentOffset, greaterThan(0));
    navigate('Album/Day/Camera');
    await tester.pumpAndSettle();
    expect(
      tester
          .state<ScrollableState>(
            find.descendant(
              of: find.byType(GridView),
              matching: find.byType(Scrollable),
            ),
          )
          .position
          .pixels,
      0,
    );
    await tester.tap(find.widgetWithText(TextButton, 'Album'));
    await tester.pumpAndSettle();
    expect(path, 'Album');
    await tester.tap(find.byTooltip('Chia sẻ gốc'));
    await tester.pumpAndSettle();
    expect(path, isEmpty);
    expect(
      tester
          .state<ScrollableState>(
            find.descendant(
              of: find.byType(GridView),
              matching: find.byType(Scrollable),
            ),
          )
          .position
          .pixels,
      closeTo(parentOffset, 1),
    );
    await tester.tap(find.byTooltip('Thêm'));
    await tester.pumpAndSettle();
    expect(find.text('Tạo thư mục'), findsOneWidget);
    expect(find.text('Tải lên'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Disk info is read only and actions target the selected UUID', (
    tester,
  ) async {
    final actions = <String>[];
    final parts = [
      {
        'uuid': 'ntfs-uuid',
        'size': 900000000000,
        'fstype': 'ntfs',
        'mount': {'mode': 'rw'},
        'settings': {'name': 'Data', 'path': '/mnt/data', 'enabled': true},
      },
      {
        'uuid': 'locked-uuid',
        'size': 100000000000,
        'fstype': 'BitLocker',
        'key_saved': false,
        'settings': {'name': 'Private', 'path': '/mnt/private'},
      },
      {
        'uuid': '',
        'size': 16000000,
        'fstype': '',
        'settings': {'name': 'Reserved'},
      },
    ];
    await tester.pumpWidget(
      MaterialApp(
        theme: appTheme(Brightness.dark),
        home: Scaffold(
          body: NasDiskList(
            disks: [
              {'model': 'USB test', 'size': 1000000000000, 'partitions': parts},
            ],
            busy: false,
            onRefresh: () async {},
            onLogout: () {},
            onAction: (p, action) => actions.add('${p['uuid']}:$action'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Private'));
    await tester.pumpAndSettle();
    expect(find.text('locked-uuid'), findsOneWidget);
    expect(find.text('Chưa có'), findsOneWidget);
    expect(actions, isEmpty);
    await tester.tap(find.text('Đóng'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Thao tác phân vùng').at(1));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mở khóa'));
    await tester.pumpAndSettle();
    expect(actions, ['locked-uuid:mount']);
    await tester.tap(find.byTooltip('Thao tác phân vùng').last);
    await tester.pumpAndSettle();
    expect(find.text('Gắn'), findsNothing);
    expect(find.text('Thông tin'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });
}
