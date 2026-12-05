import 'photos_test_nav.dart';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/document_view.dart';
import 'package:nas_client/file_browser.dart';
import 'package:nas_client/main.dart';
import 'package:nas_client/smb_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('Text, PDF, Office and audio are previewable; legacy files keep downloads explicit', () {
    expect(filePreviewKind('readme.TXT'), FilePreviewKind.text);
    expect(filePreviewKind('table.csv'), FilePreviewKind.text);
    expect(filePreviewKind('document.PDF'), FilePreviewKind.pdf);
    expect(filePreviewKind('track.mp3'), FilePreviewKind.audio);
    expect(filePreviewKind('photo.jpg'), FilePreviewKind.image);
    expect(filePreviewKind('clip.mp4'), FilePreviewKind.video);
    expect(filePreviewKind('archive.zip'), FilePreviewKind.unsupported);
    for (final extension in ['docx', 'xlsx', 'pptx', 'odt', 'ods', 'odp']) {
      expect(filePreviewKind('sample.$extension'), FilePreviewKind.office);
    }
    expect(filePreviewKind('old.doc'), FilePreviewKind.unsupported);
  });

  test(
    'Vietnamese UTF-8 and UTF-16 previews preserve text; binary is refused',
    () {
      const text = 'Tiếng Việt — xem trước';
      expect(decodePreviewText([0xef, 0xbb, 0xbf, ...utf8.encode(text)]), text);
      for (final little in [true, false]) {
        final bytes = little ? [0xff, 0xfe] : [0xfe, 0xff];
        for (final unit in text.codeUnits) {
          bytes.addAll(
            little ? [unit & 255, unit >> 8] : [unit >> 8, unit & 255],
          );
        }
        expect(decodePreviewText(bytes), text);
      }
      expect(() => decodePreviewText([1, 0, 3]), throwsFormatException);
    },
  );

  test(
    'Large text stops reading at the preview limit and reports truncation',
    () async {
      var consumed = 0;
      Stream<List<int>> source() async* {
        for (var i = 0; i < 100; i++) {
          consumed++;
          yield List.filled(10, 65);
        }
      }

      final result = await readTextPreview(source(), maximum: 25);
      expect(result.text, 'A' * 25);
      expect(result.truncated, true);
      expect(consumed, 3);
      final small = await readTextPreview(
        Stream.value(utf8.encode('Xin chào')),
      );
      expect(small.text, 'Xin chào');
      expect(small.truncated, false);
    },
  );

  test('Document requests stay on the authenticated loopback endpoint', () {
    for (final url in [
      'https://example.com/a/b',
      'http://192.168.1.1:80/a/b',
      'http://user:password@127.0.0.1:1234/a/b',
      'http://127.0.0.1:1234/',
    ]) {
      expect(() => previewUri(url), throwsStateError);
    }
    expect(previewUri('http://127.0.0.1:1234/token/file').host, '127.0.0.1');
  });

  testWidgets(
    'Text menu offers preview and leaves download to its own action',
    (tester) async {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
            const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
            (_) async => null,
          );
      final entry = NasEntry.fromJson({
        'name': 'demo.txt',
        'directory': false,
        'size': 20,
        'modified': 0,
      });
      var opened = 0, downloaded = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: NasFileBrowser(
              service: NasService(),
              shares: const ['TEST'],
              share: 'TEST',
              path: '',
              entries: [entry],
              busy: false,
              onShare: (_) {},
              onOpen: (_) => opened++,
              onDownload: (_) => downloaded++,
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
      await tester.tap(find.text('demo.txt'));
      expect(opened, 1);
      expect(downloaded, 0);
      await tester.tap(find.byTooltip('Thao tác'));
      await tester.pumpAndSettle();
      expect(find.text('Xem trực tuyến'), findsOneWidget);
      expect(find.text('Tải xuống'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets(
    'PDF lazily renders pages and closes its private document on exit',
    (tester) async {
      final methods = <String>[];
      final png = Uint8List.fromList(
        base64Decode(
          'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
        ),
      );
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            methods.add(call.method);
            if (call.method == 'pdfOpen') return {'id': 'fixture', 'pages': 2};
            if (call.method == 'pdfPage') return png;
            if (call.method == 'pdfClose') {
              expect(call.arguments, {'id': 'fixture'});
            }
            return null;
          });
      await tester.pumpWidget(
        const MaterialApp(
          home: PdfFilePreview(url: 'http://127.0.0.1:1234/token/file'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Trang 1 / 2'), findsOneWidget);
      await tester.tap(find.byTooltip('Trang sau'));
      await tester.pumpAndSettle();
      expect(find.text('Trang 2 / 2'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.pumpAndSettle();
      expect(methods, containsAll(['pdfOpen', 'pdfPage', 'pdfClose']));
      expect(methods, isNot(contains('exportFile')));
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Office opens inside app without exporting and labels text-only layout',
    (tester) async {
      final methods = <String>[];
      var downloads = 0;
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(NasService.channel, (call) async {
        methods.add(call.method);
        if (call.method == 'officePreview') {
          expect((call.arguments as Map)['name'], 'demo.docx');
          return {
            'text': 'Xin chào Việt Nam\nBảng số liệu',
            'truncated': false,
          };
        }
        return null;
      });
      addTearDown(
        () => messenger.setMockMethodCallHandler(NasService.channel, null),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: NasFileViewer(
            name: 'demo.docx',
            url: 'http://127.0.0.1:1234/token/file',
            download: () => downloads++,
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Xin chào Việt Nam\nBảng số liệu'), findsOneWidget);
      expect(find.text('Xem nội dung · Bố cục giản lược'), findsOneWidget);
      expect(methods, ['officePreview']);
      expect(downloads, 0);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Opening an unsupported file in the real connection flow does not download it',
    (tester) async {
      tester.view.physicalSize = const Size(400, 1000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final calls = <String>[];
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
            const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
            (_) async => null,
          );
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            calls.add(call.method);
            if (call.method == 'networkState') return '{"state":"Running"}';
            if (call.method == 'connect') return '{"shares":["TEST"]}';
            if (call.method == 'mount') {
              return jsonEncode({
                'entries': [
                  {
                    'name': 'archive.zip',
                    'directory': false,
                    'size': 42,
                    'modified': 0,
                  },
                ],
              });
            }
            return null;
          });
      await tester.pumpWidget(const NasApp());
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
      final connect = find.widgetWithText(FilledButton, 'Kết nối NAS');
      await tester.ensureVisible(connect);
      await tester.tap(connect);
      await tester.pumpAndSettle();
      await openFiles(tester);
      await tester.tap(find.text('archive.zip'));
      await tester.pumpAndSettle();
      expect(
        find.text('Định dạng này chưa có trình xem trong app.'),
        findsOneWidget,
      );
      expect(calls, isNot(contains('download')));
      expect(calls, isNot(contains('exportFile')));
      expect(calls, isNot(contains('mediaURL')));
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
}
