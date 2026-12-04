import 'dart:async';
import 'dart:io';
import 'dart:math' as math;

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:video_player/video_player.dart';

import 'playback_options.dart';
import 'playback_buffer.dart';
import 'background_playback.dart';
import 'file_information.dart';
import 'smb_service.dart';

class MediaViewer extends StatefulWidget {
  const MediaViewer({
    super.key,
    required this.url,
    required this.name,
    required this.video,
    required this.download,
    this.audio = false,
    this.edit,
    this.options = const PlaybackOptions(),
    this.preview,
    this.entry,
    this.filePath,
  });
  final String url, name;
  final NasEntry? entry;
  final String? filePath;
  final bool video, audio;
  final VoidCallback download;
  final Future<void> Function()? edit;
  final PlaybackOptions options;
  final Future<Map<String, dynamic>> Function()? preview;
  @override
  State<MediaViewer> createState() => _MediaViewerState();
}

class _PlaybackBack {
  const _PlaybackBack();
}

class _MediaViewerState extends State<MediaViewer> with WidgetsBindingObserver {
  final menuAnchor = GlobalKey();
  Timer? controlsTimer, seekFeedbackTimer, pendingVideoTapTimer;
  bool controlsVisible = true,
      touchingControls = false,
      observedPlaying = false;
  int popupDepth = 0;
  double doubleTapX = 0;
  int? seekFeedback;
  VideoPlayerController? player, pending;
  String? error, subtitleName;
  ClosedCaptionFile? captions;
  bool editing = false, switching = false, fullscreen = false, fill = false;
  bool looping = false, muted = false, loadingSubtitle = false;
  bool warming = false, foreground = true;
  bool background = false;
  bool playRequested = true;
  Timer? backgroundTimer;
  bool? portraitOverride;
  bool orientationChanged = false;
  List<DeviceOrientation> orientationsBeforeFullscreen = const [];
  double speed = 1, captionSize = 20;
  int generation = 0, subtitleGeneration = 0;
  Duration subtitleDelay = Duration.zero;
  List<VideoTrack> videoTracks = [];
  List<VideoAudioTrack> audioTracks = [];
  late final Future<Map<String, dynamic>> poster;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (widget.video) {
      backgroundPlaybackChannel.setMethodCallHandler((call) async {
        if (!mounted || call.method != 'command') return;
        switch (call.arguments) {
          case 'play':
            if (background || foreground) await changePlayback(true);
          case 'pause':
            await changePlayback(false);
          case 'stop':
            await changePlayback(false);
            await setBackground(false);
          case 'serviceStopped':
            if (background) await setBackground(false);
        }
        await updateBackground();
      });
    }
    if (widget.video) {
      unawaited(
        NasService.channel
            .invokeMethod<void>('mediaPlayback', {'active': true})
            .catchError((Object _) {}),
      );
    }
    poster = loadPoster();
    if (widget.video) openMedia();
  }

  Future<Map<String, dynamic>> loadPoster() async {
    if (!widget.video || widget.audio) return {};
    final data = <String, dynamic>{};
    try {
      data.addAll(await widget.preview?.call() ?? {});
    } catch (_) {}
    try {
      final url = data['thumbnail'] == null
          ? await widget.options.posterUrl?.call().timeout(
              const Duration(seconds: 3),
            )
          : null;
      if (url != null) data['posterUrl'] = url;
    } catch (_) {}
    return data;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    if (!background &&
        (state == AppLifecycleState.paused ||
            state == AppLifecycleState.inactive)) {
      unawaited(changePlayback(false));
    }
  }

  Map<String, Object> backgroundState() => {
    'name': widget.name,
    'playing': playRequested && !(player?.value.isCompleted ?? true),
    'buffering': player?.value.isBuffering ?? false,
    'position': player?.value.position.inMilliseconds ?? 0,
    'duration': player?.value.duration.inMilliseconds ?? 0,
    'speed': speed,
  };

  Future<void> updateBackground() async {
    if (!background || !mounted) return;
    if (player?.value.isCompleted == true || player?.value.hasError == true) {
      await setBackground(false);
      return;
    }
    try {
      await backgroundPlaybackChannel.invokeMethod<void>(
        'update',
        backgroundState(),
      );
    } catch (_) {}
  }

  Future<void> setBackground(bool enabled) async {
    if (enabled == background) return;
    try {
      if (enabled) {
        await backgroundPlaybackChannel.invokeMethod<void>(
          'enable',
          backgroundState(),
        );
        if (!mounted) {
          await backgroundPlaybackChannel.invokeMethod<void>('disable');
          return;
        }
        setState(() => background = true);
        backgroundTimer = Timer.periodic(
          const Duration(seconds: 1),
          (_) => unawaited(updateBackground()),
        );
      } else {
        backgroundTimer?.cancel();
        if (mounted) setState(() => background = false);
        if (!foreground) await changePlayback(false);
        await backgroundPlaybackChannel.invokeMethod<void>('disable');
      }
    } catch (failure) {
      message(readableError(failure, operation: UserOperation.playback));
    }
  }

  void message(String text) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
    }
  }

  Future<void> action(Future<void> Function() run) async {
    try {
      await run();
    } catch (failure) {
      message(readableError(failure, operation: UserOperation.playback));
    }
  }

  bool get canHideControls =>
      mounted &&
      fullscreen &&
      !widget.audio &&
      popupDepth == 0 &&
      !touchingControls &&
      player?.value.isInitialized == true &&
      player?.value.isBuffering != true;

  void resetControls({bool show = true}) {
    controlsTimer?.cancel();
    if (!mounted) return;
    if (show && !controlsVisible) setState(() => controlsVisible = true);
    if (canHideControls) {
      controlsTimer = Timer(const Duration(seconds: 3), () {
        if (canHideControls) setState(() => controlsVisible = false);
      });
    }
  }

  Future<void> tapVideo() async {
    resetControls();
    await changePlayback(!(playRequested && player?.value.isCompleted != true));
  }

  void handleVideoTap(double width) {
    final revealOnly = fullscreen && !controlsVisible;
    resetControls();
    if (pendingVideoTapTimer != null) {
      pendingVideoTapTimer!.cancel();
      pendingVideoTapTimer = null;
      unawaited(doubleTapVideo(width));
      return;
    }
    scheduleSingleVideoTap(revealOnly: revealOnly);
  }

  void scheduleSingleVideoTap({required bool revealOnly}) {
    pendingVideoTapTimer?.cancel();
    pendingVideoTapTimer = Timer(const Duration(milliseconds: 300), () {
      pendingVideoTapTimer = null;
      if (!revealOnly) unawaited(tapVideo());
    });
  }

  Future<void> doubleTapVideo(double width) async {
    resetControls();
    final seconds = doubleTapX < width * .4
        ? -10
        : doubleTapX > width * .6
        ? 10
        : 0;
    if (seconds == 0 || player == null) return;
    await action(
      () => player!.seekTo(
        skipPosition(player!.value.position, player!.value.duration, seconds),
      ),
    );
    if (!mounted) return;
    setState(() => seekFeedback = seconds);
    seekFeedbackTimer?.cancel();
    seekFeedbackTimer = Timer(const Duration(milliseconds: 700), () {
      if (mounted) setState(() => seekFeedback = null);
    });
    resetControls();
  }

  Future<void> changePlayback(bool playing) async {
    if (!mounted) return;
    setState(() => playRequested = playing);
    await action(() async {
      if (playing) {
        await player?.play();
      } else {
        await player?.pause();
      }
    });
    await updateBackground();
    resetControls();
  }

  Future<void> openMedia() async {
    if (switching) return;
    final token = ++generation;
    final old = player;
    final wasPlaying = old == null ? true : playRequested;
    final position = old?.value.position ?? Duration.zero;
    VideoPlayerController? next;
    final openingTime = Stopwatch()..start();
    var committed = false;
    setState(() {
      switching = true;
      error = null;
      playRequested = wasPlaying;
    });
    try {
      await old?.pause();
      final url = widget.url;
      if (!mounted || token != generation) return;
      next = VideoPlayerController.networkUrl(
        Uri.parse(url),
        videoPlayerOptions: VideoPlayerOptions(allowBackgroundPlayback: true),
      );
      pending = next;
      // Remote MP4s may keep metadata at the end of the file. Give slow WAN
      // links time to satisfy the first range request before aborting startup.
      await next.initialize().timeout(const Duration(seconds: 60));
      if (!mounted || token != generation) return;
      await next.setPlaybackSpeed(speed);
      await next.setLooping(looping);
      await next.setVolume(muted ? 0 : 1);
      await next.setClosedCaptionFile(
        captions == null ? null : Future.value(captions),
      );
      next.setCaptionOffset(-subtitleDelay);
      if (position > Duration.zero) {
        await next.seekTo(skipPosition(position, next.value.duration, 0));
      }
      if (!mounted || token != generation) return;
      if (!widget.audio) {
        setState(() => warming = true);
        for (
          var attempt = 0;
          !hasPlaybackBuffer(next.value, speed, elapsed: openingTime.elapsed);
          attempt++
        ) {
          if (!mounted || token != generation) return;
          if (next.value.hasError || attempt >= 300) {
            throw StateError('Insufficient playback buffer');
          }
          await Future<void>.delayed(const Duration(milliseconds: 200));
        }
        if (!mounted || token != generation) return;
      }
      if (!mounted || token != generation) return;
      setState(() {
        player = next;
        pending = null;
        videoTracks = [];
        audioTracks = [];
      });
      final opened = next;
      opened.addListener(() {
        if (mounted && generation == token && player == opened) {
          final active =
              opened.value.isPlaying &&
              !opened.value.isBuffering &&
              !opened.value.isCompleted;
          if (active != observedPlaying) {
            observedPlaying = active;
            resetControls(show: !active);
          }
        }
        if (mounted &&
            generation == token &&
            player == opened &&
            opened.value.isCompleted &&
            !opened.value.isLooping &&
            playRequested) {
          setState(() => playRequested = false);
        }
      });
      committed = true;
      if (playRequested && (foreground || background)) {
        await changePlayback(true);
      }
      unawaited(readTracks(next, token));
      if (old != null) unawaited(old.dispose().catchError((_) {}));
    } catch (failure) {
      if (mounted && token == generation) {
        if (old == null) {
          setState(
            () => error = warming
                ? 'Dữ liệu tới quá chậm để phát ổn định. Kiểm tra mạng rồi thử lại, hoặc tải video về để xem.'
                : readableError(failure, operation: UserOperation.playback),
          );
        } else {
          message('Chưa mở lại được video. Giữ phiên đang phát.');
          if (playRequested && (foreground || background)) {
            await action(old.play);
          }
        }
      }
    } finally {
      if (!committed && next != null) {
        unawaited(next.dispose().catchError((_) {}));
      }
      if (mounted && token == generation) {
        setState(() {
          switching = false;
          warming = false;
          pending = null;
        });
      }
    }
  }

  Future<void> readTracks(VideoPlayerController current, int token) async {
    try {
      final tracks = await Future.wait([
        current.isVideoTrackSupportAvailable()
            ? current.getVideoTracks()
            : Future.value(<VideoTrack>[]),
        current.isAudioTrackSupportAvailable()
            ? current.getAudioTracks()
            : Future.value(<VideoAudioTrack>[]),
      ]).timeout(const Duration(seconds: 3));
      if (mounted && generation == token && player == current) {
        setState(() {
          videoTracks = List<VideoTrack>.from(tracks[0]);
          audioTracks = List<VideoAudioTrack>.from(tracks[1]);
        });
      }
    } catch (_) {
      /* Track metadata must not delay or stop playback. */
    }
  }

  Future<void> chooseSubtitle(SubtitleTrack? track) async {
    final token = ++subtitleGeneration;
    setState(() => loadingSubtitle = track != null);
    try {
      final loaded = await track?.load().timeout(const Duration(seconds: 20));
      if (!mounted || token != subtitleGeneration) return;
      await player?.setClosedCaptionFile(
        loaded == null ? null : Future.value(loaded),
      );
      if (!mounted || token != subtitleGeneration) return;
      setState(() {
        captions = loaded;
        subtitleName = track?.name;
      });
    } catch (failure) {
      message(readableError(failure, operation: UserOperation.subtitle));
    } finally {
      if (mounted && token == subtitleGeneration) {
        setState(() => loadingSubtitle = false);
      }
    }
  }

  Future<void> localSubtitle() async {
    try {
      final file = await FilePicker.pickFile(
        type: FileType.custom,
        allowedExtensions: ['srt', 'vtt'],
      );
      if (!mounted || file == null) return;
      if (file.path == null) throw const FormatException();
      await chooseSubtitle(
        SubtitleTrack(file.name, () async {
          final input = File(file.path!);
          if (await input.length() > subtitleByteLimit) {
            throw const FormatException();
          }
          return parseSubtitle(
            await readSubtitleBytes(input.openRead()),
            file.name,
          );
        }),
      );
    } catch (failure) {
      message(readableError(failure, operation: UserOperation.subtitle));
    }
  }

  Future<void> setFullscreen(bool enabled) async {
    if (!mounted) return;
    if (enabled && !fullscreen) {
      orientationsBeforeFullscreen =
          MediaQuery.orientationOf(context) == Orientation.portrait
          ? [DeviceOrientation.portraitUp]
          : [DeviceOrientation.landscapeLeft];
    }
    orientationChanged = true;
    setState(() {
      fullscreen = enabled;
      controlsVisible = true;
      if (!enabled) portraitOverride = null;
    });
    await SystemChrome.setPreferredOrientations(
      enabled
          ? playbackOrientations(
              fullscreen: true,
              aspectRatio: player?.value.aspectRatio ?? 1,
              portrait: portraitOverride,
            )
          : orientationsBeforeFullscreen,
    );
    if (!mounted) return;
    await SystemChrome.setEnabledSystemUIMode(
      enabled ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge,
    );
    resetControls();
  }

  bool get videoPortrait =>
      portraitOverride ?? (player?.value.aspectRatio ?? 1) < 1;

  Future<void> rotateVideo() async {
    setState(() => portraitOverride = !videoPortrait);
    await setFullscreen(true);
  }

  Widget menuRow(
    IconData icon,
    String title,
    VoidCallback tap, {
    String? value,
    bool arrow = true,
  }) => ListTile(
    leading: Icon(icon, size: 21),
    title: Text(title),
    onTap: tap,
    trailing: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (value != null)
          Text(
            value,
            style: const TextStyle(color: Colors.white70, fontSize: 13),
          ),
        if (arrow) ...[
          const SizedBox(width: 8),
          const Icon(Icons.chevron_right, size: 18),
        ],
      ],
    ),
  );

  Future<void> playbackMenu() => select<int>(
    null,
    (done) => [
      menuRow(Icons.speed, 'Tốc độ phát', () => done(0), value: '${speed}x'),
      if (!widget.audio)
        menuRow(
          Icons.closed_caption_outlined,
          'Phụ đề',
          () => done(2),
          value: loadingSubtitle
              ? 'Đang đọc…'
              : subtitleName == null
              ? 'Tắt'
              : 'Bật',
        ),
      menuRow(
        Icons.headphones_outlined,
        background ? 'Tắt phát nền' : 'Phát nền',
        () => done(8),
        value: background ? 'Bật' : 'Tắt',
        arrow: false,
      ),
      if (!widget.audio)
        menuRow(
          Icons.screen_rotation,
          videoPortrait ? 'Xoay ngang' : 'Xoay dọc',
          () => done(7),
          arrow: false,
        ),
      menuRow(Icons.info_outline, 'Thông tin tệp', () => done(1)),
      const Divider(height: 1, color: Colors.white12),
      menuRow(Icons.tune, 'Cài đặt khác', () => done(9)),
    ],
    (option) async {
      switch (option) {
        case 0:
          await speedMenu();
        case 1:
          await fileInformation();
        case 2:
          await subtitleMenu();
        case 7:
          await rotateVideo();
        case 8:
          await setBackground(!background);
        case 9:
          await advancedMenu();
      }
    },
  );

  Future<void> advancedMenu() => select<int>(
    'Cài đặt khác',
    (done) => [
      menuRow(
        Icons.repeat,
        looping ? 'Tắt lặp lại' : 'Lặp lại',
        () => done(0),
        value: looping ? 'Bật' : 'Tắt',
        arrow: false,
      ),
      menuRow(
        muted ? Icons.volume_off : Icons.volume_up,
        muted ? 'Bật tiếng' : 'Tắt tiếng',
        () => done(1),
        arrow: false,
      ),
      if (!widget.audio)
        menuRow(
          Icons.fit_screen,
          fill ? 'Vừa màn hình' : 'Lấp đầy màn hình',
          () => done(2),
          arrow: false,
        ),
      if (audioTracks.length > 1)
        menuRow(Icons.audiotrack, 'Rãnh âm thanh', () => done(3)),
    ],
    (option) async {
      switch (option) {
        case 0:
          await player?.setLooping(!looping);
          if (mounted) setState(() => looping = !looping);
        case 1:
          await player?.setVolume(muted ? 1 : 0);
          if (mounted) setState(() => muted = !muted);
        case 2:
          if (mounted) setState(() => fill = !fill);
        case 3:
          await audioMenu();
      }
    },
  );

  @override
  void dispose() {
    generation++;
    subtitleGeneration++;
    WidgetsBinding.instance.removeObserver(this);
    backgroundTimer?.cancel();
    controlsTimer?.cancel();
    seekFeedbackTimer?.cancel();
    pendingVideoTapTimer?.cancel();
    if (widget.video) {
      backgroundPlaybackChannel.setMethodCallHandler(null);
      unawaited(
        backgroundPlaybackChannel
            .invokeMethod<void>('disable')
            .catchError((Object _) {}),
      );
    }
    if (widget.video) {
      unawaited(
        NasService.channel
            .invokeMethod<void>('mediaPlayback', {'active': false})
            .catchError((Object _) {}),
      );
    }
    final current = player;
    final opening = pending;
    if (current != null) unawaited(current.dispose().catchError((_) {}));
    if (opening != null && opening != current) {
      unawaited(opening.dispose().catchError((_) {}));
    }
    if (orientationChanged) {
      unawaited(SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge));
      unawaited(restoreBrowsingOrientation());
    }
    super.dispose();
  }

  Future<void> restoreBrowsingOrientation() async {
    try {
      final restored = await NasService.channel.invokeMethod<bool>(
        'restoreBrowsingOrientation',
        {
          'portrait': orientationsBeforeFullscreen.contains(
            DeviceOrientation.portraitUp,
          ),
        },
      );
      if (restored == true) return;
    } catch (_) {
      // Older platforms can still release the video orientation override.
    }
    await SystemChrome.setPreferredOrientations([]);
  }

  Future<T?> playerPopup<T>(WidgetBuilder builder) async {
    popupDepth++;
    controlsTimer?.cancel();
    if (mounted && !controlsVisible) setState(() => controlsVisible = true);
    try {
      return await showGeneralDialog<T>(
        context: context,
        barrierDismissible: true,
        barrierLabel: 'Đóng menu',
        barrierColor: Colors.transparent,
        transitionDuration: const Duration(milliseconds: 100),
        transitionBuilder: (_, animation, _, child) =>
            FadeTransition(opacity: animation, child: child),
        pageBuilder: (popup, _, _) => LayoutBuilder(
          builder: (_, bounds) {
            final insets = MediaQuery.paddingOf(popup);
            final overlay =
                Navigator.of(context).overlay!.context.findRenderObject()
                    as RenderBox;
            final anchor =
                menuAnchor.currentContext?.findRenderObject() as RenderBox?;
            final point =
                anchor?.localToGlobal(Offset.zero, ancestor: overlay) ??
                Offset(bounds.maxWidth - 24, bounds.maxHeight - 56);
            final right = point.dx + (anchor?.size.width ?? 0);
            final width = math.min(280.0, bounds.maxWidth - 16);
            final left = (right - width).clamp(
              8.0,
              bounds.maxWidth - width - 8,
            );
            var bottom = math.max(
              insets.bottom + 8,
              bounds.maxHeight - point.dy + 8,
            );
            var height = bounds.maxHeight - bottom - insets.top - 8;
            if (height < 120) {
              bottom = insets.bottom + 8;
              height = bounds.maxHeight - bottom - insets.top - 8;
            }
            return Stack(
              children: [
                Positioned(
                  left: left,
                  bottom: bottom,
                  width: width,
                  child: ConstrainedBox(
                    constraints: BoxConstraints(maxHeight: math.max(0, height)),
                    child: Theme(
                      data: ThemeData.dark(useMaterial3: true).copyWith(
                        colorScheme: const ColorScheme.dark(
                          surface: Color(0xff212121),
                          primary: Colors.white,
                          onPrimary: Colors.black,
                        ),
                        listTileTheme: const ListTileThemeData(
                          iconColor: Colors.white,
                          textColor: Colors.white,
                          minTileHeight: 44,
                          minLeadingWidth: 24,
                          horizontalTitleGap: 12,
                          contentPadding: EdgeInsets.symmetric(horizontal: 14),
                          titleTextStyle: TextStyle(
                            fontFamily: 'Roboto',
                            fontSize: 14,
                            color: Colors.white,
                          ),
                        ),
                      ),
                      child: Builder(
                        builder: (dark) => Material(
                          key: const ValueKey('player-settings-popup'),
                          color: const Color(0xed181818),
                          elevation: 4,
                          borderRadius: BorderRadius.circular(12),
                          clipBehavior: Clip.antiAlias,
                          child: DefaultTextStyle(
                            style: Theme.of(dark).textTheme.bodyMedium!
                                .copyWith(color: Colors.white),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 6),
                              child: SizedBox(
                                width: double.infinity,
                                child: Builder(builder: builder),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            );
          },
        ),
      );
    } finally {
      popupDepth--;
      resetControls();
    }
  }

  Widget popupHeading(BuildContext popup, String title) => Row(
    children: [
      IconButton(
        tooltip: 'Quay lại menu',
        icon: const Icon(Icons.arrow_back, size: 20),
        onPressed: () => Navigator.pop(popup, const _PlaybackBack()),
      ),
      Expanded(
        child: Text(
          title,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
      ),
    ],
  );

  Future<void> select<T>(
    String? title,
    List<Widget> Function(void Function(T value) done) items,
    Future<void> Function(T value) apply,
  ) async {
    final selected = await playerPopup<Object>(
      (sheet) => SafeArea(
        top: false,
        bottom: false,
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(sheet).height * .8,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (title != null) popupHeading(sheet, title),
                ...items((value) => Navigator.pop(sheet, value)),
                const SizedBox(height: 12),
              ],
            ),
          ),
        ),
      ),
    );
    if (!mounted) return;
    if (selected is _PlaybackBack) {
      await playbackMenu();
    } else if (selected != null) {
      await action(() => apply(selected as T));
    }
  }

  Future<void> speedMenu() => select<double>(
    'Tốc độ phát',
    (done) => [
      for (final rate in playbackSpeeds)
        ListTile(
          title: Text('${rate}x'),
          trailing: rate == speed ? const Icon(Icons.check) : null,
          onTap: () => done(rate),
        ),
    ],
    (rate) async {
      await player?.setPlaybackSpeed(rate);
      if (mounted) setState(() => speed = rate);
    },
  );

  Future<void> fileInformation() async {
    VideoTrack? selected;
    for (final track in videoTracks) {
      if (track.isSelected) {
        selected = track;
        break;
      }
    }
    if (selected == null && videoTracks.length == 1) {
      selected = videoTracks.single;
    }
    final rows = mediaFileInformation(
      name: widget.name,
      entry: widget.entry,
      path: widget.filePath,
      playback: player?.value,
      track: selected,
    );
    final back = await playerPopup<Object>(
      (popup) => FileInformationSheet(
        rows: rows,
        heading: popupHeading(popup, 'Thông tin tệp'),
      ),
    );
    if (back is _PlaybackBack && mounted) await playbackMenu();
  }

  Future<void> audioMenu() => select<int>(
    'Rãnh âm thanh',
    (done) => [
      for (var i = 0; i < audioTracks.length; i++)
        ListTile(
          title: Text(
            audioTracks[i].label ??
                audioTracks[i].language ??
                'Âm thanh ${i + 1}',
          ),
          trailing: audioTracks[i].isSelected ? const Icon(Icons.check) : null,
          onTap: () => done(i),
        ),
    ],
    (index) async {
      final current = player;
      await current?.selectAudioTrack(audioTracks[index].id);
      final tracks = await current?.getAudioTracks();
      if (mounted && player == current && tracks != null) {
        setState(() => audioTracks = tracks);
      }
    },
  );

  Future<void> subtitleMenu() => select<int>(
    'Phụ đề',
    (done) => [
      ListTile(
        title: const Text('Tắt'),
        trailing: captions == null ? const Icon(Icons.check) : null,
        onTap: () => done(-1),
      ),
      for (var i = 0; i < widget.options.subtitles.length; i++)
        ListTile(
          title: Text(widget.options.subtitles[i].name),
          trailing: subtitleName == widget.options.subtitles[i].name
              ? const Icon(Icons.check)
              : null,
          onTap: () => done(i),
        ),
      ListTile(
        leading: const Icon(Icons.folder_open),
        title: const Text('Chọn SRT/VTT trên điện thoại'),
        onTap: () => done(-2),
      ),
      if (captions != null)
        ListTile(
          leading: const Icon(Icons.tune),
          title: const Text('Cỡ chữ và đồng bộ'),
          onTap: () => done(-3),
        ),
      if (widget.options.subtitles.isEmpty)
        const Padding(
          padding: EdgeInsets.all(16),
          child: Text(
            'Đặt phim.vi.srt hoặc phim.vtt cạnh phim.mp4. Phụ đề nhúng trong video chưa được hỗ trợ.',
          ),
        ),
    ],
    (index) async {
      if (index == -2) {
        await localSubtitle();
      } else if (index == -3) {
        await subtitleSettings();
      } else {
        await chooseSubtitle(
          index == -1 ? null : widget.options.subtitles[index],
        );
      }
    },
  );

  Future<void> subtitleSettings() => playerPopup<void>(
    (sheet) => SafeArea(
      top: false,
      bottom: false,
      child: SingleChildScrollView(
        child: StatefulBuilder(
          builder: (sheet, update) {
            void change(VoidCallback run) {
              setState(run);
              update(() {});
            }

            return Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text('Cỡ chữ phụ đề'),
                  Slider(
                    value: captionSize,
                    min: 14,
                    max: 32,
                    divisions: 9,
                    label: '${captionSize.round()}',
                    onChanged: (value) => change(() => captionSize = value),
                  ),
                  Text(
                    'Trễ phụ đề: ${(subtitleDelay.inMilliseconds / 1000).toStringAsFixed(1)} giây',
                  ),
                  Wrap(
                    alignment: WrapAlignment.center,
                    children: [
                      for (final delta in [-500, 500])
                        TextButton(
                          onPressed: () => change(() {
                            subtitleDelay = Duration(
                              milliseconds:
                                  (subtitleDelay.inMilliseconds + delta).clamp(
                                    -30000,
                                    30000,
                                  ),
                            );
                            player?.setCaptionOffset(-subtitleDelay);
                          }),
                          child: Text(delta < 0 ? 'Sớm 0,5 s' : 'Trễ 0,5 s'),
                        ),
                      TextButton(
                        onPressed: () => change(() {
                          subtitleDelay = Duration.zero;
                          player?.setCaptionOffset(Duration.zero);
                        }),
                        child: const Text('Đặt lại'),
                      ),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
      ),
    ),
  );

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !editing && !fullscreen,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop && fullscreen) unawaited(setFullscreen(false));
    },
    child: Scaffold(
      backgroundColor: Colors.black,
      appBar: fullscreen
          ? null
          : AppBar(
              backgroundColor: Colors.black,
              foregroundColor: Colors.white,
              title: Text(
                widget.name,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              actions: [
                if (widget.edit != null)
                  IconButton(
                    tooltip: 'Cắt và xoay ảnh',
                    icon: const Icon(Icons.edit_outlined),
                    onPressed: editing
                        ? null
                        : () async {
                            setState(() => editing = true);
                            try {
                              await widget.edit!();
                            } catch (failure) {
                              message(
                                readableError(
                                  failure,
                                  operation: UserOperation.edit,
                                ),
                              );
                            } finally {
                              if (mounted) setState(() => editing = false);
                            }
                          },
                  ),
                IconButton(
                  tooltip: 'Tải xuống',
                  icon: const Icon(Icons.download),
                  onPressed: editing
                      ? null
                      : () {
                          Navigator.pop(context);
                          widget.download();
                        },
                ),
              ],
            ),
      body: editing
          ? const Center(child: CircularProgressIndicator())
          : widget.video
          ? video()
          : Center(
              child: InteractiveViewer(
                maxScale: 5,
                child: Image.network(
                  widget.url,
                  cacheWidth: 2048,
                  loadingBuilder: (context, child, progress) => progress == null
                      ? child
                      : const Center(child: CircularProgressIndicator()),
                  errorBuilder: (_, failure, _) => Text(
                    readableError(failure, operation: UserOperation.preview),
                    style: TextStyle(color: Colors.white),
                  ),
                ),
              ),
            ),
    ),
  );

  Widget video() {
    if (error != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.all(24),
              child: Text(error!, style: const TextStyle(color: Colors.white)),
            ),
            TextButton(onPressed: openMedia, child: const Text('Thử lại')),
          ],
        ),
      );
    }
    final controller = player;
    if (controller == null) {
      if (widget.audio) {
        return const Center(child: CircularProgressIndicator());
      }
      return FutureBuilder<Map<String, dynamic>>(
        future: poster,
        builder: (context, snapshot) {
          final data = snapshot.data ?? {};
          final file = data['thumbnail'] as String?;
          final url = data['posterUrl'] as String?;
          final duration = (data['durationMs'] as num?)?.toInt() ?? 0;
          return Stack(
            fit: StackFit.expand,
            children: [
              if (url != null)
                Image.network(
                  url,
                  fit: BoxFit.contain,
                  cacheWidth: 1280,
                  errorBuilder: (_, _, _) => const SizedBox(),
                )
              else if (file != null)
                Image.file(
                  File(file),
                  fit: BoxFit.contain,
                  errorBuilder: (_, _, _) => const SizedBox(),
                ),
              Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const CircularProgressIndicator(color: Colors.white),
                    const SizedBox(height: 10),
                    Text(
                      duration > 0
                          ? '${warming ? 'Đang đệm video' : 'Đang mở video'} · ${formatDuration(Duration(milliseconds: duration))}'
                          : warming
                          ? 'Đang đệm video…'
                          : 'Đang mở video…',
                      style: const TextStyle(color: Colors.white),
                    ),
                  ],
                ),
              ),
            ],
          );
        },
      );
    }
    return ValueListenableBuilder<VideoPlayerValue>(
      valueListenable: controller,
      builder: (context, value, _) {
        if (value.hasError) {
          return Center(
            child: Text(
              readableError(
                PlatformException(
                  code: 'PLAYBACK',
                  message: value.errorDescription,
                ),
                operation: UserOperation.playback,
              ),
              style: const TextStyle(color: Colors.white),
            ),
          );
        }
        final ready = value.isInitialized && !switching;
        final requested =
            playRequested &&
            !value.isCompleted &&
            value.position < value.duration;
        final visible = !fullscreen || controlsVisible || value.isBuffering;
        Widget fadeControls(Widget child) => IgnorePointer(
          ignoring: !visible,
          child: ExcludeSemantics(
            excluding: !visible,
            child: AnimatedOpacity(
              opacity: visible ? 1 : 0,
              duration: const Duration(milliseconds: 150),
              child: child,
            ),
          ),
        );
        final picture = LayoutBuilder(
          builder: (_, bounds) => GestureDetector(
            key: const ValueKey('video-gesture-surface'),
            behavior: HitTestBehavior.opaque,
            onTapDown: ready && !widget.audio
                ? (details) => doubleTapX = details.localPosition.dx
                : null,
            onTap: ready && !widget.audio
                ? () => handleVideoTap(bounds.maxWidth)
                : null,
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (widget.audio)
                  const Center(
                    child: Icon(
                      Icons.music_note,
                      size: 96,
                      color: Colors.white,
                    ),
                  )
                else
                  Center(
                    child: ClipRect(
                      child: SizedBox.expand(
                        child: FittedBox(
                          fit: fill ? BoxFit.cover : BoxFit.contain,
                          child: SizedBox(
                            width: value.size.width,
                            height: value.size.height,
                            child: VideoPlayer(controller),
                          ),
                        ),
                      ),
                    ),
                  ),
                if (value.caption.text.isNotEmpty)
                  Positioned(
                    left: 12,
                    right: 12,
                    bottom: fullscreen && visible ? 100 : 20,
                    child: IgnorePointer(
                      child: Center(
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 4,
                          ),
                          color: Colors.black.withValues(alpha: .7),
                          child: Text(
                            value.caption.text,
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: Colors.white,
                              fontSize: captionSize,
                              height: 1.35,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                if (switching || (value.isBuffering && requested))
                  const Center(child: CircularProgressIndicator()),
                if (seekFeedback != null)
                  Align(
                    alignment: seekFeedback! < 0
                        ? const Alignment(-.65, 0)
                        : const Alignment(.65, 0),
                    child: IgnorePointer(
                      child: Container(
                        padding: const EdgeInsets.all(18),
                        decoration: const BoxDecoration(
                          color: Colors.black54,
                          shape: BoxShape.circle,
                        ),
                        child: Column(
                          key: const ValueKey('seek-feedback'),
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              seekFeedback! < 0
                                  ? Icons.replay_10
                                  : Icons.forward_10,
                              color: Colors.white,
                            ),
                            Text(
                              '${seekFeedback! > 0 ? '+' : '−'}10 giây',
                              style: const TextStyle(color: Colors.white),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        );
        final bar = playbackControls(controller, value, ready, requested);
        if (!fullscreen) {
          return Column(
            children: [
              Expanded(child: picture),
              bar,
            ],
          );
        }
        // Controls overlay the video so hiding them does not resize the image.
        return Stack(
          fit: StackFit.expand,
          children: [
            picture,
            Positioned(left: 0, right: 0, bottom: 0, child: fadeControls(bar)),
            if (!widget.audio)
              Positioned(
                top: MediaQuery.paddingOf(context).top + 4,
                right: 4,
                child: fadeControls(
                  control(
                    videoPortrait ? 'Xoay ngang' : 'Xoay dọc',
                    Icons.screen_rotation,
                    () => action(rotateVideo),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }

  Widget playbackControls(
    VideoPlayerController controller,
    VideoPlayerValue value,
    bool ready,
    bool requested,
  ) => Listener(
    key: const ValueKey('video-controls'),
    onPointerDown: (_) {
      touchingControls = true;
      pendingVideoTapTimer?.cancel();
      pendingVideoTapTimer = null;
      resetControls();
    },
    onPointerUp: (_) {
      touchingControls = false;
      resetControls();
    },
    onPointerCancel: (_) {
      touchingControls = false;
      resetControls();
    },
    child: Container(
      decoration: fullscreen
          ? const BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Colors.transparent, Colors.black87],
              ),
            )
          : null,
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              VideoProgressIndicator(
                controller,
                allowScrubbing: ready,
                padding: const EdgeInsets.symmetric(vertical: 10),
              ),
              Row(
                children: [
                  control(
                    'Lùi 10 giây',
                    Icons.replay_10,
                    ready
                        ? () => action(
                            () => controller.seekTo(
                              skipPosition(value.position, value.duration, -10),
                            ),
                          )
                        : null,
                  ),
                  control(
                    requested ? 'Tạm dừng' : 'Phát',
                    requested ? Icons.pause : Icons.play_arrow,
                    ready ? () => unawaited(changePlayback(!requested)) : null,
                  ),
                  control(
                    'Tiến 10 giây',
                    Icons.forward_10,
                    ready
                        ? () => action(
                            () => controller.seekTo(
                              skipPosition(value.position, value.duration, 10),
                            ),
                          )
                        : null,
                  ),
                  Expanded(
                    child: Text(
                      '${formatDuration(value.position)} / ${formatDuration(value.duration)}',
                      maxLines: 1,
                      style: const TextStyle(color: Colors.white, fontSize: 12),
                    ),
                  ),
                  SizedBox(
                    key: menuAnchor,
                    child: control(
                      'Cài đặt video',
                      Icons.settings_outlined,
                      ready ? playbackMenu : null,
                    ),
                  ),
                  if (!widget.audio)
                    control(
                      fullscreen ? 'Thoát toàn màn hình' : 'Toàn màn hình',
                      fullscreen ? Icons.fullscreen_exit : Icons.fullscreen,
                      () => action(() => setFullscreen(!fullscreen)),
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    ),
  );

  Widget control(String tooltip, IconData icon, VoidCallback? onPressed) =>
      IconButton(
        tooltip: tooltip,
        color: Colors.white,
        disabledColor: Colors.white38,
        onPressed: onPressed == null
            ? null
            : () {
                resetControls();
                onPressed();
              },
        icon: Icon(icon),
      );
}
