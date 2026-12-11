import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';
// ignore: depend_on_referenced_packages
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';

class _HeldPathProvider extends PathProviderPlatform {
  final temporaryPath = Completer<String?>();

  @override
  Future<String?> getTemporaryPath() => temporaryPath.future;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const secure = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  for (final sourceShare in ['PHOTOS', 'ARCHIVE']) {
    testWidgets(
      'NAS gallery download keeps its source context for $sourceShare',
      (tester) async {
        final oldProvider = PathProviderPlatform.instance;
        final pathProvider = _HeldPathProvider();
        PathProviderPlatform.instance = pathProvider;
        addTearDown(() => PathProviderPlatform.instance = oldProvider);
        tester.view.physicalSize = const Size(390, 844);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);

        final temporary = Directory.systemTemp.createTempSync(
          'mynas-download-context-',
        );
        addTearDown(() => temporary.deleteSync(recursive: true));
        final methods = <MethodCall>[];
        var mountedShare = '';
        String? downloadedShare;
        final exported = Completer<void>();
        messenger.setMockMethodCallHandler(secure, (call) async {
          return null;
        });
        messenger.setMockMethodCallHandler(NasService.channel, (call) async {
          methods.add(call);
          final args = call.arguments as Map? ?? const {};
          switch (call.method) {
            case 'networkState':
              return jsonEncode({'state': 'Running'});
            case 'connect':
              return jsonEncode({
                'shares': ['PHOTOS', 'ARCHIVE'],
              });
            case 'mount':
              mountedShare = args['share'] as String;
              return jsonEncode({
                'entries': [
                  for (final folder in ['Album', 'Other'])
                    {
                      'name': folder,
                      'path': folder,
                      'directory': true,
                      'size': 0,
                      'modified': 10,
                    },
                ],
              });
            case 'backupGet':
              return jsonEncode({'profile': {}, 'status': {}});
            case 'sourceStart':
              return 'source-${args['share']}';
            case 'sourceList':
            case 'list':
              final path = args['path'] as String? ?? '';
              return jsonEncode({
                'entries': path == 'Album'
                    ? [
                        {
                          'name': 'photo.jpg',
                          'path': 'Album/photo.jpg',
                          'directory': false,
                          'size': 8,
                          'modified': 20,
                        },
                      ]
                    : path.isEmpty
                    ? [
                        {
                          'name': 'Album',
                          'path': 'Album',
                          'directory': true,
                          'size': 0,
                          'modified': 10,
                        },
                        if (call.method == 'list')
                          {
                            'name': 'Other',
                            'path': 'Other',
                            'directory': true,
                            'size': 0,
                            'modified': 5,
                          },
                      ]
                    : <Map<String, Object>>[],
                'truncated': false,
                'nextOffset': null,
              });
            case 'sourceMetadata':
            case 'backupMetadata':
              return '{}';
            case 'sourcePreview':
              return <String, Object>{};
            case 'transferState':
              return '{}';
            case 'download':
              downloadedShare = mountedShare;
              return null;
            case 'exportFile':
              if (!exported.isCompleted) exported.complete();
              return true;
            default:
              return null;
          }
        });

        await tester.pumpWidget(const NasApp());
        await tester.pumpAndSettle();
        await tester.enterText(
          find.widgetWithText(TextField, 'IP router'),
          '100.64.1.2',
        );
        await tester.enterText(
          find.widgetWithText(TextField, 'Tài khoản SMB'),
          'fixture',
        );
        await tester.enterText(
          find.widgetWithText(TextField, 'Mật khẩu SMB'),
          'test-password',
        );
        final connect = find.widgetWithText(FilledButton, 'Kết nối NAS');
        await tester.ensureVisible(connect);
        await tester.pumpAndSettle();
        await tester.tap(connect);
        await tester.pumpAndSettle();
        expect(mountedShare, 'PHOTOS');

        await tester.tap(find.text('Bộ sưu tập'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Xem tất cả'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Other'));
        await tester.pumpAndSettle();
        await tester.tap(find.byTooltip('Quay lại thư mục cha'));
        await tester.pumpAndSettle();
        await tester.tap(find.byTooltip('Quay lại thư viện'));
        await tester.pumpAndSettle();

        await tester.tap(find.text('Bộ sưu tập'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Chọn ổ hoặc thư mục NAS'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Thêm thư mục NAS'));
        await tester.pumpAndSettle();
        await tester.tap(find.text(sourceShare));
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 100));
        await tester.tap(find.text('Album').last);
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 100));
        await tester.tap(find.text('Chọn thư mục này'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Lưu'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Nguồn NAS (1)'));
        await tester.pumpAndSettle();
        await tester.tap(find.byTooltip('Danh sách'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('photo.jpg'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Tải xuống'));
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 100));

        expect(pathProvider.temporaryPath.isCompleted, isFalse);
        expect(mountedShare, sourceShare);
        expect(downloadedShare, isNull);
        expect(
          methods
              .where((call) => call.method == 'mount')
              .map((call) => (call.arguments as Map)['share']),
          sourceShare == 'PHOTOS' ? ['PHOTOS'] : ['PHOTOS', 'ARCHIVE'],
        );

        pathProvider.temporaryPath.complete(temporary.path);
        await tester.pumpAndSettle();
        final download = methods.singleWhere(
          (call) => call.method == 'download',
        );
        expect((download.arguments as Map)['path'], 'Album/photo.jpg');
        expect(downloadedShare, sourceShare);
        await tester.runAsync(() async {
          await exported.future;
          await Future<void>.delayed(const Duration(milliseconds: 100));
        });
        await tester.pump();
        expect(
          methods
              .where((call) => call.method == 'list')
              .map((call) => (call.arguments as Map)['path']),
          contains('Other'),
        );
        if (sourceShare == 'ARCHIVE') {
          expect(
            mountedShare,
            'PHOTOS',
            reason:
                'mount calls: ${methods.where((call) => call.method == 'mount').map((call) => (call.arguments as Map)['share']).toList()}',
          );
        }
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
      },
    );
  }
}
