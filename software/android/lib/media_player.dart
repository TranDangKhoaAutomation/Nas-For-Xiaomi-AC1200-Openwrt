import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:video_player/video_player.dart';

import 'playback_options.dart';
import 'playback_buffer.dart';
import 'background_playback.dart';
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
  });
  final String url, name;
  final bool video, audio;
  final VoidCallback download;
  final Future<void> Function()? edit;
  final PlaybackOptions options;
  final Future<Map<String, dynamic>> Function()? preview;
  @override
  State<MediaViewer> createState() => _MediaViewerState();
}

class _MediaViewerState extends State<MediaViewer> with WidgetsBindingObserver {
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
  double speed = 1, captionSize = 20;
  int selectedSource = 0, generation = 0, subtitleGeneration = 0;
  Duration subtitleDelay = Duration.zero;
  List<VideoTrack> videoTracks = [];
  List<VideoAudioTrack> audioTracks = [];
  String? videoTrackId;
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
    if (widget.video) openSource(0);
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
    } catch (_) {
      message('Chưa bật được phát nền. Hãy thử lại.');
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
    } catch (_) {
      message('Chưa áp dụng được. Hãy thử lại.');
    }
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
  }

  Future<void> openSource(int index) async {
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
      final url = index == 0
          ? widget.url
          : await widget.options.sources[index].url().timeout(
              const Duration(seconds: 8),
            );
      if (!mounted || token != generation) return;
      next = VideoPlayerController.networkUrl(
        Uri.parse(url),
        videoPlayerOptions: VideoPlayerOptions(allowBackgroundPlayback: true),
      );
      pending = next;
      await next.initialize().timeout(const Duration(seconds: 20));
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
          if (next.value.hasError || attempt >= 150) {
            throw StateError('Insufficient playback buffer');
          }
          await Future<void>.delayed(const Duration(milliseconds: 200));
        }
        if (!mounted || token != generation) return;
      }
      if (!mounted || token != generation) return;
      setState(() {
        player = next;
        selectedSource = index;
        pending = null;
        videoTracks = [];
        audioTracks = [];
        videoTrackId = null;
      });
      final opened = next;
      opened.addListener(() {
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
    } catch (_) {
      if (mounted && token == generation) {
        if (old == null) {
          setState(
            () => error = warming
                ? 'Chưa đủ dữ liệu để phát ổn định. Thử lại hoặc chọn bản video nhẹ hơn.'
                : 'Chưa phát được tệp. Kiểm tra kết nối hoặc dùng Tải xuống.',
          );
        } else {
          message('Chưa đổi được chất lượng. Giữ bản đang phát.');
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
    } catch (_) {
      message(
        'Không đọc được phụ đề. Dùng SRT/VTT UTF-8 hoặc UTF-16, tối đa 1 MiB.',
      );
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
    } catch (_) {
      message('Chưa mở được tệp phụ đề trên điện thoại.');
    }
  }

  Future<void> setFullscreen(bool enabled) async {
    if (!mounted) return;
    setState(() {
      fullscreen = enabled;
      if (!enabled) portraitOverride = null;
    });
    await SystemChrome.setPreferredOrientations(
      playbackOrientations(
        fullscreen: enabled,
        aspectRatio: player?.value.aspectRatio ?? 1,
        portrait: portraitOverride,
      ),
    );
    if (!mounted) return;
    await SystemChrome.setEnabledSystemUIMode(
      enabled ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge,
    );
  }

  bool get videoPortrait =>
      portraitOverride ?? (player?.value.aspectRatio ?? 1) < 1;

  Future<void> rotateVideo() async {
    setState(() => portraitOverride = !videoPortrait);
    await setFullscreen(true);
  }

  Future<void> playbackMenu() => select<int>(
    'Tùy chọn phát',
    (done) => [
      ListTile(
        leading: const Icon(Icons.speed),
        title: const Text('Tốc độ phát'),
        trailing: Text('${speed}x'),
        onTap: () => done(0),
      ),
      if (!widget.audio)
        ListTile(
          leading: const Icon(Icons.high_quality_outlined),
          title: const Text('Chất lượng'),
          onTap: () => done(1),
        ),
      if (!widget.audio)
        ListTile(
          leading: const Icon(Icons.closed_caption_outlined),
          title: const Text('Phụ đề'),
          subtitle: Text(loadingSubtitle ? 'Đang đọc…' : subtitleName ?? 'Tắt'),
          onTap: loadingSubtitle ? null : () => done(2),
        ),
      ListTile(
        leading: Icon(looping ? Icons.repeat_one_on : Icons.repeat),
        title: Text(looping ? 'Tắt lặp lại' : 'Lặp lại'),
        onTap: () => done(3),
      ),
      ListTile(
        leading: Icon(
          background ? Icons.headphones : Icons.headphones_outlined,
        ),
        title: Text(background ? 'Tắt phát nền' : 'Phát nền'),
        subtitle: const Text('Nghe tiếp khi tắt màn hình hoặc chuyển app'),
        onTap: () => done(8),
      ),
      ListTile(
        leading: Icon(muted ? Icons.volume_off : Icons.volume_up),
        title: Text(muted ? 'Bật tiếng' : 'Tắt tiếng'),
        onTap: () => done(4),
      ),
      if (!widget.audio)
        ListTile(
          leading: const Icon(Icons.fit_screen),
          title: Text(fill ? 'Vừa màn hình' : 'Lấp đầy màn hình'),
          onTap: () => done(5),
        ),
      if (audioTracks.length > 1)
        ListTile(
          leading: const Icon(Icons.audiotrack),
          title: const Text('Rãnh âm thanh'),
          onTap: () => done(6),
        ),
      if (!widget.audio)
        ListTile(
          leading: const Icon(Icons.screen_rotation),
          title: Text(videoPortrait ? 'Xoay ngang' : 'Xoay dọc'),
          onTap: () => done(7),
        ),
    ],
    (option) async {
      switch (option) {
        case 0:
          await speedMenu();
        case 1:
          await qualityMenu();
        case 2:
          await subtitleMenu();
        case 3:
          await player?.setLooping(!looping);
          if (mounted) setState(() => looping = !looping);
        case 4:
          await player?.setVolume(muted ? 1 : 0);
          if (mounted) setState(() => muted = !muted);
        case 5:
          setState(() => fill = !fill);
        case 6:
          await audioMenu();
        case 7:
          await rotateVideo();
        case 8:
          await setBackground(!background);
      }
    },
  );

  @override
  void dispose() {
    generation++;
    subtitleGeneration++;
    WidgetsBinding.instance.removeObserver(this);
    backgroundTimer?.cancel();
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
    if (fullscreen) {
      unawaited(SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge));
      unawaited(SystemChrome.setPreferredOrientations([]));
    }
    super.dispose();
  }

  Future<void> select<T>(
    String title,
    List<Widget> Function(void Function(T value) done) items,
    Future<void> Function(T value) apply,
  ) async {
    final selected = await showModalBottomSheet<T>(
      context: context,
      isScrollControlled: true,
      builder: (sheet) => SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(sheet).height * .8,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(
                    title,
                    style: Theme.of(sheet).textTheme.titleLarge,
                  ),
                ),
                ...items((value) => Navigator.pop(sheet, value)),
              ],
            ),
          ),
        ),
      ),
    );
    if (selected != null && mounted) await action(() => apply(selected));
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

  Future<void> qualityMenu() => select<int>(
    'Chất lượng video',
    (done) => [
      if (videoTracks.length > 1) ...[
        ListTile(
          title: const Text('Tự động'),
          trailing: videoTrackId == null ? const Icon(Icons.check) : null,
          onTap: () => done(-1),
        ),
        for (var i = 0; i < videoTracks.length; i++)
          ListTile(
            title: Text(
              videoTracks[i].height == null
                  ? (videoTracks[i].label ?? 'Luồng ${i + 1}')
                  : '${videoTracks[i].height}p',
            ),
            subtitle: Text(
              videoTracks[i].bitrate == null
                  ? 'Luồng trong video'
                  : '${(videoTracks[i].bitrate! / 1000000).toStringAsFixed(1)} Mb/s',
            ),
            trailing: videoTrackId == videoTracks[i].id
                ? const Icon(Icons.check)
                : null,
            onTap: () => done(-i - 2),
          ),
      ],
      for (var i = 0; i < widget.options.sources.length; i++)
        ListTile(
          title: Text(widget.options.sources[i].label),
          subtitle: Text(widget.options.sources[i].name),
          trailing: i == selectedSource ? const Icon(Icons.check) : null,
          onTap: () => done(i),
        ),
      if (widget.options.sources.length <= 1 && videoTracks.length <= 1)
        const Padding(
          padding: EdgeInsets.all(16),
          child: Text(
            'NAS hiện chỉ cung cấp bản gốc, chưa có luồng chất lượng thấp hơn. Các bản cùng tên .720p.mp4, .1080p.mp4… sẽ xuất hiện ở đây nếu có.',
          ),
        ),
    ],
    (index) async {
      if (index < 0) {
        final track = index == -1 ? null : videoTracks[-index - 2];
        await player?.selectVideoTrack(track);
        if (mounted) setState(() => videoTrackId = track?.id);
      } else if (index != selectedSource) {
        await openSource(index);
      }
    },
  );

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

  Future<void> subtitleSettings() => showModalBottomSheet<void>(
    context: context,
    builder: (sheet) => SafeArea(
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
                            milliseconds: (subtitleDelay.inMilliseconds + delta)
                                .clamp(-30000, 30000),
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
                            } catch (_) {
                              message(
                                'Chưa lưu được ảnh. Kiểm tra kết nối và quyền ghi NAS.',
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
                  errorBuilder: (_, _, _) => const Text(
                    'Chưa xem được ảnh. Kiểm tra kết nối hoặc dùng Tải xuống.',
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
            TextButton(
              onPressed: () => openSource(selectedSource),
              child: const Text('Thử lại'),
            ),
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
          return const Center(
            child: Text(
              'Định dạng này chưa phát được. Bạn có thể tải xuống.',
              style: TextStyle(color: Colors.white),
            ),
          );
        }
        final ready = value.isInitialized && !switching;
        final requested =
            playRequested &&
            !value.isCompleted &&
            value.position < value.duration;
        return SafeArea(
          top: fullscreen,
          bottom: false,
          child: Column(
            children: [
              Expanded(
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
                        bottom: 20,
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
                    if (fullscreen && !widget.audio)
                      Positioned(
                        top: 4,
                        right: 4,
                        child: control(
                          videoPortrait ? 'Xoay ngang' : 'Xoay dọc',
                          Icons.screen_rotation,
                          () => action(rotateVideo),
                        ),
                      ),
                    if (switching || (value.isBuffering && requested))
                      const Center(child: CircularProgressIndicator()),
                  ],
                ),
              ),
              SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 4,
                  ),
                  child: Column(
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
                                      skipPosition(
                                        value.position,
                                        value.duration,
                                        -10,
                                      ),
                                    ),
                                  )
                                : null,
                          ),
                          control(
                            requested ? 'Tạm dừng' : 'Phát',
                            requested ? Icons.pause : Icons.play_arrow,
                            ready ? () => changePlayback(!requested) : null,
                          ),
                          control(
                            'Tiến 10 giây',
                            Icons.forward_10,
                            ready
                                ? () => action(
                                    () => controller.seekTo(
                                      skipPosition(
                                        value.position,
                                        value.duration,
                                        10,
                                      ),
                                    ),
                                  )
                                : null,
                          ),
                          Expanded(
                            child: Text(
                              '${formatDuration(value.position)} / ${formatDuration(value.duration)}',
                              maxLines: 1,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 12,
                              ),
                            ),
                          ),
                          control(
                            'Tùy chọn phát',
                            Icons.menu,
                            ready ? playbackMenu : null,
                          ),
                          if (!widget.audio)
                            control(
                              fullscreen
                                  ? 'Thoát toàn màn hình'
                                  : 'Toàn màn hình',
                              fullscreen
                                  ? Icons.fullscreen_exit
                                  : Icons.fullscreen,
                              () => action(() => setFullscreen(!fullscreen)),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget control(String tooltip, IconData icon, VoidCallback? onPressed) =>
      IconButton(
        tooltip: tooltip,
        color: Colors.white,
        disabledColor: Colors.white38,
        onPressed: onPressed,
        icon: Icon(icon),
      );
}
