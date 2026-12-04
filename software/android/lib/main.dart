import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter/foundation.dart'
    show LicenseRegistry, LicenseEntryWithLineBreaks;
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:path_provider/path_provider.dart';
import 'package:image_cropper/image_cropper.dart';

import 'smb_service.dart';
import 'file_browser.dart';
import 'document_view.dart';
import 'playback_options.dart';
import 'network_startup.dart';
import 'backup_page.dart';
import 'disk_view.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  LicenseRegistry.addLicense(() async* {
    yield LicenseEntryWithLineBreaks([
      'Tailscale, SMB và Go',
    ], await rootBundle.loadString('assets/native-licenses.txt'));
  });
  runApp(const NasApp());
}

const brand = Color(0xff1a73e8);
const appVersion = String.fromEnvironment(
  'FLUTTER_BUILD_NAME',
  defaultValue: '2.4.21',
);

ThemeData appTheme(Brightness brightness) => ThemeData(
  useMaterial3: true,
  colorScheme: ColorScheme.fromSeed(seedColor: brand, brightness: brightness),
  inputDecorationTheme: const InputDecorationTheme(
    border: OutlineInputBorder(),
  ),
);

class NasApp extends StatelessWidget {
  const NasApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: 'My Nas',
    locale: const Locale('vi'),
    supportedLocales: const [Locale('vi')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: appTheme(Brightness.light),
    darkTheme: appTheme(Brightness.dark),
    home: const NasHome(),
  );
}

class NasHome extends StatefulWidget {
  const NasHome({super.key});
  @override
  State<NasHome> createState() => _NasHomeState();
}

