import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import 'media_view.dart';
import 'playback_options.dart';
import 'smb_service.dart';

const textPreviewLimit = 256 * 1024;

class TextPreviewData {
  const TextPreviewData(this.text, this.truncated);
  final String text;
  final bool truncated;
}

String decodePreviewText(List<int> bytes) {
  if (bytes.length >= 2 &&
      ((bytes[0] == 0xff && bytes[1] == 0xfe) ||
          (bytes[0] == 0xfe && bytes[1] == 0xff))) {
    final little = bytes[0] == 0xff;
    final units = <int>[];
    for (var i = 2; i + 1 < bytes.length; i += 2) {
      units.add(
        little
            ? bytes[i] | (bytes[i + 1] << 8)
            : (bytes[i] << 8) | bytes[i + 1],
      );
    }
    return String.fromCharCodes(units);
  }
  if (bytes.contains(0)) throw const FormatException('Tệp không phải văn bản.');
  final start =
      bytes.length >= 3 &&
          bytes[0] == 0xef &&
          bytes[1] == 0xbb &&
          bytes[2] == 0xbf
      ? 3
      : 0;
  return utf8.decode(bytes.sublist(start), allowMalformed: true);
}

Future<TextPreviewData> readTextPreview(
  Stream<List<int>> source, {
  int maximum = textPreviewLimit,
  int? totalBytes,
}) async {
  final bytes = BytesBuilder(copy: false);
  var truncated = false;
  await for (final chunk in source) {
    final remaining = maximum - bytes.length;
    if (chunk.length > remaining) {
      bytes.add(chunk.sublist(0, remaining));
      truncated = true;
      break;
    }
    bytes.add(chunk);
  }
  return TextPreviewData(
    decodePreviewText(bytes.takeBytes()),
    truncated || (totalBytes != null && totalBytes > maximum),
  );
}

Uri previewUri(String url) {
  final uri = Uri.parse(url);
  if (uri.scheme != 'http' ||
      uri.host != '127.0.0.1' ||
      !uri.hasPort ||
      uri.userInfo.isNotEmpty ||
      uri.pathSegments.length != 2) {
    throw StateError('Đường dẫn xem trước không hợp lệ.');
  }
  return uri;
}

Future<TextPreviewData> loadTextPreview(String url, HttpClient client) async {
  try {
    final request = await client.getUrl(previewUri(url));
    request.followRedirects = false;
    request.headers.set(HttpHeaders.rangeHeader, 'bytes=0-$textPreviewLimit');
    final response = await request.close().timeout(const Duration(seconds: 15));
    if (response.statusCode != 200 && response.statusCode != 206) {
      throw StateError('Chưa đọc được tệp. Hãy kiểm tra kết nối NAS.');
    }
    final range = response.headers.value(HttpHeaders.contentRangeHeader);
    final total =
        int.tryParse(range?.split('/').last ?? '') ??
        (response.contentLength >= 0 ? response.contentLength : null);
    return await readTextPreview(
      response,
      totalBytes: total,
    ).timeout(const Duration(seconds: 20));
  } finally {
    client.close(force: true);
  }
}

/// Opening a file never exports it. Download is always an explicit action.
class NasFileViewer extends StatelessWidget {
  const NasFileViewer({
    super.key,
    required this.name,
    this.url,
    required this.download,
    this.edit,
    this.options = const PlaybackOptions(),
    this.preview,
    this.entry,
    this.filePath,
  });
  final String name;
  final NasEntry? entry;
  final String? filePath;
  final String? url;
  final VoidCallback download;
  final Future<void> Function()? edit;
  final PlaybackOptions options;
  final Future<Map<String, dynamic>> Function()? preview;

  @override
  Widget build(BuildContext context) {
    final kind = filePreviewKind(name);
    if (kind == FilePreviewKind.image ||
        kind == FilePreviewKind.video ||
        kind == FilePreviewKind.audio) {
      return MediaViewer(
        url: url!,
        name: name,
        video: kind != FilePreviewKind.image,
        audio: kind == FilePreviewKind.audio,
        download: download,
        edit: edit,
        options: options,
        preview: preview,
        entry: entry,
        filePath: filePath,
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: Text(name, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            tooltip: 'Tải xuống',
            icon: const Icon(Icons.download_outlined),
            onPressed: () {
              Navigator.pop(context);
              download();
            },
          ),
        ],
      ),
      body: switch (kind) {
        FilePreviewKind.text => TextFilePreview(url: url!),
        FilePreviewKind.pdf => PdfFilePreview(url: url!),
        FilePreviewKind.office => OfficeFilePreview(url: url!, name: name),
        _ => Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.description_outlined, size: 64),
                const SizedBox(height: 16),
                const Text(
                  'Định dạng này chưa có trình xem trong app.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  onPressed: () {
                    Navigator.pop(context);
                    download();
                  },
                  icon: const Icon(Icons.download_outlined),
                  label: const Text('Tải xuống'),
                ),
              ],
            ),
          ),
        ),
      },
    );
  }
}

class OfficeFilePreview extends StatefulWidget {
  const OfficeFilePreview({super.key, required this.url, required this.name});
  final String url, name;
  @override
  State<OfficeFilePreview> createState() => _OfficeFilePreviewState();
}

