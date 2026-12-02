import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nas_client/media_player.dart';
import 'package:nas_client/file_information.dart';
import 'package:nas_client/background_playback.dart';
import 'package:nas_client/playback_buffer.dart';
import 'package:video_player/video_player.dart';
import 'package:nas_client/playback_options.dart';
import 'package:nas_client/smb_service.dart';
import 'package:video_player_platform_interface/video_player_platform_interface.dart'
    as platform;

const srt = '1\n00:00:00,000 --> 00:00:30,000\nXin chào Việt Nam\n\n';
final visualBoundary = GlobalKey();

// Optional, clearly labeled widget renders. These are not device screenshots.
Future<void> capture(WidgetTester tester, String name) async {
  final folder = Platform.environment['KHOANAS_PLAYER_VISUALS'];
  if (folder == null) return;
  await tester.pump();
  await tester.runAsync(() async {
    final boundary =
        visualBoundary.currentContext!.findRenderObject()
            as RenderRepaintBoundary;
    final image = await boundary.toImage(pixelRatio: 2);
    final data = await image.toByteData(format: ui.ImageByteFormat.png);
    await Directory(folder).create(recursive: true);
    await File('$folder/$name.png').writeAsBytes(data!.buffer.asUint8List());
    image.dispose();
  });
}

NasEntry entry(String name, {bool directory = false}) => NasEntry.fromJson({
  'name': name,
  'directory': directory,
  'size': 100,
  'modified': 0,
});

class FakePlayer extends platform.VideoPlayerPlatform {
  bool autoBuffer = true;
  Duration videoDuration = const Duration(minutes: 2);
  Size videoSize = const Size(1280, 720);
  final streams = <int, StreamController<platform.VideoEvent>>{};
  final positions = <int, Duration>{};
  final speeds = <int, double>{};
  final disposed = <int>[];
  final loops = <int, bool>{};
  final volumes = <int, double>{};
  final playing = <int, bool>{};
  String? videoTrack, audioTrack;
  bool failNext = false;
  @override
  Future<void> init() async {}
  @override
  Future<int?> createWithOptions(platform.VideoCreationOptions options) async {
    final id = streams.length;
    final stream = streams[id] = StreamController<platform.VideoEvent>();
    if (failNext) {
      failNext = false;
      stream.addError(
        PlatformException(code: 'VideoError', message: 'fixture unavailable'),
      );
    } else {
      stream.add(
        platform.VideoEvent(
          eventType: platform.VideoEventType.initialized,
          size: videoSize,
          duration: videoDuration,
        ),
      );
    }
    if (autoBuffer && !failNext) {
      stream.add(
        platform.VideoEvent(
          eventType: platform.VideoEventType.bufferingUpdate,
          buffered: [
            platform.DurationRange(Duration.zero, const Duration(minutes: 2)),
          ],
        ),
      );
    }
    return id;
  }

  @override
  Stream<platform.VideoEvent> videoEventsFor(int playerId) =>
      streams[playerId]!.stream;
  @override
  Future<void> dispose(int playerId) async {
    disposed.add(playerId);
    await streams[playerId]?.close();
  }

  @override
  Future<void> play(int playerId) async {
    playing[playerId] = true;
  }

  @override
  Future<void> pause(int playerId) async {
    playing[playerId] = false;
  }

  @override
  Future<void> setLooping(int playerId, bool looping) async {
    loops[playerId] = looping;
  }

  @override
  Future<void> setVolume(int playerId, double volume) async {
    volumes[playerId] = volume;
  }

  @override
  Future<void> setPlaybackSpeed(int playerId, double speed) async {
    speeds[playerId] = speed;
  }

  @override
  Future<void> seekTo(int playerId, Duration position) async {
    positions[playerId] = position;
  }

