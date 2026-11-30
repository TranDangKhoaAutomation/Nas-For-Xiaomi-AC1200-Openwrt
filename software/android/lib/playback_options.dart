import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

import 'package:video_player/video_player.dart';

import 'smb_service.dart';

const playbackSpeeds = <double>[0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
const subtitleByteLimit = 1024 * 1024;

List<DeviceOrientation> playbackOrientations({
  required bool fullscreen,
  required double aspectRatio,
  bool? portrait,
}) => !fullscreen
    ? []
    : (portrait ?? aspectRatio < 1)
    ? [DeviceOrientation.portraitUp]
    : [DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight];

class VideoSource {
  const VideoSource(this.name, this.label, this.url);
  final String name, label;
  final Future<String> Function() url;
}

class SubtitleTrack {
  const SubtitleTrack(this.name, this.load);
  final String name;
  final Future<ClosedCaptionFile> Function() load;
}

class PlaybackOptions {
  const PlaybackOptions({
    this.sources = const [],
    this.subtitles = const [],
    this.posterUrl,
  });
  final List<VideoSource> sources;
  final List<SubtitleTrack> subtitles;
  final Future<String> Function()? posterUrl;
}

String _stem(String name) => name.substring(0, name.lastIndexOf('.'));
final _quality = RegExp(
  r'[ ._-](240|360|480|720|1080|1440|2160)p$',
  caseSensitive: false,
);
String _family(String name) =>
    _stem(name).replaceFirst(_quality, '').toLowerCase();

/// Match only sibling files of this video, never unrelated videos or subfolders.
PlaybackOptions playbackOptions(
  String name,
  Iterable<NasEntry> siblings,
  Future<String> Function(String name) urlFor,
) {
  final family = _family(name);
  final exactStem = _stem(name).toLowerCase();
  final sources = <VideoSource>[
    VideoSource(name, 'Bản đang mở', () => urlFor(name)),
  ];
  final subtitles = <SubtitleTrack>[];
  String? poster;
  final sorted = siblings.where((entry) => !entry.isDirectory).toList()
    ..sort((a, b) => a.name.compareTo(b.name));
  for (final entry in sorted) {
    final candidate = entry.name;
    if (!candidate.contains('.')) continue;
    final stem = _stem(candidate).toLowerCase();
    final quality = _quality.firstMatch(stem);
    if (candidate != name &&
        isVideo(candidate) &&
        _family(candidate) == family &&
        (quality != null || stem == family) &&
        sources.length < 20) {
      sources.add(
        VideoSource(
          candidate,
          quality == null ? 'Bản gốc' : '${quality[1]}p',
          () => urlFor(candidate),
        ),
      );
    }
    final extension = candidate.split('.').last.toLowerCase();
    if (poster == null &&
        entry.size <= 2 * 1024 * 1024 &&
        const ['jpg', 'jpeg', 'png', 'webp'].contains(extension) &&
        (stem == family || stem == exactStem)) {
      poster = candidate;
    }
    final matches =
        stem == family ||
        stem == exactStem ||
        stem.startsWith('$family.') ||
        stem.startsWith('$exactStem.');
    if ((extension == 'srt' || extension == 'vtt') &&
        matches &&
        subtitles.length < 30) {
      subtitles.add(
        SubtitleTrack(
          candidate,
          () async => loadNasSubtitle(await urlFor(candidate), candidate),
        ),
      );
    }
  }
  final posterName = poster;
  return PlaybackOptions(
    sources: sources,
    subtitles: subtitles,
    posterUrl: posterName == null ? null : () => urlFor(posterName),
  );
}

Duration skipPosition(Duration position, Duration duration, int seconds) =>
    Duration(
      milliseconds: (position.inMilliseconds + seconds * 1000).clamp(
        0,
        duration.inMilliseconds,
      ),
    );

ClosedCaptionFile parseSubtitle(List<int> bytes, String name) {
  if (bytes.length > subtitleByteLimit) {
    throw const FormatException('Phụ đề vượt quá 1 MiB.');
  }
  String text;
  if (bytes.length >= 2 &&
      ((bytes[0] == 255 && bytes[1] == 254) ||
          (bytes[0] == 254 && bytes[1] == 255))) {
    final little = bytes[0] == 255;
    text = String.fromCharCodes([
      for (var i = 2; i + 1 < bytes.length; i += 2)
        little
            ? bytes[i] | (bytes[i + 1] << 8)
            : (bytes[i] << 8) | bytes[i + 1],
    ]);
  } else {
    text = utf8.decode(bytes, allowMalformed: true).replaceFirst('\ufeff', '');
  }
  final ClosedCaptionFile file = name.toLowerCase().endsWith('.vtt')
      ? WebVTTCaptionFile(text)
      : SubRipCaptionFile(text);
  if (file.captions.isEmpty) {
    throw const FormatException('Không tìm thấy dòng phụ đề hợp lệ.');
  }
  return file;
}

Future<List<int>> readSubtitleBytes(Stream<List<int>> stream) async {
  final bytes = <int>[];
  await for (final chunk in stream) {
    if (bytes.length + chunk.length > subtitleByteLimit) {
      throw const FormatException('Phụ đề vượt quá 1 MiB.');
    }
    bytes.addAll(chunk);
  }
  return bytes;
}

Future<ClosedCaptionFile> loadNasSubtitle(String url, String name) async {
  final uri = Uri.parse(url);
  if (uri.scheme != 'http' ||
      uri.host != '127.0.0.1' ||
      !uri.hasPort ||
      uri.userInfo.isNotEmpty ||
      uri.pathSegments.length != 2) {
    throw const FormatException('Đường dẫn phụ đề không hợp lệ.');
  }
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 5);
  try {
    final request = await client.getUrl(uri);
    request.followRedirects = false;
    request.headers.set(HttpHeaders.rangeHeader, 'bytes=0-$subtitleByteLimit');
    final response = await request.close().timeout(const Duration(seconds: 15));
    if ((response.statusCode != 200 && response.statusCode != 206) ||
        response.contentLength > subtitleByteLimit) {
      throw const FormatException('Không đọc được phụ đề hoặc tệp quá lớn.');
    }
    final total = int.tryParse(
      response.headers.value(HttpHeaders.contentRangeHeader)?.split('/').last ??
          '',
    );
    if (total != null && total > subtitleByteLimit) {
      throw const FormatException('Phụ đề vượt quá 1 MiB.');
    }
    final bytes = await readSubtitleBytes(response)
        .timeout(const Duration(seconds: 15));
    return parseSubtitle(bytes, name);
  } finally {
    client.close(force: true);
  }
}
