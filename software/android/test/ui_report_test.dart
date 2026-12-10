// Opt-in UI evidence uses synthetic NAS metadata, never personal media.
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  testWidgets('Document four tabs, disk info, dark and large-text layouts', (
    tester,
  ) async {
    final output = Platform.environment['KHOANAS_UI_OUTPUT'];
    if (output == null) return;
    tester.view.physicalSize = const Size(412, 892);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.runAsync(() async {
      await Directory(output).create(recursive: true);
      for (final font in [
        ('Roboto', 'roboto-regular.ttf'),
        ('MaterialIcons', 'MaterialIcons-Regular.otf'),
      ]) {
        await (FontLoader(font.$1)..addFont(
              File('C:/flutter/bin/cache/artifacts/material_fonts/${font.$2}')
                  .readAsBytes()
                  .then(ByteData.sublistView),
            ))
            .load();
      }
    });
    final entries = ['Album', 'Camera', 'huong-dan.txt', 'tai-lieu.pdf']
        .map(
          (name) => {
            'name': name,
            'directory': !name.contains('.'),
            'size': 2048,
            'modified': 0,
          },
        )
        .toList();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
          (call) async {
            if (call.method == 'read' &&
                (call.arguments as Map)['key'] == 'connection-v2') {
              return jsonEncode({
                'host': '100.64.0.10',
                'user': 'nas-demo',
                'password': 'fixture',
                'remote': true,
              });
            }
            return null;
          },
        );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(NasService.channel, (call) async {
          if (call.method == 'networkState') return '{"state":"Running"}';
          if (call.method == 'connect') return '{"shares":["PHOTOS"]}';
          if (call.method == 'mount' || call.method == 'list') {
            return jsonEncode({
              'entries': entries,
              'available': 600000000000,
              'total': 1000000000000,
            });
          }
          if (call.method == 'backupGet') {
            return jsonEncode({
              'status': {
                'message': 'Sẵn sàng sao lưu',
                'mediaAccess': {'images': 'full', 'videos': 'full'},
              },
              'profile': {
                'id': 'demo',
                'sourceMode': 'library',
                'host': '100.64.0.10',
                'user': 'nas-demo',
                'share': 'PHOTOS',
                'hasPassword': true,
              },
              'completed': {
                'count': 2,
                'items': [
                  {
                    'name': 'anh-mau.jpg',
                    'path': 'PHOTOS/anh_revision.jpg',
                    'size': 2048,
                    'taken': DateTime(2021, 4, 12, 12).millisecondsSinceEpoch,
                  },
                  {
                    'name': 'video-mau.mp4',
                    'path': 'PHOTOS/video_revision.mp4',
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
            });
          }
          if (call.method == 'routerRequest') {
            final request =
                jsonDecode((call.arguments as Map)['body'] as String) as Map;
            return jsonEncode({
              'result': [
                0,
                request['params'][2] == 'login'
                    ? {'ubus_rpc_session': 'fixture-session'}
                    : {
                        'disks': [
                          {
                            'model': 'USB External',
                            'size': 1000000000000,
                            'partitions': [
                              {
                                'uuid': 'demo-data-uuid',
                                'size': 900000000000,
                                'fstype': 'ntfs',
                                'mount': {'mode': 'rw'},
                                'settings': {
                                  'name': 'Data',
                                  'path': '/mnt/data',
                                  'enabled': true,
                                },
                              },
                              {
                                'uuid': 'demo-private-uuid',
                                'size': 100000000000,
                                'fstype': 'BitLocker',
                                'key_saved': true,
                                'settings': {
                                  'name': 'Private',
                                  'path': '/mnt/private',
                                  'enabled': true,
                                },
                              },
                            ],
                          },
                        ],
                      },
              ],
            });
          }
          return null;
        });
    final boundaryKey = GlobalKey();
    await tester.pumpWidget(
      RepaintBoundary(
        key: boundaryKey,
        child: Directionality(
          textDirection: TextDirection.ltr,
          child: Column(
            children: [
              Container(
                width: double.infinity,
                color: Colors.amber.shade100,
                padding: const EdgeInsets.all(5),
                child: const Text(
                  'MINH HỌA · DỮ LIỆU GIẢ LẬP',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontFamily: 'Roboto',
                    fontSize: 12,
                    color: Colors.black,
                  ),
                ),
              ),
              const Expanded(child: NasApp()),
            ],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    Future<void> capture(String name) async {
      expect(tester.takeException(), isNull);
      await tester.runAsync(() async {
        final boundary =
            boundaryKey.currentContext!.findRenderObject()
                as RenderRepaintBoundary;
        final image = await boundary.toImage();
        final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
        await File('$output/$name.png')
            .writeAsBytes(bytes!.buffer.asUint8List());
        image.dispose();
      });
    }
    Future<void> openManagementItem(String label) async {
      await tester.tap(find.byTooltip('Quản lý NAS'));
      await tester.pumpAndSettle();
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }

    await tester.tap(find.byTooltip('Tài khoản và cài đặt'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Trợ giúp'));
    await tester.pumpAndSettle();
    expect(find.text('© Trần Đăng Khoa'), findsOneWidget);
    await capture('illustration-about');
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Tài khoản và cài đặt'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kết nối NAS'));
    await tester.pumpAndSettle();
    await capture('illustration-connection');
    await tester.tap(find.byTooltip('Quản lý NAS'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Thư viện ảnh'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Bộ sưu tập'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Album'));
    await tester.pumpAndSettle();
    await capture('illustration-files');
    await tester.tap(find.byTooltip('Thêm'));
    await tester.pumpAndSettle();
    await capture('illustration-file-menu');
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    await openManagementItem('Quản lý ổ đĩa');
    await capture('illustration-disk-login');
    await tester.tap(find.text('Đăng nhập router'));
    await tester.pumpAndSettle();
    await capture('illustration-disks');
    await tester.tap(find.text('Private'));
    await tester.pumpAndSettle();
    await capture('illustration-partition-info');
    await tester.tap(find.text('Đóng'));
    await tester.pumpAndSettle();
    await openManagementItem('Sao lưu');
    await capture('illustration-backup');
    await tester.tap(find.text('Đã sao lưu'));
    await tester.pumpAndSettle();
    await capture('illustration-backup-history');
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    await tester.pumpAndSettle();
    await capture('illustration-backup-dark');
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    await tester.pumpAndSettle();
    await capture('illustration-large-text');
    await openManagementItem('Kết nối NAS');
    expect(tester.takeException(), isNull);
    await openManagementItem('Quản lý ổ đĩa');
    expect(tester.takeException(), isNull);
    await openManagementItem('Thư viện ảnh');
    await tester.tap(find.text('Bộ sưu tập'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Thư viện ảnh'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    tester.platformDispatcher.textScaleFactorTestValue = 1;
    tester.view.physicalSize = const Size(892, 412);
    await tester.pumpAndSettle();
    await capture('illustration-files-landscape');
    await tester.pumpWidget(const SizedBox());
  });
}