  @override
  Future<Duration> getPosition(int playerId) async =>
      positions[playerId] ?? Duration.zero;
  @override
  Future<void> setMixWithOthers(bool mixWithOthers) async {}
  @override
  Future<void> setPreventsDisplaySleepDuringVideoPlayback(
    int playerId,
    bool prevents,
  ) async {}
  @override
  Widget buildView(int playerId) => const ColoredBox(
    color: Color(0xff142b42),
    child: Center(
      child: Text(
        'VIDEO THỬ NGHIỆM\nMinh họa từ widget test',
        textAlign: TextAlign.center,
        style: TextStyle(color: Colors.white, fontSize: 28),
      ),
    ),
  );
  @override
  bool isVideoTrackSupportAvailable() => true;
  @override
  bool isAudioTrackSupportAvailable() => true;
  @override
  Future<List<platform.VideoTrack>> getVideoTracks(int playerId) async => [
    const platform.VideoTrack(id: '720', height: 720, isSelected: true),
    const platform.VideoTrack(id: '360', height: 360, isSelected: false),
  ];
  @override
  Future<void> selectVideoTrack(
    int playerId,
    platform.VideoTrack? track,
  ) async {
    videoTrack = track?.id;
  }

  @override
  Future<List<platform.VideoAudioTrack>> getAudioTracks(int playerId) async => [
    platform.VideoAudioTrack(
      id: 'vi',
      language: 'vi',
      label: 'Tiếng Việt',
      isSelected: audioTrack != 'en',
    ),
    platform.VideoAudioTrack(
      id: 'en',
      language: 'en',
      label: 'English',
      isSelected: audioTrack == 'en',
    ),
  ];
  @override
  Future<void> selectAudioTrack(int playerId, String trackId) async {
    audioTrack = trackId;
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test(
    'Only matching sidecar captions and poster are offered; URLs are lazy',
    () {
      var calls = 0;
      final options = playbackOptions(
        'Phim.1080p.mp4',
        [
          entry('Phim.1080p.mp4'),
          entry('Phim.jpg'),
          entry('Phim.720p.mp4'),
          entry('Phim.mp4'),
          entry('Phim.vi.srt'),
          entry('Phim.1080p.en.vtt'),
          entry('Phim2.vi.srt'),
          entry('other.720p.mp4'),
          entry('Phim.480p.mp4', directory: true),
        ],
        (name) async {
          calls++;
          return name;
        },
      );
      expect(options.subtitles.map((s) => s.name), [
        'Phim.1080p.en.vtt',
        'Phim.vi.srt',
      ]);
      expect(calls, 0);
      expect(options.posterUrl, isNotNull);
    },
  );

  test('Parse SRT/VTT Vietnamese, reject empty and oversized subtitles', () {
    expect(
      parseSubtitle(utf8.encode(srt), 'demo.srt').captions.single.text,
      'Xin chào Việt Nam',
    );
    final vtt = 'WEBVTT\n\n00:00.000 --> 00:01.000\nXin chào\n\n';
    expect(
      parseSubtitle(utf8.encode(vtt), 'demo.VTT').captions.single.text,
      'Xin chào',
    );
    final utf16 = [
      255,
      254,
      for (final unit in srt.codeUnits) ...[unit & 255, unit >> 8],
    ];
    expect(
      parseSubtitle(utf16, 'demo.srt').captions.single.text,
      'Xin chào Việt Nam',
    );
    expect(() => parseSubtitle([], 'empty.srt'), throwsFormatException);
    expect(
      () => parseSubtitle(List.filled(subtitleByteLimit + 1, 65), 'huge.srt'),
      throwsFormatException,
    );
  });

  test(
    'Subtitle reads are bounded; external URLs and redirects are rejected',
    () async {
      var read = 0;
      Stream<List<int>> large() async* {
        for (var i = 0; i < 10; i++) {
          read++;
          yield List.filled(256 * 1024, 65);
        }
      }

      await expectLater(readSubtitleBytes(large()), throwsFormatException);
      expect(read, 5);
      await expectLater(
        loadNasSubtitle('https://example.com/test.srt', 'test.srt'),
        throwsFormatException,
      );
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final sub = server.listen((request) {
        request.response.statusCode = 302;
        request.response.headers.set(
          'location',
          'https://example.com/test.srt',
        );
        request.response.close();
      });
      try {
        await expectLater(
          loadNasSubtitle(
            'http://127.0.0.1:${server.port}/token/file',
            'test.srt',
          ),
          throwsFormatException,
        );
      } finally {
        await sub.cancel();
        await server.close(force: true);
      }
    },
  );

  test('Skip stays within the duration', () {
    expect(
      skipPosition(
        const Duration(seconds: 4),
        const Duration(seconds: 20),
        -10,
      ),
      Duration.zero,
    );
    expect(
      skipPosition(
        const Duration(seconds: 18),
        const Duration(seconds: 20),
        10,
      ),
      const Duration(seconds: 20),
    );
  });

  final orientationCalls = <List<String>>[];
  final browsingRestoreCalls = <Map<String, dynamic>>[];
  Future<FakePlayer> open(WidgetTester tester, {bool portrait = false}) async {
    orientationCalls.clear();
    browsingRestoreCalls.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(NasService.channel, (call) async {
          if (call.method == 'restoreBrowsingOrientation') {
            browsingRestoreCalls.add(
              Map<String, dynamic>.from(call.arguments as Map),
            );
            return true;
          }
          return null;
        });
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(SystemChannels.platform, (call) async {
          if (call.method == 'SystemChrome.setPreferredOrientations') {
            orientationCalls.add(List<String>.from(call.arguments as List));
          }
          return null;
        });
    final fake = FakePlayer()
      ..videoSize = portrait ? const Size(720, 1280) : const Size(1280, 720);
    platform.VideoPlayerPlatform.instance = fake;
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    if (Platform.environment['KHOANAS_PLAYER_VISUALS'] != null) {
      await tester.runAsync(() async {
        for (final item in {
          'Roboto': 'roboto-regular.ttf',
          'Ahem': 'roboto-regular.ttf',
          'MaterialIcons': 'MaterialIcons-Regular.otf',
        }.entries) {
          await (FontLoader(item.key)..addFont(
                File(
                  'C:/flutter/bin/cache/artifacts/material_fonts/${item.value}',
                ).readAsBytes().then(ByteData.sublistView),
              ))
              .load();
        }
        final folder = Platform.environment['KHOANAS_PLAYER_VISUALS']!;
        await Directory(folder).create(recursive: true);
        final file = File('$folder/fixture-poster.png');
        if (!file.existsSync()) {
          final recorder = ui.PictureRecorder();
          final canvas = Canvas(recorder);
          canvas.drawRect(
            const Rect.fromLTWH(0, 0, 640, 360),
            Paint()..color = const Color(0xff123d50),
          );
          final label = TextPainter(
            text: const TextSpan(
              text: 'VIDEO THỬ NGHIỆM\nẢnh xem trước · dữ liệu mẫu',
              style: TextStyle(
                fontFamily: 'Roboto',
                color: Colors.white,
                fontSize: 26,
              ),
            ),
            textDirection: TextDirection.ltr,
            textAlign: TextAlign.center,
          )..layout(maxWidth: 600);
          label.paint(
            canvas,
            Offset((640 - label.width) / 2, (360 - label.height) / 2),
          );
          final image = await recorder.endRecording().toImage(640, 360);
          final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
          await file.writeAsBytes(bytes!.buffer.asUint8List());
          image.dispose();
        }
      });
    }
    await tester.pumpWidget(
      RepaintBoundary(
        key: visualBoundary,
        child: MaterialApp(
          debugShowCheckedModeBanner: false,
          home: MediaViewer(
            url: 'http://127.0.0.1:1234/token/file',
            name: 'Phim.mp4',
            entry: entry('Phim.mp4'),
            filePath: 'DANGKHOA/Album/Phim.mp4',
            video: true,
            download: () {},
            preview: Platform.environment['KHOANAS_PLAYER_VISUALS'] == null
                ? null
                : () async => {
                    'thumbnail':
                        '${Platform.environment['KHOANAS_PLAYER_VISUALS']}/fixture-poster.png',
                    'durationMs': 120000,
                  },
            options: PlaybackOptions(
              subtitles: [
                SubtitleTrack(
                  'Phim.vi.srt',
                  () async => parseSubtitle(utf8.encode(srt), 'Phim.vi.srt'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final visualFolder = Platform.environment['KHOANAS_PLAYER_VISUALS'];
    if (visualFolder != null) {
      await tester.runAsync(
        () => precacheImage(
          FileImage(File('$visualFolder/fixture-poster.png')),
          tester.element(find.byType(MediaViewer)),
        ).timeout(const Duration(seconds: 2), onTimeout: () {}),
      );
      await tester.pump();
    }
    return fake;
  }

  Future<void> option(WidgetTester tester, String title) async {
    await tester.tap(find.byTooltip('Cài đặt video'));
    await tester.pumpAndSettle();
    if ([
      'Lặp lại',
      'Tắt lặp lại',
      'Tắt tiếng',
      'Bật tiếng',
      'Rãnh âm thanh',
      'Lấp đầy màn hình',
      'Vừa màn hình',
    ].contains(title)) {
      await tester.tap(find.text('Cài đặt khác'));
      await tester.pumpAndSettle();
    }
    await tester.ensureVisible(find.text(title));
    await tester.tap(find.text(title));
    await tester.pumpAndSettle();
  }

  Future<void> close(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox());
    await tester.runAsync(() async {
      await Future<void>.delayed(const Duration(milliseconds: 20));
    });
    await tester.pumpAndSettle();
    expect(tester.takeException(), null);
  }

  testWidgets(
    'Speed, skip, repeat and mute reach the real controller interface',
    (tester) async {
      final fake = await open(tester);
      await option(tester, 'Tốc độ phát');
      await tester.tap(find.text('1.5x'));
      await tester.pumpAndSettle();
      expect(fake.speeds[0], 1.5);
      await tester.tap(find.byTooltip('Tiến 10 giây'));
      await tester.pumpAndSettle();
      expect(fake.positions[0], const Duration(seconds: 10));
      await tester.tap(find.byTooltip('Lùi 10 giây'));
      await tester.pumpAndSettle();
      expect(fake.positions[0], Duration.zero);
      await option(tester, 'Lặp lại');
      await option(tester, 'Tắt tiếng');
      expect(fake.loops[0], true);
      expect(fake.volumes[0], 0);
      await close(tester);
      expect(fake.disposed, contains(0));
    },
  );

  testWidgets(
    'Sidecar captions display and can be disabled; subtitle settings remain usable',
    (tester) async {
      await open(tester);
      await option(tester, 'Phụ đề');
      await tester.tap(find.text('Phim.vi.srt'));
      await tester.pumpAndSettle();
      expect(find.text('Xin chào Việt Nam'), findsOneWidget);
      await capture(tester, '01-player-subtitles-illustration');
      await option(tester, 'Phụ đề');
      await tester.tap(find.text('Cỡ chữ và đồng bộ'));
      await tester.pumpAndSettle();
      tester.view.physicalSize = const Size(640, 360);
      await tester.pumpAndSettle();
      expect(tester.takeException(), null);
      await tester.tap(find.text('Trễ 0,5 s'));
      await tester.pumpAndSettle();
      expect(find.text('Trễ phụ đề: 0.5 giây'), findsOneWidget);
      await capture(tester, '02-subtitle-settings-illustration');
      await tester.tap(find.text('Đặt lại'));
      await tester.pumpAndSettle();
      Navigator.of(tester.element(find.text('Cỡ chữ phụ đề'))).pop();
      await tester.pumpAndSettle();
      tester.view.physicalSize = const Size(390, 844);
      await tester.pumpAndSettle();
      await option(tester, 'Phụ đề');
      await tester.tap(find.text('Tắt'));
      await tester.pumpAndSettle();
      expect(find.text('Xin chào Việt Nam'), findsNothing);
      await close(tester);
    },
  );

  testWidgets(
    'Compact overflow replaces quality with file info without restarting playback',
    (tester) async {
      final fake = await open(tester);
      await tester.tap(find.byTooltip('Tiến 10 giây'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Cài đặt video'));
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsNothing);
      final popup = tester.getRect(
        find.byKey(const ValueKey('player-settings-popup')),
      );
      final anchor = tester.getRect(find.byTooltip('Cài đặt video'));
      expect(popup.bottom, lessThanOrEqualTo(anchor.top));
      expect(find.text('Chất lượng'), findsNothing);
      expect(find.text('Tùy chọn phát'), findsNothing);
      expect(
        find.text('Nghe tiếp khi tắt màn hình hoặc chuyển app'),
        findsNothing,
      );
      expect(find.byIcon(Icons.settings_outlined), findsOneWidget);
      await capture(tester, '06-compact-menu-illustration');
      await tester.tap(find.text('Thông tin tệp'));
      await tester.pumpAndSettle();
      expect(find.text('DANGKHOA/Album/Phim.mp4'), findsOneWidget);
      expect(find.text('100 B'), findsOneWidget);
      expect(find.text('1280 × 720'), findsOneWidget);
      expect(find.text('2:00'), findsOneWidget);
      expect(find.textContaining('http://'), findsNothing);
      expect(fake.streams.length, 1);
      expect(fake.positions[0], const Duration(seconds: 10));
      expect(fake.playing[0], true);
      await capture(tester, '07-file-info-illustration');
      await tester.tap(find.byTooltip('Quay lại menu'));
      await tester.pumpAndSettle();
      expect(find.text('Tốc độ phát'), findsOneWidget);
      expect(find.byType(BottomSheet), findsNothing);
      tester.view.physicalSize = const Size(640, 360);
      await tester.pumpAndSettle();
      final landscapePopup = tester.getRect(
        find.byKey(const ValueKey('player-settings-popup')),
      );
      expect(landscapePopup.left, greaterThanOrEqualTo(0));
      expect(landscapePopup.top, greaterThanOrEqualTo(0));
      expect(landscapePopup.right, lessThanOrEqualTo(640));
      expect(landscapePopup.bottom, lessThanOrEqualTo(360));
      expect(tester.takeException(), null);
      await close(tester);
    },
  );

  test('Unknown metadata is omitted rather than invented', () {
    final info = mediaFileInformation(
      name: 'Phim.mp4',
      playback: VideoPlayerValue.uninitialized(),
    );
    expect(info, {'Tên tệp': 'Phim.mp4', 'Loại tệp': 'MP4'});
    final details = mediaFileInformation(
      name: 'Phim.mp4',
      track: const VideoTrack(
        id: 'v',
        isSelected: true,
        codec: 'video/avc',
        frameRate: 29.97,
        bitrate: 2500000,
      ),
    );
    expect(details['Codec hình'], 'video/avc');
    expect(details['Tốc độ khung hình'], '29.97 fps');
    expect(details['Bitrate hình'], '2.50 Mb/s');
  });

  testWidgets(
    'Audio track choices and fullscreen work at small landscape sizes',
    (tester) async {
      final fake = await open(tester);
      await option(tester, 'Rãnh âm thanh');
      await tester.tap(find.text('English'));
      await tester.pumpAndSettle();
      expect(fake.audioTrack, 'en');
      tester.view.physicalSize = const Size(640, 360);
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      expect(find.byType(AppBar), findsNothing);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(AppBar), findsOneWidget);
      expect(tester.takeException(), null);
      await close(tester);
    },
  );

  testWidgets(
    'Exiting fullscreen restores portrait browsing; closing the viewer restores the Android browsing policy',
    (tester) async {
      await open(tester, portrait: true);
      expect(find.text('1.0x'), findsNothing);
      expect(find.byTooltip('Phụ đề'), findsNothing);
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      expect(orientationCalls.last, ['DeviceOrientation.portraitUp']);
      await capture(tester, '04-portrait-fullscreen-illustration');
      await tester.tap(find.byTooltip('Xoay ngang'));
      await tester.pumpAndSettle();
      expect(orientationCalls.last, [
        'DeviceOrientation.landscapeLeft',
        'DeviceOrientation.landscapeRight',
      ]);
      await tester.tap(find.byTooltip('Xoay dọc'));
      await tester.pumpAndSettle();
      expect(orientationCalls.last, ['DeviceOrientation.portraitUp']);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(orientationCalls.last, ['DeviceOrientation.portraitUp']);
      expect(find.byType(AppBar), findsOneWidget);
      await close(tester);
      expect(browsingRestoreCalls.last, {'portrait': true});
    },
  );

  testWidgets(
    'Portrait override does not replace the saved landscape browsing orientation',
    (tester) async {
      await open(tester);
      tester.view.physicalSize = const Size(844, 390);
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Xoay dọc'));
      await tester.pumpAndSettle();
      expect(orientationCalls.last, ['DeviceOrientation.portraitUp']);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(orientationCalls.last, ['DeviceOrientation.landscapeLeft']);
      await close(tester);
      expect(browsingRestoreCalls.last, {'portrait': false});
    },
  );

  testWidgets('Closing a fullscreen viewer restores browsing orientation', (
    tester,
  ) async {
    await open(tester);
    await tester.tap(find.byTooltip('Toàn màn hình'));
    await tester.pumpAndSettle();
    expect(orientationCalls.last, [
      'DeviceOrientation.landscapeLeft',
      'DeviceOrientation.landscapeRight',
    ]);
    await close(tester);
    expect(browsingRestoreCalls.last, {'portrait': true});
  });
  double controlsOpacity(WidgetTester tester) => tester
      .widget<AnimatedOpacity>(
        find
            .ancestor(
              of: find.byKey(const ValueKey('video-controls')),
              matching: find.byType(AnimatedOpacity),
            )
            .first,
      )
      .opacity;

  testWidgets(
    'Hidden controls need one tap to reveal and a second tap to toggle playing or paused video',
    (tester) async {
      final fake = await open(tester);
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      final surface = find.byKey(const ValueKey('video-gesture-surface'));
      final before = tester.getRect(surface);
      await tester.pump(const Duration(milliseconds: 3100));
      await tester.pump(const Duration(milliseconds: 200));
      expect(controlsOpacity(tester), 0);
      expect(tester.getRect(surface), before);
      await tester.tapAt(tester.getCenter(surface));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(fake.playing[0], true);
      expect(controlsOpacity(tester), 1);
      await tester.tapAt(tester.getCenter(surface));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(fake.playing[0], false);
      expect(controlsOpacity(tester), 1);
      await tester.pump(const Duration(milliseconds: 3100));
      await tester.pump(const Duration(milliseconds: 200));
      expect(controlsOpacity(tester), 0);
      await tester.tapAt(tester.getCenter(surface));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(fake.playing[0], false);
      expect(controlsOpacity(tester), 1);
      await tester.tapAt(tester.getCenter(surface));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(fake.playing[0], true);
      expect(controlsOpacity(tester), 1);
      await tester.pump(const Duration(milliseconds: 3100));
      await tester.pump(const Duration(milliseconds: 200));
      expect(controlsOpacity(tester), 0);
      await close(tester);
    },
  );

  testWidgets(
    'Double taps seek left/right without an accidental single-tap pause',
    (tester) async {
      final fake = await open(tester);
      for (var i = 0; i < 3; i++) {
        await tester.tap(find.byTooltip('Tiến 10 giây'));
        await tester.pumpAndSettle();
      }
      await tester.tap(find.byTooltip('Tạm dừng'));
      await tester.pumpAndSettle();
      expect(fake.playing[0], false);
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      final rect = tester.getRect(
        find.byKey(const ValueKey('video-gesture-surface')),
      );
      Future<void> doubleTap(Offset point) async {
        await tester.tapAt(point);
        await tester.pump(const Duration(milliseconds: 50));
        await tester.tapAt(point);
        await tester.pump(const Duration(milliseconds: 200));
      }

      await doubleTap(Offset(rect.right - rect.width * .1, rect.center.dy));
      expect(fake.positions[0], const Duration(seconds: 40));
      expect(fake.playing[0], false);
      expect(find.text('+10 giây'), findsOneWidget);
      await tester.pump(const Duration(milliseconds: 800));
      await doubleTap(Offset(rect.left + rect.width * .1, rect.center.dy));
      expect(fake.positions[0], const Duration(seconds: 30));
      expect(fake.playing[0], false);
      expect(find.text('−10 giây'), findsOneWidget);
      await tester.tapAt(
        tester.getCenter(find.byKey(const ValueKey('video-gesture-surface'))),
      );
      await tester.pump(const Duration(milliseconds: 400));
      expect(fake.playing[0], true);
      await doubleTap(Offset(rect.right - rect.width * .1, rect.center.dy));
      expect(fake.positions[0], const Duration(seconds: 40));
      expect(fake.playing[0], true);
      await tester.pump(const Duration(milliseconds: 3300));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 0);
      await doubleTap(Offset(rect.left + rect.width * .1, rect.center.dy));
      expect(fake.positions[0], const Duration(seconds: 30));
      expect(fake.playing[0], true);
      await close(tester);
    },
  );

  testWidgets(
    'Open settings prevents auto-hide and outside dismissal restarts the timer',
    (tester) async {
      await open(tester);
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Cài đặt video'));
      await tester.pumpAndSettle();
      await tester.pump(const Duration(seconds: 4));
      expect(controlsOpacity(tester), 1);
      expect(find.text('Thông tin tệp'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await tester.pump(const Duration(milliseconds: 3100));
      await tester.pump(const Duration(milliseconds: 200));
      expect(controlsOpacity(tester), 0);
      await close(tester);
    },
  );

  testWidgets(
    'Buffering keeps controls visible; completion reveals them then hides after inactivity',
    (tester) async {
      final fake = await open(tester);
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      await tester.pump(const Duration(milliseconds: 3300));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 0);
      fake.streams[0]!.add(
        platform.VideoEvent(eventType: platform.VideoEventType.bufferingStart),
      );
      await tester.pump();
      await tester.pump(const Duration(seconds: 4));
      expect(controlsOpacity(tester), 1);
      fake.streams[0]!.add(
        platform.VideoEvent(eventType: platform.VideoEventType.bufferingEnd),
      );
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 3300));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 0);
      fake.streams[0]!.add(
        platform.VideoEvent(eventType: platform.VideoEventType.completed),
      );
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 1);
      expect(find.byTooltip('Phát'), findsOneWidget);
      await tester.pump(const Duration(seconds: 4));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 0);
      await close(tester);
    },
  );

  testWidgets(
    'Entering fullscreen after completion hides controls and the rotate button after three seconds',
    (tester) async {
      final fake = await open(tester);
      fake.streams[0]!.add(
        platform.VideoEvent(eventType: platform.VideoEventType.completed),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Toàn màn hình'));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 1);
      await tester.pump(const Duration(milliseconds: 3300));
      await tester.pumpAndSettle();
      expect(controlsOpacity(tester), 0);
      expect(
        tester
            .widget<AnimatedOpacity>(
              find
                  .ancestor(
                    of: find.byTooltip('Xoay dọc'),
                    matching: find.byType(AnimatedOpacity),
                  )
                  .first,
            )
            .opacity,
        0,
      );
      await close(tester);
    },
  );

  testWidgets(
    'Short video with no measured fast connection waits for full buffer',
    (tester) async {
      final fake = FakePlayer()
        ..autoBuffer = false
        ..videoDuration = const Duration(seconds: 7);
      platform.VideoPlayerPlatform.instance = fake;
      final activity = <bool>[];
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(NasService.channel, (call) async {
            if (call.method == 'mediaPlayback') {
              activity.add((call.arguments as Map)['active'] as bool);
            }
            return null;
          });
      addTearDown(
        () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(NasService.channel, null),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: MediaViewer(
            url: 'http://127.0.0.1:1234/token/file',
            name: 'sample.mp4',
            video: true,
            download: () {},
          ),
        ),
      );
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(fake.playing[0], isNot(true));
      fake.streams[0]!.add(
        platform.VideoEvent(
          eventType: platform.VideoEventType.bufferingUpdate,
          buffered: [
            platform.DurationRange(Duration.zero, const Duration(seconds: 3)),
          ],
        ),
      );
      await tester.pump(const Duration(seconds: 1));
      expect(fake.playing[0], isNot(true));
      fake.streams[0]!.add(
        platform.VideoEvent(
          eventType: platform.VideoEventType.bufferingUpdate,
          buffered: [
            platform.DurationRange(Duration.zero, const Duration(seconds: 7)),
          ],
        ),
      );
      await tester.pumpAndSettle();
      expect(fake.playing[0], true);
      await close(tester);
      expect(activity, [true, false]);
    },
  );
  test(
    'Fast measured buffering opens early; slow network keeps safety margin',
    () {
      final value = VideoPlayerValue(
        duration: const Duration(minutes: 1),
        buffered: [DurationRange(Duration.zero, const Duration(seconds: 3))],
      );
      expect(
        hasPlaybackBuffer(value, 1, elapsed: const Duration(seconds: 1)),
        true,
      );
      expect(
        hasPlaybackBuffer(value, 1, elapsed: const Duration(seconds: 4)),
        false,
      );
      expect(
        hasPlaybackBuffer(value, 2, elapsed: const Duration(seconds: 1)),
        false,
      );
      final short = value.copyWith(duration: const Duration(seconds: 7));
      expect(
        hasPlaybackBuffer(short, 1, elapsed: const Duration(seconds: 3)),
        true,
      );
      expect(
        hasPlaybackBuffer(short, 1, elapsed: const Duration(seconds: 5)),
        false,
      );
      expect(
        hasPlaybackBuffer(
          value.copyWith(
            buffered: [
              DurationRange(
                const Duration(seconds: 1),
                const Duration(seconds: 30),
              ),
            ],
          ),
          1,
          elapsed: const Duration(seconds: 1),
        ),
        false,
      );
    },
  );

  testWidgets(
    'Background playback is opt in, has media controls, and cleans up',
    (tester) async {
      final calls = <String>[];
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(backgroundPlaybackChannel, (
        call,
      ) async {
        calls.add(call.method);
        return null;
      });
      addTearDown(
        () =>
            messenger.setMockMethodCallHandler(backgroundPlaybackChannel, null),
      );
      final fake = await open(tester);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      await tester.pump();
      expect(fake.playing[0], false);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      await option(tester, 'Phát nền');
      expect(calls, contains('enable'));
      await tester.tap(find.byTooltip('Phát'));
      await tester.pump();
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      await tester.pump(const Duration(seconds: 1));
      expect(fake.playing[0], true);
      await messenger.handlePlatformMessage(
        backgroundPlaybackChannel.name,
        const StandardMethodCodec().encodeMethodCall(
          const MethodCall('command', 'pause'),
        ),
        (_) {},
      );
      await tester.pump();
      expect(fake.playing[0], false);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await close(tester);
      expect(calls.last, 'disable');
    },
  );

  testWidgets('Buffering remains pausable and spinner clears on pause or end', (
    tester,
  ) async {
    final fake = await open(tester);
    fake.streams[0]!.add(
      platform.VideoEvent(eventType: platform.VideoEventType.bufferingStart),
    );
    await tester.pump();
    await tester.pump();
    expect(
      tester
          .widget<VideoPlayer>(find.byType(VideoPlayer))
          .controller
          .value
          .isBuffering,
      true,
    );
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(find.byTooltip('Tạm dừng'), findsOneWidget);
    await tester.tap(find.byTooltip('Tạm dừng'));
    await tester.pump();
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(fake.playing[0], false);
    await tester.tap(find.byTooltip('Phát'));
    await tester.pump();
    fake.streams[0]!.add(
      platform.VideoEvent(eventType: platform.VideoEventType.completed),
    );
    await tester.pump();
    await tester.pump();
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(find.byTooltip('Phát'), findsOneWidget);
    await tester.tap(find.byTooltip('Lùi 10 giây'));
    await tester.pump();
    await tester.pump();
    expect(find.byTooltip('Phát'), findsOneWidget);
    await close(tester);
  });

  testWidgets('Slow thumbnail does not delay opening and autoplaying video', (
    tester,
  ) async {
    final fake = FakePlayer();
    platform.VideoPlayerPlatform.instance = fake;
    final thumbnail = Completer<Map<String, dynamic>>();
    await tester.pumpWidget(
      MaterialApp(
        home: MediaViewer(
          url: 'http://127.0.0.1:1234/token/file',
          name: 'Phim.mp4',
          video: true,
          download: () {},
          preview: () => thumbnail.future,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(thumbnail.isCompleted, false);
    expect(fake.playing[0], true);
    thumbnail.complete({});
    await tester.pumpAndSettle();
    await close(tester);
  });
  testWidgets('Opening video starts playback without a second Play tap', (
    tester,
  ) async {
    final fake = await open(tester);
    expect(fake.streams.length, 1);
    expect(fake.playing[0], true);
    expect(find.byTooltip('Phát video'), findsNothing);
    await close(tester);
  });
}
