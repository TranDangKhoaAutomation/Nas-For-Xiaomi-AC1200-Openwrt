import 'photos_test_nav.dart';

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';
import 'package:nas_client/document_view.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final cases = <String, String>{
    'A file cannot be opened because the share access flags are incompatible.':
        'đang được sử dụng',
    'STATUS_SHARING_VIOLATION': 'đang được sử dụng',
    'STATUS_LOGON_FAILURE': 'tên tài khoản và mật khẩu SMB',
    'STATUS_ACCESS_DENIED': 'chưa có quyền',
    'read-only file system': 'chế độ chỉ đọc',
    'STATUS_MEDIA_WRITE_PROTECTED': 'chế độ chỉ đọc',
    'no space left on device': 'đầy hoặc hết hạn mức',
    'STATUS_DISK_FULL': 'đầy hoặc hết hạn mức',
    'An operation failed because the disk was full.': 'đầy hoặc hết hạn mức',
    'STATUS_OBJECT_NAME_NOT_FOUND': 'không còn ở vị trí này',
    'STATUS_OBJECT_NAME_COLLISION': 'Dữ liệu cũ được giữ nguyên',
    'STATUS_BAD_NETWORK_NAME': 'Chia sẻ mạng',
    'directory is not empty': 'Thư mục vẫn còn dữ liệu',
    'Indicates that the directory trying to be deleted is not empty.':
        'Thư mục vẫn còn dữ liệu',
    'The specified share name cannot be found on the remote server.':
        'Chia sẻ mạng',
    'The attempted logon is invalid. This is either due to a bad username or authentication information.':
        'tên tài khoản và mật khẩu SMB',
    'input/output error': 'Ổ đĩa báo lỗi đọc/ghi',
    'connection error: read tcp 100.64.1.2:445: i/o timeout':
        'Kết nối tới NAS bị gián đoạn',
    'srvsvc: invalid response error: signing required':
        'Không xác minh được chữ ký',
    'context canceled': 'Đã dừng thao tác',
    'MYNAS_PREVIEW_TOO_LARGE': '32 MiB',
    'MYNAS_PREVIEW_LOCKED': 'có mật khẩu',
    'MYNAS_PREVIEW_FORMAT': 'cấu trúc tài liệu',
    'MYNAS_PREVIEW_TIMEOUT': 'thời gian chờ',
    'Nhập tài khoản SMB': 'Nhập tên tài khoản',
    'Nhập mật khẩu SMB cho sao lưu': 'thiết lập sao lưu',
    'Dừng sao lưu trước khi sửa thiết lập': 'Nhấn Dừng',
    'Cấp quyền ảnh và video trong Sao lưu trước khi quét thiết bị':
        'Cài đặt Android',
  };
  for (final item in cases.entries) {
    test('Classifies ${item.key}', () {
      final message = readableError(
        PlatformException(
          code: 'NAS',
          message: 'remove private/path.jpg: ${item.key}',
        ),
      );
      expect(message, contains(item.value));
      expect(message, isNot(contains('private/path.jpg')));
      expect(message, isNot(contains('PlatformException')));
    });
  }
  test(
    'Timeout, unknown failures and raw Vietnamese diagnostics never leak',
    () {
      expect(
        readableError(TimeoutException('private token')),
        contains('thời gian chờ'),
      );
      for (final op in UserOperation.values) {
        for (final raw in [
          'new server error password=SECRET /private/file.jpg',
          'Lỗi hệ thống không rõ: token=SECRET stacktrace /private/file.jpg',
        ]) {
          final message = readableError(
            PlatformException(code: 'UNKNOWN', message: raw),
            operation: op,
          );
          expect(message.toLowerCase(), contains('chưa xác định'));
          expect(message, isNot(contains('SECRET')));
          expect(message, isNot(contains('private/file')));
        }
      }
    },
  );
  test(
    'Connection diagnostics retain only allowlisted type, code and cause',
    () {
      final error = PlatformException(
        code: 'NAS',
        message: 'connect https://user:secret@example.invalid/private/share password=SECRET STATUS_BAD_NETWORK_NAME',
      );
      final diagnostic = safeConnectionDiagnostic(error);
      expect(
        diagnostic,
        'type=platform; code=NAS; protocol=status_bad_network_name; category=smb-status',
      );
      expect(diagnostic, isNot(contains('secret')));
      expect(diagnostic, isNot(contains('example.invalid')));
      expect(diagnostic, isNot(contains('/private')));
      expect(diagnostic, isNot(contains('SECRET')));

      final message = readableError(
        PlatformException(
          code: 'NAS',
          message: 'connect https://user:secret@example.invalid/private/share unknown status 999 password=SECRET',
        ),
        operation: UserOperation.connect,
      );
      expect(message, contains('mã chẩn đoán type=platform; code=NAS'));
      expect(message, contains('category=server-response'));
      expect(message, isNot(contains('example.invalid')));
      expect(message, isNot(contains('/private')));
      expect(message, isNot(contains('SECRET')));
    },
  );
  test(
    'Connection diagnostic protocol and transport categories are curated',
    () {
      expect(
        safeConnectionDiagnostic(
          PlatformException(code: 'NAS', message: 'unexpected EOF at /secret'),
        ),
        'type=platform; code=NAS; protocol=none; category=eof',
      );
      expect(
        safeConnectionDiagnostic(
          PlatformException(
            code: 'NAS',
            message: 'RPC srvsvc pipe invalid response',
          ),
        ),
        'type=platform; code=NAS; protocol=none; category=srvsvc',
      );
      expect(
        safeConnectionDiagnostic(
          PlatformException(
            code: 'NAS',
            message: 'srvsvc: invalid response error: signing required',
          ),
        ),
        'type=platform; code=NAS; protocol=none; category=signing-required',
      );
      expect(
        safeConnectionDiagnostic(
          PlatformException(code: 'NAS', message: 'status 0xC000006D'),
        ),
        'type=platform; code=NAS; protocol=status_logon_failure; category=smb-status',
      );
      expect(
        safeConnectionDiagnostic(
          PlatformException(
            code: 'NAS password=SECRET',
            message: 'unknown server error https://private.invalid/token',
          ),
        ),
        'type=platform; code=other; protocol=none; category=other',
      );
    },
  );
  test(
    'SMB signature failures explain safe next steps without weakening signing',
    () {
      for (final raw in [
        'srvsvc: invalid response error: signing required',
        'unverified packet: message signature verification failed',
        'SMB signature verification failed',
      ]) {
        final message = readableError(
          PlatformException(code: 'NAS', message: 'connect private/path $raw'),
          operation: UserOperation.connect,
        );
        expect(message.toLowerCase(), contains('không xác minh được chữ ký'));
        expect(message, contains('Cập nhật My Nas'));
        expect(message, contains('kiểm tra dịch vụ SMB trên NAS'));
        expect(message, isNot(contains('private/path')));
      }
    },
  );
  test('Partial deletion warns about folder contents without claiming nothing changed', () {
    final message = deleteFailureMessage(
      PlatformException(
        code: 'NAS',
        message: 'remove private/photo.jpg: STATUS_SHARING_VIOLATION',
      ),
      completed: 0,
      total: 1,
      folderIncomplete: true,
    );
    expect(message, contains('Đã xóa xong 0 trong 1 mục'));
    expect(message, contains('một số tệp bên trong có thể đã bị xóa'));
    expect(message, isNot(contains('private/photo.jpg')));
    expect(
      deleteFailureMessage(
        StateError('unknown'),
        completed: 1,
        total: 3,
        folderIncomplete: false,
      ),
      isNot(contains('bên trong')),
    );
  });
  test('Disk errors and filenames are not mistaken for different causes', () {
    final cases = {
      'busy': 'đang xử lý ổ đĩa',
      'unlock_failed': 'BitLocker',
      'unmount_failed': 'chưa rút cáp USB',
      'password_required': 'Cần mật khẩu BitLocker',
      'driver_missing': 'trình điều khiển',
      'volume_missing': 'Không tìm thấy phân vùng',
      'invalid_path': 'Đường dẫn gắn ổ không hợp lệ',
    };
    for (final item in cases.entries) {
      expect(
        readableError(
          PlatformException(code: 'ROUTER', message: item.key),
          operation: UserOperation.router,
        ),
        contains(item.value),
      );
    }
    final error = PlatformException(
      code: 'NAS',
      message: 'remove timeout.jpg: response error: unknown status 999',
    );
    expect(readableError(error).toLowerCase(), contains('chưa xác định'));
    expect(isTransientNasFailure(error), isFalse);
    expect(
      readableError(
        PlatformException(
          code: 'NAS',
          message: 'Tải lên chưa hoàn tất, tệp có thể còn một phần: connection error: i/o timeout',
        ),
        operation: UserOperation.upload,
      ),
      contains('giữ tệp gốc'),
    );
  });
  test(
    'Partial downloads preserve verified counts while sanitizing the cause',
    () {
      final message = readableError(
        PlatformException(
          code: 'EXPORT',
          message: 'open /secret/path: no space left on device',
          details: {'kind': 'batchDownload', 'saved': 2, 'total': 5},
        ),
      );
      expect(message, contains('Đã lưu 2 trong 5 tệp'));
      expect(message, contains('Các tệp còn lại chưa tải xong'));
      expect(message, contains('Bộ nhớ đích'));
      expect(message, isNot(contains('/secret')));
      final invalid = readableError(
        PlatformException(
          code: 'EXPORT',
          message: 'unknown',
          details: {'kind': 'batchDownload', 'saved': 10, 'total': 5},
        ),
      );
      expect(invalid, isNot(contains('10 trong 5')));
    },
  );
  testWidgets(
    'Trash failure renders friendly cause and confirmed count without claiming partial deletion',
    (tester) async {
      final evidence = Platform.environment['MYNAS_ERROR_REPORT'];
      final captureKey = GlobalKey();
      final previousShadows = debugDisableShadows;
      if (evidence != null) {
        debugDisableShadows = false;
        addTearDown(() => debugDisableShadows = previousShadows);
        await tester.runAsync(() async {
          for (final font in [
            ('Roboto', 'roboto-regular.ttf'),
            ('MaterialIcons', 'MaterialIcons-Regular.otf'),
          ]) {
            await (FontLoader(font.$1)..addFont(
                  File(
                    'C:/flutter/bin/cache/artifacts/material_fonts/${font.$2}',
                  ).readAsBytes().then(ByteData.sublistView),
                ))
                .load();
          }
        });
      }
      tester.view.physicalSize = const Size(460, 1100);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(
        const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
        (_) async => null,
      );
      messenger.setMockMethodCallHandler(NasService.channel, (call) async {
        if (call.method == 'networkState') return '{"state":"Running"}';
        if (call.method == 'connect') return '{"shares":["TEST"]}';
        if (call.method == 'mount' || call.method == 'list') {
          return jsonEncode({
            'entries': [
              {
                'name': 'Test-folder',
                'directory': true,
                'size': 0,
                'modified': 0,
              },
            ],
          });
        }
        if (call.method == 'trash') {
          throw PlatformException(
            code: 'NAS',
            message: 'remove private/photo.jpg: A file cannot be opened because the share access flags are incompatible.',
          );
        }
        return null;
      });
      addTearDown(
        () => messenger.setMockMethodCallHandler(NasService.channel, null),
      );
      await tester.pumpWidget(
        RepaintBoundary(key: captureKey, child: const NasApp()),
      );
      await tester.pumpAndSettle();
      for (final pair in [
        ('IP router', '100.64.1.2'),
        ('Tài khoản SMB', 'fixture'),
        ('Mật khẩu SMB', 'fixture'),
      ]) {
        await tester.enterText(
          find.widgetWithText(TextField, pair.$1),
          pair.$2,
        );
      }
      await tester.ensureVisible(
        find.widgetWithText(FilledButton, 'Kết nối NAS'),
      );
      await tester.tap(find.widgetWithText(FilledButton, 'Kết nối NAS'));
      await tester.pumpAndSettle();
      await openFiles(tester);
      await tester.tap(find.byTooltip('Thao tác'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Xóa'));
      await tester.pumpAndSettle();
      await tester.tap(
        find.widgetWithText(FilledButton, 'Chuyển vào thùng rác'),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('đang được sử dụng'), findsOneWidget);
      expect(
        find.textContaining('Đã chuyển 0/1 mục vào thùng rác'),
        findsOneWidget,
      );
      expect(find.textContaining('share access flags'), findsNothing);
      expect(find.textContaining('private/photo.jpg'), findsNothing);
      expect(tester.takeException(), isNull);
      expect(
        tester.widget<SnackBar>(find.byType(SnackBar)).behavior,
        SnackBarBehavior.floating,
      );
      if (evidence != null) {
        await tester.runAsync(() async {
          final boundary =
              captureKey.currentContext!.findRenderObject()!
                  as RenderRepaintBoundary;
          final frame = await boundary.toImage(pixelRatio: 2);
          try {
            final png = await frame.toByteData(format: ui.ImageByteFormat.png);
            await Directory(evidence).create(recursive: true);
            await File('$evidence/delete-in-use.png')
                .writeAsBytes(png!.buffer.asUint8List());
          } finally {
            frame.dispose();
          }
        });
      }
      await tester.tap(find.text('Chi tiết'));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget);
      expect(
        find.textContaining('Đã chuyển 0/1 mục vào thùng rác'),
        findsOneWidget,
      );
      await tester.tap(find.text('Đóng'));
      await tester.pumpAndSettle();
      debugDisableShadows = previousShadows;
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'Office preview distinguishes a known size limit from an unknown error',
    (tester) async {
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(NasService.channel, (_) async {
        throw PlatformException(
          code: 'NAS',
          message: 'MYNAS_PREVIEW_TOO_LARGE',
        );
      });
      addTearDown(
        () => messenger.setMockMethodCallHandler(NasService.channel, null),
      );
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: OfficeFilePreview(
              url: 'http://127.0.0.1:1234/token/file',
              name: 'test.docx',
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('32 MiB'), findsOneWidget);
      expect(find.textContaining('có thể bị khóa, hỏng'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