class _NasHomeState extends State<NasHome> with WidgetsBindingObserver {
  final service = NasService();
  late final NetworkStartup startup;
  bool restoringPreferences = true;
  static const signedOutKey = 'tailscale-signed-out-v1';
  static const storage = FlutterSecureStorage();
  final host = TextEditingController(),
      user = TextEditingController(),
      password = TextEditingController();
  final adminUser = TextEditingController(text: 'root'),
      adminPassword = TextEditingController();
  int tab = 2;
  bool remote = true, remember = false, busy = false, hidden = true;
  bool discovering = false, discoveryAttempted = false;
  bool selectingFiles = false;
  int clearFileSelectionToken = 0;
  String network = 'Stopped', share = '', path = '', rootSession = '';
  String? message;
  List<String> shares = [];
  List<NasEntry> entries = [];
  Map<String, dynamic>? files, disks;
  double? progress;
  String? transferRate;
  Timer? networkTimer, transferTimer;
  bool connecting = false;
  String connectionStage = '';
  int connectionGeneration = 0;
  Completer<void>? connectionCancellation;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    startup = NetworkStartup(service)..addListener(startupChanged);
    unawaited(restore());
    NasService.channel.setMethodCallHandler((call) async {
      if (call.method == 'incomingLink') receiveLink(call.arguments as String?);
    });
    networkTimer = Timer.periodic(
      const Duration(seconds: 3),
      (_) => refreshNetwork(),
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) refreshNetwork();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    networkTimer?.cancel();
    startup.removeListener(startupChanged);
    startup.dispose();
    transferTimer?.cancel();
    NasService.channel.setMethodCallHandler(null);
    for (final c in [host, user, password, adminUser, adminPassword]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> restore() async {
    var signedOut = false;
    var readable = true;
    try {
      final values = await Future.wait([
        storage.read(key: 'connection-v2'),
        storage.read(key: signedOutKey),
      ]).timeout(const Duration(seconds: 3));
      if (!mounted) return;
      signedOut = values[1] == '1';
      final value = values[0];
      final hint = await service
          .hasNetworkSession()
          .timeout(const Duration(seconds: 1), onTimeout: () => null)
          .catchError((_) => null);
      if (!mounted) return;
      signedOut = signedOut || hint == false || (hint == null && value == null);
      if (value != null) {
        final data = jsonDecode(value) as Map<String, dynamic>;
        setState(() {
          host.text = data['host'] ?? '';
          user.text = data['user'] ?? '';
          password.text = data['password'] ?? '';
          remote = data['remote'] != false;
          share = data['share'] ?? '';
          remember = password.text.isNotEmpty;
        });
      }
    } catch (_) {
      /* A corrupt saved connection does not block setup. */
      readable = false;
    }
    if (!mounted) return;
    await receiveInitialLink();
    if (!mounted) return;
    setState(() => restoringPreferences = false);
    startup.begin(remote: remote && readable, signedOut: signedOut);
  }

  void startupChanged() {
    if (!mounted) return;
    setState(() => network = startup.state);
  }

  Future<void> receiveInitialLink() async {
    try {
      receiveLink(
        await NasService.channel
            .invokeMethod<String>('initialLink')
            .timeout(const Duration(seconds: 1)),
      );
    } catch (_) {
      /* No link when launched from the app icon. */
    }
  }

  void receiveLink(String? value) {
    if (value == null || !mounted || busy) return;
    final uri = Uri.tryParse(value);
    if (uri == null ||
        uri.scheme != 'smb' ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        uri.hasPort ||
        uri.pathSegments.length > 1) {
      return;
    }
    final octets = uri.host.split('.').map(int.tryParse).toList();
    if (octets.length != 4 ||
        octets.any((n) => n == null || n < 0 || n > 255)) {
      return;
    }
    final tail = octets[0] == 100 && octets[1]! >= 64 && octets[1]! <= 127;
    final lan =
        octets[0] == 10 ||
        (octets[0] == 172 && octets[1]! >= 16 && octets[1]! <= 31) ||
        (octets[0] == 192 && octets[1] == 168);
    if (!tail && !lan) return;
    final nextShare = uri.pathSegments.isEmpty ? '' : uri.pathSegments.single;
    if (nextShare.isNotEmpty && !validEntryName(nextShare)) return;
    setState(() {
      if (host.text.trim() != uri.host || remote != tail) {
        password.clear();
        rootSession = '';
        disks = null;
      }
      host.text = uri.host;
      remote = tail;
      share = nextShare;
      tab = 2;
      message = 'Đã nhận địa chỉ NAS. Kiểm tra rồi nhấn Kết nối.';
    });
    if (!tail && !restoringPreferences) startup.enterApp();
  }

  Future<void> refreshNetwork() async {
    if (restoringPreferences || startup.blocking) return;
    try {
      final state = await service.networkState().timeout(
        const Duration(seconds: 4),
      );
      if (!mounted) return;
      setState(() {
        network = state['state'] ?? 'Stopped';
        if (network != 'Running') discoveryAttempted = false;
      });
      if (network == 'Running' &&
          remote &&
          host.text.trim().isEmpty &&
          !discoveryAttempted &&
          !busy &&
          !discovering) {
        unawaited(findTailnetDevices());
      }
    } catch (_) {
      /* The native transport is not available in desktop widget tests. */
    }
  }

  Future<void> findTailnetDevices() async {
    if (busy || discovering || network != 'Running' || !remote) return;
    setState(() {
      discovering = true;
      discoveryAttempted = true;
      message = null;
    });
    try {
      final devices = await service.discoverDevices();
      if (!mounted || !remote || network != 'Running') return;
      if (devices.isEmpty) {
        setState(
          () => message = 'Chưa thấy thiết bị trong Tailscale. Kiểm tra router đã online và cùng mạng Tailscale được cấp quyền.',
        );
        return;
      }
      setState(() => discovering = false);
      final selected = await showDialog<TailnetDevice>(
        context: context,
        builder: (context) {
          var query = '';
          return StatefulBuilder(
            builder: (context, update) {
              final matches = devices
                  .where(
                    (d) => '${d.name} ${d.ip}'.toLowerCase().contains(query),
                  )
                  .toList();
              return AlertDialog(
                scrollable: true,
                title: const Text('Chọn NAS trong Tailscale'),
                content: SizedBox(
                  width: double.maxFinite,
                  height: MediaQuery.sizeOf(context).height * .5,
                  child: Column(
                    children: [
                      TextField(
                        autocorrect: false,
                        decoration: const InputDecoration(
                          labelText: 'Tên thiết bị hoặc IP',
                          prefixIcon: Icon(Icons.search),
                        ),
                        onChanged: (text) =>
                            update(() => query = text.toLowerCase().trim()),
                      ),
                      const SizedBox(height: 8),
                      Expanded(
                        child: matches.isEmpty
                            ? const Center(
                                child: Text('Không có thiết bị phù hợp.'),
                              )
                            : ListView.builder(
                                itemCount: matches.length,
                                itemBuilder: (context, index) {
                                  final d = matches[index];
                                  return ListTile(
                                    contentPadding: EdgeInsets.zero,
                                    leading: Icon(
                                      Icons.devices,
                                      color: d.online ? brand : Colors.blueGrey,
                                    ),
                                    title: Text(
                                      d.name,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                    subtitle: Text(
                                      '${d.ip} · ${d.online ? 'Trực tuyến' : 'Ngoại tuyến'}',
                                    ),
                                    onTap: () => Navigator.pop(context, d),
                                  );
                                },
                              ),
                      ),
                    ],
                  ),
                ),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Hủy'),
                  ),
                ],
              );
            },
          );
        },
      );
      if (selected == null || !mounted || !remote || network != 'Running') {
        return;
      }
      final changed = host.text.trim() != selected.ip;
      if (changed && service.isConnected) await service.disconnect();
      if (!mounted) return;
      setState(() {
        host.text = selected.ip;
        if (changed) {
          password.clear();
          adminPassword.clear();
          rootSession = '';
          disks = null;
          files = null;
          shares = [];
          entries = [];
          share = '';
          path = '';
        }
        message = 'Đã chọn ${selected.name}. Nhập tài khoản SMB để kết nối.';
      });
    } catch (error) {
      if (mounted) {
        setState(
          () =>
              message = readableError(error, operation: UserOperation.network),
        );
      }
    } finally {
      if (mounted) setState(() => discovering = false);
    }
  }

