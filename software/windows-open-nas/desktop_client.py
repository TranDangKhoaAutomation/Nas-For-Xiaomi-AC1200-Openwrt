"""Private, bounded stdio transport to the bundled userspace NAS engine.

No network listener, command strings, credentials in argv, or global VPN changes.
"""
import concurrent.futures
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time


class EngineError(RuntimeError):
    pass


def friendly_engine_error(message):
    text = str(message)
    folded = text.casefold()
    # Distinguish common authentication, negotiation and share-discovery
    # failures without displaying arbitrary untrusted server text.
    if any(value in folded for value in ('status_logon_failure','logon failure','wrong password','status_wrong_password','0xc000006d','0xc000006a')):
        return 'NAS từ chối đăng nhập SMB. Kiểm tra tài khoản và mật khẩu SMB.'
    if any(value in folded for value in ('signature','signing','status_invalid_signature','0xc000a000')):
        return 'Xác minh chữ ký SMB thất bại. Kiểm tra cấu hình SMB signing trên NAS; MyNas không tự hạ mức bảo mật.'
    if any(value in folded for value in ('status_bad_network_name','0xc00000cc','bad network name')):
        return 'NAS không cung cấp chia sẻ SMB được yêu cầu. Kiểm tra tên chia sẻ và cấu hình Samba.'
    if any(value in folded for value in ('status_not_supported','0xc00000bb','not supported','unsupported')):
        return 'NAS không hỗ trợ thao tác SMB được yêu cầu. Kiểm tra SMB2/SMB3 và dịch vụ liệt kê chia sẻ của Samba.'
    if any(value in folded for value in ('status_invalid_parameter','0xc000000d','invalid parameter','invalid response','invalid network response','malformed')):
        return 'Phản hồi SMB hoặc tham số giao thức không tương thích. Kiểm tra Samba/SMB2/SMB3 trên NAS.'
    if any(value in folded for value in ('status_access_denied', 'permission denied', 'access is denied')):
        return 'Tài khoản chưa có quyền thực hiện thao tác này. Kiểm tra quyền chia sẻ và chế độ chỉ đọc của ổ NAS.'
    if any(value in folded for value in ('read-only file system', 'write protected', 'status_media_write_protected')):
        return 'Ổ NAS đang chỉ đọc. Mở phần quản lý ổ đĩa trên router để kiểm tra trước khi ghi.'
    if any(value in folded for value in ('file exists', 'already exists', 'status_object_name_collision')):
        return 'Đã có tệp hoặc thư mục cùng tên. Chọn tên khác rồi thử lại.'
    if any(value in folded for value in ('directory not empty', 'status_directory_not_empty')):
        return 'Thư mục vẫn còn dữ liệu. Mở thư mục và kiểm tra các mục bên trong trước khi xóa.'
    if any(value in folded for value in ('status_sharing_violation', 'sharing violation')):
        return 'Tệp đang được ứng dụng hoặc thiết bị khác sử dụng. Đóng tệp đó rồi thử lại.'
    if any(value in folded for value in ('input/output error', 'status_io_device_error')):
        return 'Ổ NAS báo lỗi đọc/ghi. Dừng sao lưu và kiểm tra ổ đĩa, cáp USB và nguồn trên router.'
    if any(value in folded for value in ('no space left', 'disk full', 'status_disk_full')):
        return 'Ổ đích không còn đủ dung lượng. Giải phóng dung lượng hoặc chọn ổ khác rồi thử lại.'
    if any(value in folded for value in ('no such file', 'cannot find the file', 'status_object_name_not_found')):
        return 'Tệp hoặc thư mục không còn ở vị trí này. Làm mới danh sách rồi thử lại.'
    if any(value in folded for value in ('connection reset', 'broken pipe', 'i/o timeout', 'network is unreachable', 'connection refused')):
        return 'Kết nối NAS đã gián đoạn. Kiểm tra NAS và Tailscale, sau đó kết nối lại.'
    # Preserve the bridge's Vietnamese actions, while removing URL capabilities.
    text = re.sub(r'https?://[^\s]+', '[địa chỉ kết nối]', text)
    if any(ord(character) > 127 for character in text):
        return text[:400]
    # Only known protocol identifiers/diagnostic words are exposed.
    # Do not echo arbitrary remote text, file paths, URLs or authentication data.
    codes = re.findall(r'\b(?:NT_STATUS_|STATUS_)[A-Z0-9_]{3,64}\b|\b0x[0-9a-fA-F]{8}\b', text)
    categories = [item for item in ('response error','rpc','srvsvc','pipe','EOF','timeout',
        'connection reset','invalid','denied','failed','error','context deadline','unreachable',
        'unexpected','unknown','refused','not found','closed','not implemented','bad','short',
        'authentication','dial','read','write','transport','session','negotiate','buffer','length',
        'packet','message','tree connect','list share','access','network','server') if item.casefold() in folded]
    diagnostic = ', '.join(dict.fromkeys(codes[:3] + categories[:6])) or 'SMB_UNKNOWN'
    return 'Lỗi engine SMB [' + diagnostic + ']. Kiểm tra NAS và kết nối; xem mã lỗi này khi chẩn đoán.'


