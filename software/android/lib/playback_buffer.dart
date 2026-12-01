import 'package:video_player/video_player.dart';

Duration playbackBufferTarget(
  Duration duration,
  Duration position,
  double speed,
) {
  if (duration <= Duration.zero || position >= duration) return position;
  if (duration <= const Duration(seconds: 15)) return duration;
  final target = position + Duration(milliseconds: (8000 * speed).round());
  return target > duration ? duration : target;
}

bool hasPlaybackBuffer(
  VideoPlayerValue value,
  double speed, {
  Duration? elapsed,
}) {
  if (value.duration <= Duration.zero) return true;
  final target = playbackBufferTarget(value.duration, value.position, speed);
  if (target <= value.position) return true;
  return value.buffered.any((range) {
    if (range.start > value.position) return false;
    if (range.end + const Duration(milliseconds: 100) >= target) return true;
    final ahead = (range.end - value.position).inMilliseconds;
    // Open early only when measured buffering comfortably outpaces playback.
    if (elapsed == null ||
        elapsed.inMilliseconds < 800 ||
        ahead < 3000 * speed) {
      return false;
    }
    if (ahead >= elapsed.inMilliseconds * speed * 1.5) return true;
    // For bounded clips, a slightly slower link can still finish fetching
    // before playback ends. Include a 25% transfer margin and one extra second.
    final remaining = (value.duration - value.position).inMilliseconds;
    if (remaining > 60000) return false;
    final estimatedRate = ahead / elapsed.inMilliseconds;
    final fetchTime = (remaining - ahead) / estimatedRate;
    return fetchTime * 1.25 + 1000 <= remaining / speed;
  });
}