  Future<void> task(
    Future<void> Function() action, {
    bool transfer = false,
    UserOperation operation = UserOperation.general,
  }) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = null;
      progress = null;
      transferRate = null;
    });
    if (transfer) {
      transferTimer = Timer.periodic(const Duration(milliseconds: 500), (
        _,
      ) async {
        try {
          final p = await service.transferState();
          if (!mounted) return;
          final total = (p['total'] as num?)?.toDouble() ?? 0;
          setState(() {
            progress = total > 0
                ? ((p['done'] as num).toDouble() / total).clamp(0, 1)
                : null;
            final rate = p['speed'] as num? ?? 0;
            transferRate = p['active'] == true
                ? '${formatBytes(p['done'] as num?)} / ${formatBytes(total)} · ${formatBytes(rate)}/s'
                : null;
          });
        } catch (_) {}
      });
    }
    try {
      await action();
    } catch (e) {
      if (mounted) {
        setState(() => message = readableError(e, operation: operation));
      }
    } finally {
      transferTimer?.cancel();
      if (mounted) {
        setState(() {
          busy = false;
          progress = null;
          transferRate = null;
        });
      }
    }
  }

  Future<void> loginNetwork() => task(() async {
    await storage.delete(key: signedOutKey);
    await service.startNetwork();
    await service.loginNetwork();
    await refreshNetwork();
  }, operation: UserOperation.network);
  Future<void> connect() => task(() async {
    final generation = ++connectionGeneration;
    final cancellation = Completer<void>();
    connectionCancellation = cancellation;
    setState(() {
      connecting = true;
      connectionStage = 'Đang liên hệ NAS…';
    });
    try {
      await Future.any<void>([
        retryNasConnection(
          () => connectNas(generation),
          beforeRetry: () async {
            checkConnection(generation);
            await service.cancelConnection();
            checkConnection(generation);
            setState(() => connectionStage = 'Đang thử lại kết nối NAS…');
          },
        ),
        cancellation.future,
      ]).timeout(
        const Duration(seconds: 35),
        onTimeout: () {
          throw StateError(
            'NAS không phản hồi sau 35 giây. Kiểm tra IP router, Tailscale và dịch vụ SMB.',
          );
        },
      );
    } catch (_) {
      connectionGeneration++;
      await service.cancelConnection();
      rethrow;
    } finally {
      connectionCancellation = null;
      if (mounted) setState(() => connecting = false);
    }
  }, operation: UserOperation.connect);
  void cancelConnect() {
    final cancellation = connectionCancellation;
    if (cancellation != null && !cancellation.isCompleted) {
      cancellation.completeError(StateError('Đã hủy kết nối NAS.'));
    }
  }

  void checkConnection(int generation) {
    if (!mounted || generation != connectionGeneration) {
      throw StateError('Đã hủy kết nối NAS.');
    }
  }

  Future<void> connectNas(int generation) async {
    if (host.text.trim().isEmpty ||
        user.text.trim().isEmpty ||
        password.text.isEmpty) {
      throw StateError('Nhập địa chỉ router, tài khoản và mật khẩu SMB.');
    }
    files = null;
    if (remote) {
      final state = await service.networkState().timeout(
        const Duration(seconds: 4),
        onTimeout: () => throw StateError(
          'Chưa đọc được trạng thái Tailscale. Hãy mở lại ứng dụng và đăng nhập Tailscale.',
        ),
      );
      checkConnection(generation);
      if (state['state'] != 'Running') {
        throw StateError(
          'Hãy đăng nhập Tailscale trong ứng dụng trước khi kết nối NAS.',
        );
      }
    }
    final connectedShares = await service.connect(
      NasConnection(
        host: host.text,
        username: user.text,
        password: password.text,
        remote: remote,
      ),
    );
    checkConnection(generation);
    shares = connectedShares;
    if (shares.isEmpty) throw StateError('Router chưa có thư mục chia sẻ SMB.');
    if (!shares.contains(share)) share = shares.first;
    Object? mountError;
    for (final candidate in [share, ...shares.where((item) => item != share)]) {
      checkConnection(generation);
      setState(() => connectionStage = 'Đang mở thư mục $candidate…');
      try {
        final mountedFiles = await service.mount(candidate);
        checkConnection(generation);
        files = mountedFiles;
        share = candidate;
        break;
      } catch (error) {
        mountError = error;
      }
    }
    if (files == null) {
      throw mountError ?? StateError('Chưa mở được thư mục chia sẻ.');
    }
    checkConnection(generation);
    path = '';
    parseFiles();
    try {
      await storage.write(
        key: 'connection-v2',
        value: jsonEncode({
          'host': host.text.trim(),
          'user': user.text.trim(),
          'password': remember ? password.text : '',
          'remote': remote,
          'share': share,
        }),
      );
      checkConnection(generation);
    } catch (_) {
      if (mounted) {
        setState(
          () => message =
              'Đã kết nối. Chưa lưu được đăng nhập trên thiết bị này.',
        );
      }
    }
    checkConnection(generation);
    if (!remember) password.clear();
    if (mounted) setState(() => tab = 0);
  }

  void parseFiles() {
    entries = ((files?['entries'] as List?) ?? [])
        .map((e) => NasEntry.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<void> reloadFiles() async {
    files = await service.list(path);
    if (mounted) setState(parseFiles);
  }

  Future<void> reloadAfterChange(String completed) async {
    try {
      await reloadFiles();
    } catch (_) {
      throw UserMessage(
        '$completed Chưa cập nhật được danh sách. Nhấn Làm mới để kiểm tra kết quả trước khi thực hiện lại.',
      );
    }
  }

  String child(String name) => path.isEmpty ? name : '$path/$name';
  Future<void> openFolder(NasEntry entry) => navigateFolder(child(entry.name));
  Future<void> navigateFolder(String next) => task(() async {
    final result = await service.list(next);
    path = next;
    files = result;
    if (mounted) setState(parseFiles);
  }, operation: UserOperation.list);
  Future<void> goUp() async {
    if (path.isEmpty || busy) return;
    final p = path.split('/')..removeLast();
    await navigateFolder(p.join('/'));
  }

  Future<String?> askName(String title, {String initial = ''}) =>
      showDialog<String>(
        context: context,
        builder: (context) => NameDialog(title: title, initial: initial),
      );
  Future<void> newFolder() async {
    final name = await askName('Tạo thư mục');
    if (name == null) return;
    await task(() async {
      await service.mkdir(child(name));
      await reloadAfterChange('Đã tạo thư mục.');
    }, operation: UserOperation.createFolder);
  }

  Future<void> rename(NasEntry entry) async {
    final name = await askName('Đổi tên', initial: entry.name);
    if (name == null || name == entry.name) return;
    await task(() async {
      await service.rename(child(entry.name), child(name));
      await reloadAfterChange('Đã đổi tên.');
    }, operation: UserOperation.rename);
  }

  Future<void> remove(NasEntry entry) => removeEntries([entry]);

  void clearFileSelection() {
    if (!mounted) return;
    setState(() {
      selectingFiles = false;
      clearFileSelectionToken++;
    });
  }

  Future<void> removeEntries(List<NasEntry> selected) async {
    if (selected.isEmpty) return;
    final base = path;
    final directoryCount = selected.where((e) => e.isDirectory).length;
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Xóa khỏi NAS?'),
        content: Text(
          '${selected.take(5).map((e) => e.name).join('\n')}'
          '${selected.length > 5 ? '\n… và ${selected.length - 5} mục khác' : ''}'
          '${directoryCount > 0 ? '\n\nXóa cả dữ liệu bên trong $directoryCount thư mục.' : ''}'
          '\n\nKhông thể hoàn tác thao tác này.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Hủy'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Xóa'),
          ),
        ],
      ),
    );
    if (yes != true) return;
    if (path != base) return;
    await task(() async {
      var removed = 0;
      Object? failure;
      var folderIncomplete = false;
      try {
        for (final entry in selected) {
          final target = base.isEmpty ? entry.name : '$base/${entry.name}';
          if (entry.isDirectory) {
            folderIncomplete = true;
            await service.removeTree(target);
          } else {
            await service.remove(target);
          }
          removed++;
          folderIncomplete = false;
        }
      } catch (error) {
        failure = error;
      }
      clearFileSelection();
      try {
        await reloadFiles();
      } catch (_) {
        if (failure == null) {
          throw UserMessage(
            'Đã xóa xong $removed mục đã chọn. Chưa cập nhật được danh sách; nhấn Làm mới để kiểm tra kết quả.',
          );
        }
      }
      if (failure != null) {
        throw UserMessage(
          deleteFailureMessage(
            failure,
            completed: removed,
            total: selected.length,
            folderIncomplete: folderIncomplete,
          ),
        );
      }
    }, operation: UserOperation.delete);
  }

  Future<void> downloadEntries(List<NasEntry> selected) => task(
    () async {
      final result = await service.downloadSelection([
        for (final entry in selected)
          {'path': child(entry.name), 'name': entry.name},
      ]);
      if (!mounted) return;
      final saved = (result['saved'] as num? ?? 0).toInt();
      if (saved > 0) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Đã lưu $saved tệp${result['cancelled'] == true ? ' · đã dừng' : ''}',
            ),
          ),
        );
        clearFileSelection();
      }
    },
    transfer: true,
    operation: UserOperation.download,
  );

  Future<void> upload() async {
    await task(
      () async {
        final picked = await FilePicker.pickFile();
        if (picked?.path == null) return;
        final item = picked!;
        await service.upload(item.path!, child(item.name));
        await reloadAfterChange('Đã tải tệp lên NAS.');
      },
      transfer: true,
      operation: UserOperation.upload,
    );
  }

  Future<void> download(NasEntry entry) => task(
    () async {
      final dir = await getTemporaryDirectory();
      final file = File(
        '${dir.path}/nas-${DateTime.now().microsecondsSinceEpoch}.download',
      );
      try {
        await service.download(child(entry.name), file.path);
        final saved = await service.exportFile(file.path, entry.name);
        if (mounted && saved) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Đã lưu tệp')));
        }
      } finally {
        if (await file.exists()) await file.delete();
      }
    },
    transfer: true,
    operation: UserOperation.download,
  );

  Future<Map<String, dynamic>> call(
    String object,
    String method,
    Map<String, dynamic> args,
  ) => service.rpc(host.text, remote, rootSession, object, method, args);
  Future<void> adminLogin() => task(() async {
    final result = await service.rpc(
      host.text,
      remote,
      '0' * 32,
      'session',
      'login',
      {'username': adminUser.text, 'password': adminPassword.text},
    );
    adminPassword.clear();
    rootSession = result['ubus_rpc_session'] as String;
    disks = await call('nas.disks', 'status', {});
    if (mounted) setState(() {});
  }, operation: UserOperation.router);

  Future<void> openEntry(NasEntry entry) async {
    if (entry.isDirectory) {
      await openFolder(entry);
      return;
    }
    final kind = filePreviewKind(entry.name);
    String? url;
    if (kind != FilePreviewKind.unsupported) {
      await task(() async {
        url = await service.mediaUrl(child(entry.name));
      }, operation: UserOperation.preview);
      if (!mounted || url == null || url!.isEmpty) return;
    }
    if (!mounted) return;
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => NasFileViewer(
          url: url,
          name: entry.name,
          entry: entry,
          filePath: '$share/${child(entry.name)}',
          download: () => download(entry),
          edit: isImage(entry.name) ? () => editEntry(entry) : null,
          options: kind == FilePreviewKind.video
              ? playbackOptions(
                  entry.name,
                  entries,
                  (name) => service.mediaUrl(child(name)),
                )
              : const PlaybackOptions(),
          preview: kind == FilePreviewKind.video
              ? () => service.cachedPreview(child(entry.name), entry)
              : null,
        ),
      ),
    );
    if (mounted &&
        service.isConnected &&
        (kind == FilePreviewKind.video || kind == FilePreviewKind.audio)) {
      await task(reloadFiles, operation: UserOperation.list);
    }
  }

  Future<void> editEntry(NasEntry entry) async {
    final origin = service.connection;
    final originalShare = share;
    final originalPath = path;
    final targetFolder = path.isEmpty ? '' : '$path/';
    final dir = await getTemporaryDirectory();
    final source = File(
      '${dir.path}/edit-${DateTime.now().microsecondsSinceEpoch}.${entry.name.split('.').last}',
    );
    String? edited;
    try {
      await service.download(child(entry.name), source.path);
      final result = await ImageCropper().cropImage(
        sourcePath: source.path,
        compressFormat: ImageCompressFormat.jpg,
        compressQuality: 95,
        uiSettings: [
          AndroidUiSettings(
            toolbarTitle: 'Cắt và xoay ảnh',
            toolbarColor: brand,
            toolbarWidgetColor: Colors.white,
            lockAspectRatio: false,
          ),
        ],
      );
      if (result == null || !mounted) return;
      edited = result.path;
      final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Lưu bản chỉnh sửa?'),
          content: const Text(
            'Tạo ảnh JPEG mới trong cùng thư mục NAS. Giữ nguyên ảnh gốc.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Hủy'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Lưu bản sao'),
            ),
          ],
        ),
      );
      if (yes != true) return;
      if (!identical(service.connection, origin) ||
          share != originalShare ||
          path != originalPath) {
        throw StateError('Kết nối NAS đã thay đổi. Hãy mở lại ảnh.');
      }
      final stem = entry.name.contains('.')
          ? entry.name.substring(0, entry.name.lastIndexOf('.'))
          : entry.name;
      await service.upload(
        edited,
        '$targetFolder${stem}_da-sua_${DateTime.now().microsecondsSinceEpoch}.jpg',
      );
      await reloadAfterChange('Đã lưu bản chỉnh sửa trên NAS.');
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Đã lưu bản chỉnh sửa trên NAS')),
        );
      }
    } finally {
      if (await source.exists()) await source.delete();
      if (edited != null && await File(edited).exists()) {
        await File(edited).delete();
      }
    }
  }

  Future<void> loadDisks() => task(() async {
    disks = await call('nas.disks', 'status', {});
    if (mounted) setState(() {});
  }, operation: UserOperation.router);
  Future<void> diskAction(Map<String, dynamic> part, String operation) async {
    String secret = '';
    if (operation == 'mount' &&
        part['fstype'] == 'BitLocker' &&
        part['key_saved'] != true) {
      final value = await showDialog<String>(
        context: context,
        builder: (context) => const PasswordDialog(),
      );
      if (value == null) return;
      secret = value;
    }
    if (operation == 'unmount') {
      if (!mounted) return;
      final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Tháo gắn phân vùng?'),
          content: const Text('Đóng các tệp đang dùng trước khi tiếp tục.'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Hủy'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Tháo gắn'),
            ),
          ],
        ),
      );
      if (yes != true) return;
    }
    await task(() async {
      final settings = Map<String, dynamic>.from(part['settings'] as Map);
      if (operation == 'mount' && settings['configured'] != true) {
        final reply = await call('nas.disks', 'configure', {
          'uuid': part['uuid'],
          'name': settings['name'],
          'path': settings['path'],
          'readonly': settings['readonly'] != false,
          'enabled': settings['enabled'] == true,
        });
        if (reply['error'] != null) {
          throw PlatformException(code: 'ROUTER', message: '${reply['error']}');
        }
      }
      final result = await call('nas.disks', 'action', {
        'uuid': part['uuid'],
        'operation': operation,
        'password': secret,
      });
      secret = '';
      if (result['error'] != null) {
        throw PlatformException(code: 'ROUTER', message: '${result['error']}');
      }
      for (var i = 0; i < 30; i++) {
        await Future<void>.delayed(const Duration(seconds: 2));
        disks = await call('nas.disks', 'status', {});
        if (mounted) setState(() {});
        if (disks?['busy'] != true) {
          for (final disk in disks?['disks'] as List? ?? []) {
            for (final current in disk['partitions'] as List? ?? []) {
              if (current['uuid'] == part['uuid'] &&
                  current['job']?['phase'] == 'error') {
                throw PlatformException(
                  code: 'ROUTER',
                  message: '${current['job']['result']}',
                );
              }
            }
          }
          return;
        }
      }
      throw const UserMessage(
        'Router vẫn đang xử lý ổ đĩa. Chờ thêm rồi nhấn Làm mới; chưa rút cáp USB khi thao tác chưa xong.',
      );
    }, operation: UserOperation.router);
  }

  Widget panel(Widget child) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Padding(padding: const EdgeInsets.symmetric(vertical: 12), child: child),
      const Divider(height: 1),
    ],
  );
  Widget gap([double height = 12]) => SizedBox(height: height);
  Widget empty(String title, String text, IconData icon) => Center(
    child: Padding(
      padding: const EdgeInsets.all(28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 48, color: brand),
          gap(),
          Text(title, style: Theme.of(context).textTheme.titleLarge),
          gap(8),
          Text(
            text,
            textAlign: TextAlign.center,
            style: const TextStyle(color: Colors.blueGrey),
          ),
          gap(),
          FilledButton(
            onPressed: () => setState(() => tab = 2),
            child: const Text('Thiết lập kết nối'),
          ),
        ],
      ),
    ),
  );

  Widget connections() => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      panel(
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.shield_outlined),
          title: const Text('Tailscale'),
          subtitle: Text(switch (network) {
            'Running' => 'Đã kết nối',
            'Starting' || 'NoState' => 'Đang kết nối lại…',
            'NeedsLogin' => 'Cần đăng nhập',
            'NeedsMachineAuth' => 'Thiết bị đang chờ duyệt',
            _ => 'Chưa kết nối',
          }),
          trailing: network != 'Running'
              ? TextButton(
                  onPressed: busy ? null : loginNetwork,
                  child: const Text('Đăng nhập'),
                )
              : TextButton(
                  onPressed: busy
                      ? null
                      : () => task(() async {
                          await service.logoutNetwork();
                          await storage.write(key: signedOutKey, value: '1');
                          rootSession = '';
                          disks = null;
                          files = null;
                          shares = [];
                          await refreshNetwork();
                        }),
                  child: const Text('Đăng xuất'),
                ),
        ),
      ),
      gap(),
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(
                  value: true,
                  label: Text('Từ xa'),
                  icon: Icon(Icons.public),
                ),
                ButtonSegment(
                  value: false,
                  label: Text('Trong nhà'),
                  icon: Icon(Icons.wifi),
                ),
              ],
              selected: {remote},
              onSelectionChanged: busy
                  ? null
                  : (value) => setState(() {
                      remote = value.first;
                      rootSession = '';
                      disks = null;
                    }),
            ),
            gap(20),
            if (remote) ...[
              ListTile(
                contentPadding: EdgeInsets.zero,
                enabled: !busy && !discovering && network == 'Running',
                onTap: busy || discovering || network != 'Running'
                    ? null
                    : findTailnetDevices,
                leading: discovering
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.manage_search),
                title: Text(
                  discovering
                      ? 'Đang tìm thiết bị…'
                      : 'Chọn NAS trong Tailscale',
                ),
                trailing: const Icon(Icons.chevron_right),
              ),
              gap(12),
            ],
            TextField(
              controller: host,
              enabled: !busy,
              onChanged: (_) => setState(() {
                rootSession = '';
                disks = null;
              }),
              keyboardType: TextInputType.url,
              autocorrect: false,
              decoration: const InputDecoration(
                labelText: 'IP router',
                prefixIcon: Icon(Icons.dns_outlined),
              ),
            ),
            gap(),
            TextField(
              controller: user,
              autocorrect: false,
              decoration: const InputDecoration(
                labelText: 'Tài khoản SMB',
                prefixIcon: Icon(Icons.person_outline),
              ),
            ),
            gap(),
            TextField(
              controller: password,
              obscureText: hidden,
              autocorrect: false,
              enableSuggestions: false,
              decoration: InputDecoration(
                labelText: 'Mật khẩu SMB',
                prefixIcon: const Icon(Icons.lock_outline),
                suffixIcon: IconButton(
                  tooltip: hidden ? 'Hiện mật khẩu' : 'Ẩn mật khẩu',
                  onPressed: () => setState(() => hidden = !hidden),
                  icon: Icon(
                    hidden
                        ? Icons.visibility_outlined
                        : Icons.visibility_off_outlined,
                  ),
                ),
              ),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Nhớ đăng nhập'),
              value: remember,
              onChanged: busy
                  ? null
                  : (v) => setState(() => remember = v ?? false),
            ),
            FilledButton.icon(
              onPressed: busy
                  ? null
                  : !service.isConnected
                  ? connect
                  : () => task(() async {
                      await service.disconnect();
                      files = null;
                      rootSession = '';
                      disks = null;
                      setState(() {});
                    }),
              icon: Icon(service.isConnected ? Icons.link_off : Icons.link),
              label: Text(service.isConnected ? 'Ngắt kết nối' : 'Kết nối NAS'),
            ),
          ],
        ),
      ),
      gap(),
      const Text(
        'Tailscale chỉ hoạt động trong My Nas.',
        textAlign: TextAlign.center,
        style: TextStyle(color: Colors.blueGrey, fontSize: 12),
      ),
    ],
  );

  Widget fileBrowser() {
    if (!service.isConnected || files == null) {
      return empty(
        'Tệp trên NAS',
        'Kết nối router để mở thư mục chia sẻ.',
        Icons.folder_outlined,
      );
    }
    return PopScope<Object?>(
      canPop: path.isEmpty && !selectingFiles,
      onPopInvokedWithResult: (didPop, result) {
        if (!didPop && !busy) {
          if (selectingFiles) {
            clearFileSelection();
          } else if (path.isNotEmpty) {
            unawaited(goUp());
          }
        }
      },
      child: NasFileBrowser(
        service: service,
        shares: shares,
        share: share,
        path: path,
        entries: entries,
        busy: busy,
        available: files?['available'] as num?,
        total: files?['total'] as num?,
        onShare: (name) => task(() async {
          share = name;
          path = '';
          files = await service.mount(share);
          setState(parseFiles);
        }, operation: UserOperation.list),
        onOpen: openEntry,
        onDownload: download,
        onRename: rename,
        onRemove: remove,
        onDownloadSelection: downloadEntries,
        onRemoveSelection: removeEntries,
        onSelectionMode: (active) {
          if (mounted && selectingFiles != active) {
            setState(() => selectingFiles = active);
          }
        },
        clearSelectionToken: clearFileSelectionToken,
        onUp: goUp,
        onNavigate: navigateFolder,
        onNewFolder: newFolder,
        onUpload: upload,
        onRefresh: () => task(reloadFiles, operation: UserOperation.list),
      ),
    );
  }

  Widget diskManager() {
    if (host.text.trim().isEmpty) {
      return empty(
        'Ổ đĩa của router',
        'Nhập địa chỉ router trong Kết nối.',
        Icons.storage_outlined,
      );
    }
    if (rootSession.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          panel(
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'Quản trị router',
                  style: TextStyle(fontWeight: FontWeight.w600, fontSize: 18),
                ),
                gap(4),
                Text(
                  host.text.trim(),
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                gap(),
                TextField(
                  controller: adminUser,
                  decoration: const InputDecoration(
                    labelText: 'Tài khoản LuCI',
                  ),
                ),
                gap(),
                TextField(
                  controller: adminPassword,
                  obscureText: true,
                  autocorrect: false,
                  enableSuggestions: false,
                  decoration: const InputDecoration(
                    labelText: 'Mật khẩu router',
                  ),
                ),
                gap(),
                FilledButton(
                  onPressed: busy ? null : adminLogin,
                  child: const Text('Đăng nhập router'),
                ),
              ],
            ),
          ),
        ],
      );
    }
    return NasDiskList(
      disks: (disks?['disks'] as List?) ?? [],
      busy: busy,
      onRefresh: loadDisks,
      onLogout: () => setState(() {
        rootSession = '';
        disks = null;
      }),
      onAction: diskAction,
    );
  }

  @override
  Widget build(BuildContext context) => restoringPreferences || startup.blocking
      ? NetworkStartupView(
          delayed:
              !restoringPreferences &&
              startup.phase == NetworkStartupPhase.delayed,
          retry: () => startup.begin(remote: remote, signedOut: false),
          enterApp: startup.enterApp,
        )
      : Scaffold(
          appBar: AppBar(
            leading: tab == 0 && selectingFiles
                ? IconButton(
                    tooltip: 'Bỏ chọn',
                    onPressed: busy ? null : clearFileSelection,
                    icon: const Icon(Icons.close),
                  )
                : tab == 0 && service.isConnected && path.isNotEmpty
                ? IconButton(
                    tooltip: 'Quay lại thư mục cha',
                    onPressed: busy ? null : goUp,
                    icon: const Icon(Icons.arrow_back),
                  )
                : null,
            title: tab == 0 && service.isConnected && path.isNotEmpty
                ? Text(
                    path.split('/').last,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  )
                : Row(
                    children: [
                      Image.asset(
                        'assets/github-avatar.png',
                        width: 28,
                        height: 28,
                      ),
                      const SizedBox(width: 10),
                      const Flexible(
                        child: Text(
                          'My Nas',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
            actions: [
              IconButton(
                tooltip: 'Trợ giúp',
                onPressed: () => showAboutDialog(
                  context: context,
                  applicationName: 'My Nas',
                  applicationLegalese: '© Trần Đăng Khoa',
                  applicationVersion: appVersion,
                  applicationIcon: Image.asset(
                    'assets/github-avatar.png',
                    width: 48,
                    height: 48,
                  ),
                  children: const [
                    Text(
                      'Dùng SMB để mở tệp; tài khoản router dành cho mục Ổ đĩa. Tailscale hoạt động ngay trong app.\n\nTrong thư mục con, Quay lại lùi một cấp. Sao lưu tự quét ảnh/video được cấp quyền và có thể tiếp tục khi app ở nền.',
                    ),
                  ],
                ),
                icon: const Icon(Icons.help_outline),
              ),
            ],
          ),
          body: Column(
            children: [
              if (busy) LinearProgressIndicator(value: progress),
              if (connecting)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          connectionStage,
                          style: const TextStyle(fontSize: 12),
                        ),
                      ),
                      TextButton(
                        onPressed: cancelConnect,
                        child: const Text('Hủy kết nối'),
                      ),
                    ],
                  ),
                ),
              if (busy && transferRate != null)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  child: Text(
                    transferRate!,
                    style: const TextStyle(
                      fontSize: 12,
                      color: Colors.blueGrey,
                    ),
                  ),
                ),
              if (message != null)
                Container(
                  width: double.infinity,
                  color: Theme.of(context).colorScheme.errorContainer,
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Expanded(child: Text(message!)),
                      IconButton(
                        onPressed: () => setState(() => message = null),
                        icon: const Icon(Icons.close),
                      ),
                    ],
                  ),
                ),
              if (transferTimer?.isActive == true)
                TextButton(
                  onPressed: service.cancelTransfer,
                  child: const Text('Hủy truyền tệp'),
                ),
              Expanded(
                child: switch (tab) {
                  0 => fileBrowser(),
                  1 => diskManager(),
                  3 => BackupPage(
                    host: host.text.trim(),
                    user: user.text.trim(),
                    share: share,
                    remote: remote,
                  ),
                  _ => connections(),
                },
              ),
            ],
          ),
          bottomNavigationBar: NavigationBar(
            selectedIndex: tab,
            onDestinationSelected: (value) => setState(() {
              tab = value;
              selectingFiles = false;
              clearFileSelectionToken++;
            }),
            destinations: const [
              NavigationDestination(
                icon: Icon(Icons.folder_outlined),
                selectedIcon: Icon(Icons.folder),
                label: 'Tệp',
              ),
              NavigationDestination(
                icon: Icon(Icons.storage_outlined),
                selectedIcon: Icon(Icons.storage),
                label: 'Ổ đĩa',
              ),
              NavigationDestination(icon: Icon(Icons.link), label: 'Kết nối'),
              NavigationDestination(
                icon: Icon(Icons.backup_outlined),
                selectedIcon: Icon(Icons.backup),
                label: 'Sao lưu',
              ),
            ],
          ),
        );
}

class NameDialog extends StatefulWidget {
  const NameDialog({super.key, required this.title, required this.initial});
  final String title, initial;
  @override
  State<NameDialog> createState() => _NameDialogState();
}

class _NameDialogState extends State<NameDialog> {
  late final controller = TextEditingController(text: widget.initial);
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.title),
    content: TextField(
      controller: controller,
      autofocus: true,
      decoration: const InputDecoration(labelText: 'Tên'),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Hủy'),
      ),
      FilledButton(
        onPressed: () {
          if (validEntryName(controller.text)) {
            Navigator.pop(context, controller.text);
          }
        },
        child: const Text('Lưu'),
      ),
    ],
  );
}

class PasswordDialog extends StatefulWidget {
  const PasswordDialog({super.key});
  @override
  State<PasswordDialog> createState() => _PasswordDialogState();
}

class _PasswordDialogState extends State<PasswordDialog> {
  final controller = TextEditingController();
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Mở khóa BitLocker'),
    content: TextField(
      controller: controller,
      obscureText: true,
      autocorrect: false,
      enableSuggestions: false,
      decoration: const InputDecoration(labelText: 'Mật khẩu phân vùng'),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Hủy'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, controller.text),
        child: const Text('Mở khóa'),
      ),
    ],
  );
}