def engine_path():
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    return root / 'native' / 'mynas-network.exe'


class DesktopClient:
    def __init__(self, executable=None, state_dir=None, process_factory=subprocess.Popen,
                 transfer_idle_timeout=120):
        self.executable = Path(executable or engine_path())
        from open_nas import install_dir
        self.state_dir = Path(state_dir or install_dir() / 'tailnet')
        self._factory = process_factory
        self._process = None
        self._reader = None
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._pending = {}
        self._next = 0
        self._closing = False
        self.transfer_idle_timeout = transfer_idle_timeout

    def _ensure_process(self):
        with self._lock:
            if self._closing:
                raise EngineError('MyNas đang đóng. Hãy mở lại ứng dụng.')
            if self._process is not None and self._process.poll() is None:
                return self._process
            if not self.executable.is_file():
                raise EngineError('Bản cài thiếu thành phần kết nối. Cài lại bản MyNas đầy đủ.')
            self.state_dir.mkdir(parents=True, exist_ok=True)
            try:
                process = self._factory([str(self.executable)], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), bufsize=0,
                    close_fds=True)
            except OSError:
                raise EngineError('Windows chưa khởi chạy được thành phần kết nối. Kiểm tra bản cài MyNas và thông báo bảo vệ của Windows.') from None
            self._process = process
            self._reader = threading.Thread(target=self._read, args=(process,), daemon=True,
                                            name='MyNas network replies')
            self._reader.start()
            return process

    def _read(self, process):
        error = EngineError('Kết nối trong ứng dụng đã dừng. Hãy kết nối lại NAS.')
        try:
            while True:
                line = process.stdout.readline(8 * 1024 * 1024 + 1)
                if not line:
                    break
                if len(line) > 8 * 1024 * 1024 or not line.endswith(b'\n'):
                    raise ValueError('oversized response')
                response = json.loads(line)
                identifier = response.get('id')
                if isinstance(identifier, bool) or not isinstance(identifier, int):
                    raise ValueError('invalid response')
                with self._lock:
                    item = self._pending.pop(identifier, None)
                if item is None or item[0] is not process:
                    continue
                future = item[1]
                if response.get('error'):
                    future.set_exception(EngineError(friendly_engine_error(response['error'])))
                else:
                    future.set_result(response.get('result'))
        except Exception:
            # Never echo malformed protocol text: a reply could contain credentials.
            error = EngineError('Thành phần kết nối không phản hồi đúng. Hãy kết nối lại NAS.')
            if process.poll() is None:
                process.terminate()
        finally:
            with self._lock:
                waiting = [key for key, item in self._pending.items() if item[0] is process]
                futures = [self._pending.pop(key)[1] for key in waiting]
            for future in futures:
                if not future.done():
                    future.set_exception(error)

    def call(self, method, params=None, timeout=30):
        if not isinstance(method, str) or not isinstance(params or {}, dict):
            raise ValueError('Yêu cầu kết nối không hợp lệ.')
        process = self._ensure_process()
        with self._lock:
            self._next += 1
            identifier = self._next
            future = concurrent.futures.Future()
            self._pending[identifier] = (process, future)
        try:
            data = (json.dumps({'id': identifier, 'method': method, 'params': params or {}},
                               ensure_ascii=False) + '\n').encode('utf-8')
            if len(data) > 1024 * 1024:
                raise EngineError('Yêu cầu quá lớn. Chọn ít tệp hơn rồi thử lại.')
            with self._write_lock:
                process.stdin.write(data)
                process.stdin.flush()
            if method in ('upload', 'download'):
                return self._wait_transfer(future)
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            raise EngineError('NAS phản hồi quá lâu. Kiểm tra kết nối rồi thử lại.') from None
        except (BrokenPipeError, OSError):
            raise EngineError('Kết nối trong ứng dụng đã gián đoạn. Hãy kết nối lại NAS.') from None
        finally:
            with self._lock:
                self._pending.pop(identifier, None)

    def _wait_transfer(self, future):
        # A large file can legitimately take hours. Bound inactivity instead
        # of abandoning an RPC while its Go worker is still writing the file.
        last_bytes = None
        last_progress = time.monotonic()
        period = min(5, max(0.02, self.transfer_idle_timeout / 4))
        while True:
            try:
                return future.result(timeout=period)
            except concurrent.futures.TimeoutError:
                pass
            try:
                state = self.call('transfer', timeout=8) or {}
                done = state.get('done')
                if done != last_bytes:
                    if last_bytes is not None or (isinstance(done, (int,float)) and done > 0):
                        last_progress = time.monotonic()
                    last_bytes = done
            except EngineError:
                pass
            if time.monotonic() - last_progress >= self.transfer_idle_timeout:
                if future.done():
                    return future.result()
                try:
                    self.call('cancel', timeout=8)
                    future.result(timeout=8)
                except Exception:
                    pass
                raise EngineError('Đã dừng truyền vì NAS không có tiến triển trong hai phút. Kiểm tra kết nối rồi thử lại; tệp nguồn được giữ nguyên.')

    def start(self):
        self.call('start', {'state_dir': str(self.state_dir)}, timeout=45)
        return self.call('state', timeout=8)

    def close(self):
        with self._lock:
            process = self._process
        if process is None:
            self._closing = True
            return
        try:
            if process.poll() is None:
                self.call('stop', timeout=8)
        except Exception:
            pass
        self._closing = True
        if process.poll() is None:
            try:
                process.stdin.close()
                process.wait(timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
        for stream in (process.stdin, process.stdout):
            try:
                stream.close()
            except (OSError, ValueError):
                pass


class CredentialVault:
    """Windows Credential Manager; opt-in only, scoped to this app and NAS account."""
    def __init__(self, scope=''):
        self.scope = scope

    class Credential(ctypes.Structure):
        _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD),
            ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
            ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
            ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)), ('Persist', wintypes.DWORD),
            ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
            ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]

    @staticmethod
    def target(host, user, scope=''):
        # Host comes from the validated profile; don't make command/URL strings.
        import hashlib
        value = json.dumps([scope, host, user], ensure_ascii=False).encode('utf-8')
        return 'MyNas/SMB/' + hashlib.sha256(value).hexdigest()

    def _library(self):
        if os.name != 'nt':
            raise EngineError('Lưu mật khẩu cần Windows Credential Manager.')
        lib = ctypes.WinDLL('advapi32', use_last_error=True)
        pointer = ctypes.POINTER(self.Credential)
        lib.CredWriteW.argtypes = [pointer, wintypes.DWORD]
        lib.CredWriteW.restype = wintypes.BOOL
        lib.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(pointer)]
        lib.CredReadW.restype = wintypes.BOOL
        lib.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        lib.CredDeleteW.restype = wintypes.BOOL
        lib.CredFree.argtypes = [ctypes.c_void_p]
        return lib

    def save(self, host, user, password):
        raw = password.encode('utf-16-le')
        if len(raw) > 2560:
            raise EngineError('Mật khẩu quá dài để lưu trong Windows.')
        buffer = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        value = self.Credential(Type=1, TargetName=self.target(host, user, self.scope),
            UserName=user, CredentialBlobSize=len(raw), CredentialBlob=buffer, Persist=2)
        if not self._library().CredWriteW(ctypes.byref(value), 0):
            raise EngineError('Windows chưa lưu được mật khẩu. Bạn vẫn có thể kết nối không lưu.')

    def load(self, host, user):
        lib = self._library()
        pointer = ctypes.POINTER(self.Credential)()
        if not lib.CredReadW(self.target(host, user, self.scope), 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:
                return ''
            raise EngineError('Windows chưa đọc được mật khẩu đã lưu. Hãy nhập lại.')
        try:
            return ctypes.string_at(pointer.contents.CredentialBlob,
                                    pointer.contents.CredentialBlobSize).decode('utf-16-le')
        finally:
            lib.CredFree(pointer)

    def forget(self, host, user):
        lib = self._library()
        if not lib.CredDeleteW(self.target(host, user, self.scope), 1, 0) and ctypes.get_last_error() != 1168:
            raise EngineError('Windows chưa xóa được mật khẩu đã lưu. Hãy thử lại.')


def load_profile(directory):
    try:
        data = json.loads((Path(directory) / 'desktop-profile.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            return {}
        return {key: data[key] for key in ('host', 'user', 'remote', 'remember', 'auto_connect', 'share', 'network_scope', 'connection_mode') if key in data}
    except (OSError, ValueError, TypeError):
        return {}


def save_profile(directory, profile):
    # Explicit allowlist prevents passwords/auth URLs leaking into JSON settings.
    allowed = {key: profile[key] for key in ('host', 'user', 'remote', 'remember', 'auto_connect', 'share', 'network_scope', 'connection_mode') if key in profile}
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / 'desktop-profile.new'
    temporary.write_text(json.dumps(allowed, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, directory / 'desktop-profile.json')