class _OfficeFilePreviewState extends State<OfficeFilePreview> {
  late final contents = NasService.channel
      .invokeMapMethod<String, dynamic>('officePreview', {
        'url': widget.url,
        'name': widget.name,
      })
      .timeout(const Duration(seconds: 40));

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>?>(
    future: contents,
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return _PreviewError(
          readableError(snapshot.error!, operation: UserOperation.preview),
        );
      }
      if (!snapshot.hasData) {
        return const Center(child: CircularProgressIndicator());
      }
      final data = snapshot.data!;
      final text = data['text'] as String? ?? '';
      return Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            child: Text(
              data['truncated'] == true
                  ? 'Xem nội dung · Đã rút gọn tài liệu dài'
                  : 'Xem nội dung · Bố cục giản lược',
            ),
          ),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: SizedBox(
                width: double.infinity,
                child: SelectableText(
                  text.isEmpty ? 'Không có nội dung chữ để xem trước.' : text,
                  style: const TextStyle(fontSize: 16, height: 1.5),
                ),
              ),
            ),
          ),
        ],
      );
    },
  );
}

class TextFilePreview extends StatefulWidget {
  const TextFilePreview({super.key, required this.url});
  final String url;
  @override
  State<TextFilePreview> createState() => _TextFilePreviewState();
}

class _TextFilePreviewState extends State<TextFilePreview> {
  late final HttpClient client;
  late final Future<TextPreviewData> contents;
  @override
  void initState() {
    super.initState();
    client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
    contents = loadTextPreview(widget.url, client);
  }

  @override
  void dispose() {
    client.close(force: true);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<TextPreviewData>(
    future: contents,
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return _PreviewError(
          readableError(snapshot.error!, operation: UserOperation.preview),
        );
      }
      final data = snapshot.data;
      if (data == null) return const Center(child: CircularProgressIndicator());
      return Column(
        children: [
          if (data.truncated)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              child: const Text(
                'Đang xem 256 KiB đầu. Tải xuống để đọc toàn bộ tệp.',
              ),
            ),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: SizedBox(
                width: double.infinity,
                child: SelectableText(
                  data.text.isEmpty ? 'Tệp trống.' : data.text,
                  style: const TextStyle(fontFamily: 'monospace', fontSize: 14),
                ),
              ),
            ),
          ),
        ],
      );
    },
  );
}

class PdfFilePreview extends StatefulWidget {
  const PdfFilePreview({super.key, required this.url});
  final String url;
  @override
  State<PdfFilePreview> createState() => _PdfFilePreviewState();
}

class _PdfFilePreviewState extends State<PdfFilePreview> {
  final controller = PageController();
  final pages = <int, Future<Uint8List>>{};
  String? id, error;
  int count = 0, current = 0;
  @override
  void initState() {
    super.initState();
    open();
  }

  Future<void> open() async {
    try {
      previewUri(widget.url);
      final document = await NasService.channel
          .invokeMapMethod<String, dynamic>('pdfOpen', {'url': widget.url});
      final openedId = document?['id'] as String?;
      if (openedId == null) throw StateError('Không mở được PDF.');
      if (!mounted) {
        await NasService.channel.invokeMethod<void>('pdfClose', {
          'id': openedId,
        });
        return;
      }
      setState(() {
        id = openedId;
        count = (document!['pages'] as num).toInt();
      });
    } catch (e) {
      if (mounted) {
        setState(
          () => error = readableError(e, operation: UserOperation.preview),
        );
      }
    }
  }

  Future<Uint8List> page(int index) {
    return pages.putIfAbsent(index, () async {
      final data = await NasService.channel.invokeMethod<Uint8List>('pdfPage', {
        'id': id,
        'page': index,
        'width': 1200,
      });
      if (data == null) throw StateError('Chưa đọc được trang PDF.');
      return data;
    });
  }

  @override
  void dispose() {
    controller.dispose();
    final closedId = id;
    if (closedId != null) {
      NasService.channel
          .invokeMethod<void>('pdfClose', {'id': closedId})
          .catchError((_) {});
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (error != null) return _PreviewError(error!);
    if (id == null) return const Center(child: CircularProgressIndicator());
    return Column(
      children: [
        Expanded(
          child: PageView.builder(
            controller: controller,
            itemCount: count,
            onPageChanged: (value) => setState(() {
              current = value;
              pages.removeWhere((key, _) => (key - value).abs() > 1);
            }),
            itemBuilder: (context, index) => FutureBuilder<Uint8List>(
              future: page(index),
              builder: (context, snapshot) {
                if (snapshot.hasError) {
                  return _PreviewError(
                    readableError(
                      snapshot.error!,
                      operation: UserOperation.preview,
                    ),
                  );
                }
                final bytes = snapshot.data;
                if (bytes == null) {
                  return const Center(child: CircularProgressIndicator());
                }
                return InteractiveViewer(
                  minScale: 1,
                  maxScale: 4,
                  child: Center(
                    child: Image.memory(
                      bytes,
                      fit: BoxFit.contain,
                      gaplessPlayback: true,
                    ),
                  ),
                );
              },
            ),
          ),
        ),
        SafeArea(
          top: false,
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              IconButton(
                tooltip: 'Trang trước',
                icon: const Icon(Icons.chevron_left),
                onPressed: current > 0
                    ? () => controller.previousPage(
                        duration: const Duration(milliseconds: 200),
                        curve: Curves.easeOut,
                      )
                    : null,
              ),
              Text('Trang ${current + 1} / $count'),
              IconButton(
                tooltip: 'Trang sau',
                icon: const Icon(Icons.chevron_right),
                onPressed: current + 1 < count
                    ? () => controller.nextPage(
                        duration: const Duration(milliseconds: 200),
                        curve: Curves.easeOut,
                      )
                    : null,
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _PreviewError extends StatelessWidget {
  const _PreviewError(this.message);
  final String message;
  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Text(message, textAlign: TextAlign.center),
    ),
  );
}
