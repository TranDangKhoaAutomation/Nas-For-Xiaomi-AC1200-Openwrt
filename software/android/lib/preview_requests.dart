import 'dart:async';
import 'dart:collection';

/// Queued tiles do not contact NAS after scrolling out of the widget tree.
/// Running work is bounded independently of how many grid cells Flutter builds.
class PreviewRequestQueue {
  PreviewRequestQueue({this.parallel = 2, this.maxQueued = 64});
  final int parallel;
  final int maxQueued;
  final _pending = Queue<_PreviewRequest>();
  int _active = 0;
  int _pauses = 0;

  void pause() => _pauses++;

  void resume() {
    if (_pauses > 0) _pauses--;
    _drain();
  }

  Future<Map<String, dynamic>> run(
    Future<Map<String, dynamic>> Function() load, {
    required bool Function() isCurrent,
  }) {
    if (!isCurrent()) {
      return Future.value(<String, dynamic>{});
    }
    _pending.removeWhere((request) {
      if (request.isCurrent()) return false;
      request.result.complete(<String, dynamic>{});
      return true;
    });
    if (_pending.length >= maxQueued) {
      return Future.value(<String, dynamic>{});
    }
    final request = _PreviewRequest(load, isCurrent);
    _pending.add(request);
    _drain();
    return request.result.future;
  }

  void _drain() {
    while (_pauses == 0 && _active < parallel && _pending.isNotEmpty) {
      final request = _pending.removeFirst();
      if (!request.isCurrent()) {
        request.result.complete(<String, dynamic>{});
        continue;
      }
      _active++;
      unawaited(() async {
        try {
          final data = await request.load();
          request.result.complete(
            request.isCurrent() ? data : <String, dynamic>{},
          );
        } catch (error, stack) {
          request.result.completeError(error, stack);
        } finally {
          _active--;
          _drain();
        }
      }());
    }
  }
}

class _PreviewRequest {
  _PreviewRequest(this.load, this.isCurrent);
  final Future<Map<String, dynamic>> Function() load;
  final bool Function() isCurrent;
  final result = Completer<Map<String, dynamic>>();
}
