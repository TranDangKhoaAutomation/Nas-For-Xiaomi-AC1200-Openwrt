import 'dart:async';

import 'package:flutter/material.dart';

import 'smb_service.dart';

enum NetworkStartupPhase { restoring, delayed, ready }

/// Wait for the node, never for SMB credentials or NAS availability.
class NetworkStartup extends ChangeNotifier {
  NetworkStartup(this.service);
  final NasService service;
  NetworkStartupPhase phase = NetworkStartupPhase.restoring;
  String state = 'Stopped';
  Timer? _next, _deadline;
  int _generation = 0;
  bool _disposed = false;
  bool get blocking => phase != NetworkStartupPhase.ready;

  void begin({required bool remote, required bool signedOut}) {
    final generation = ++_generation;
    _next?.cancel();
    _deadline?.cancel();
    if (!remote || signedOut) {
      phase = NetworkStartupPhase.ready;
      notifyListeners();
      return;
    }
    phase = NetworkStartupPhase.restoring;
    state = 'Starting';
    notifyListeners();
    _deadline = Timer(const Duration(seconds: 20), () => _delayed(generation));
    // A late native start may still succeed; never start duplicate nodes.
    unawaited(
      service.startNetwork().then(
        (_) => _poll(generation),
        onError: (Object _, StackTrace _) => _delayed(generation),
      ),
    );
  }

  bool _current(int generation) => !_disposed && generation == _generation;

  void _delayed(int generation) {
    if (!_current(generation) || !blocking) return;
    phase = NetworkStartupPhase.delayed;
    notifyListeners();
  }

  Future<void> _poll(int generation) async {
    if (!_current(generation)) return;
    try {
      final result = await service.networkState().timeout(
        const Duration(seconds: 4),
      );
      if (!_current(generation)) return;
      state = result['state'] as String? ?? 'Stopped';
      if (state == 'Running' ||
          state == 'NeedsLogin' ||
          state == 'NeedsMachineAuth') {
        phase = NetworkStartupPhase.ready;
        _deadline?.cancel();
        notifyListeners();
        return;
      }
      notifyListeners();
    } catch (_) {
      /* Bounded recovery controls remain available. */
    }
    if (_current(generation)) {
      _next = Timer(const Duration(milliseconds: 500), () => _poll(generation));
    }
  }

  void enterApp() {
    _generation++;
    _next?.cancel();
    _deadline?.cancel();
    phase = NetworkStartupPhase.ready;
    notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _generation++;
    _next?.cancel();
    _deadline?.cancel();
    super.dispose();
  }
}

class NetworkStartupView extends StatelessWidget {
  const NetworkStartupView({
    super.key,
    this.delayed = false,
    required this.retry,
    required this.enterApp,
  });
  final bool delayed;
  final VoidCallback retry, enterApp;
  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(28),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 340),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Image.asset('assets/github-avatar.png', width: 80, height: 80),
                const SizedBox(height: 20),
                Text(
                  'Khoa NAS',
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: 24),
                if (delayed)
                  const Icon(Icons.wifi_off, size: 36)
                else
                  const SizedBox(
                    width: 30,
                    height: 30,
                    child: CircularProgressIndicator(strokeWidth: 3),
                  ),
                const SizedBox(height: 18),
                Text(
                  delayed
                      ? 'Chưa kết nối được Tailscale'
                      : 'Đang kết nối lại Tailscale…',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                Text(
                  delayed
                      ? 'Kiểm tra Internet rồi thử lại, hoặc vào ứng dụng để dùng mạng trong nhà.'
                      : 'Ứng dụng sẽ mở khi kết nối sẵn sàng.',
                  textAlign: TextAlign.center,
                ),
                if (delayed) ...[
                  const SizedBox(height: 24),
                  FilledButton.icon(
                    onPressed: retry,
                    icon: const Icon(Icons.refresh),
                    label: const Text('Thử lại'),
                  ),
                  TextButton(
                    onPressed: enterApp,
                    child: const Text('Vào ứng dụng'),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
