"""Open a validated NAS share from mynas:// links. No passwords or shell commands."""
import argparse
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid
from urllib.parse import parse_qs, urlsplit

SCHEME = 'mynas'
LEGACY_SCHEME = 'khoanas'  # Read old router links during migration.
APP_VERSION = '1.6.11'
NAS_ALIAS = 'mynas'
NAS_ALIAS_IP = '100.114.53.95'
APP_NAME = 'MyNas'
LEGACY_NAME = 'KhoaNAS-Open'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = APP_NAME
NETWORKS = tuple(ipaddress.ip_network(s) for s in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10'))


def valid_host(value):
    # Only the explicitly configured MyNas alias is accepted; never resolve arbitrary DNS names.
    if isinstance(value, str) and value.strip().casefold() == NAS_ALIAS:
        value = NAS_ALIAS_IP
    try:
        address = ipaddress.IPv4Address(value)
    except (ipaddress.AddressValueError, ValueError):
        raise ValueError('Địa chỉ NAS phải là mynas hoặc IPv4 trong mạng nhà hoặc Tailscale.') from None
    if not any(address in net for net in NETWORKS):
        raise ValueError('Chỉ mở NAS trong mạng nhà hoặc Tailscale, không mở SMB ra Internet.')
    return str(address)


def display_host(host):
    return NAS_ALIAS if host == NAS_ALIAS_IP else host


def parse_link(link):
    if len(link) > 2048 or any(ord(c) < 32 for c in link):
        raise ValueError('Liên kết NAS không hợp lệ.')
    uri = urlsplit(link)
    if uri.scheme.lower() not in (SCHEME, LEGACY_SCHEME) or uri.netloc != 'open' or uri.path not in ('', '/') or uri.fragment:
        raise ValueError('Liên kết NAS không hợp lệ.')
    fields = parse_qs(uri.query, strict_parsing=True, keep_blank_values=True)
    if set(fields) != {'host', 'share'} or any(len(v) != 1 for v in fields.values()):
        raise ValueError('Liên kết NAS không hợp lệ.')
    host, share = valid_host(fields['host'][0]), fields['share'][0]
    if (not share or len(share) > 80 or share in ('.', '..') or share.endswith((' ', '.')) or
            any(ord(c) < 32 or c in '\\/:*?"<>|' for c in share)):
        raise ValueError('Tên thư mục chia sẻ không hợp lệ.')
    return host, '\\\\' + host + '\\' + share


def install_dir():
    # Use the real installed path even when an installer was launched from a
    # packaged desktop host with AppData virtualization. A logon launch must
    # not resolve back to a different copy through its parent's environment.
    executable = Path(sys.executable).resolve()
    if getattr(sys, 'frozen', False) and executable.parent.name.casefold() == APP_NAME.casefold():
        return executable.parent
    directory = Path(os.environ['LOCALAPPDATA']) / APP_NAME
    installed = directory / (APP_NAME + '.exe')
    return installed.resolve().parent if installed.is_file() else directory.resolve()


def launch_arguments(*args):
    if getattr(sys, 'frozen', False):
        return [str(install_dir() / (APP_NAME + '.exe')), *args]
    return [str(Path(sys.executable).with_name('pythonw.exe')),
            str(install_dir() / 'open_nas.py'), *args]


def startup_command():
    command = subprocess.list2cmdline(launch_arguments('--background'))
    if len(command) > 260:
        raise ValueError('Đường dẫn cài đặt quá dài để khởi động cùng Windows.')
    return command


def startup_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, kind = winreg.QueryValueEx(key, RUN_NAME)
        return kind == winreg.REG_SZ and value == startup_command()
    except FileNotFoundError:
        return False


def _windows_command_line_args(command):
    """Parse a Windows command line with the OS quoting rules, without a shell."""
    if os.name != 'nt' or not isinstance(command, str) or not command:
        return None
    shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    argc = ctypes.c_int()
    shell32.CommandLineToArgvW.argtypes = (ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int))
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(argc))
    if not argv:
        return None
    try:
        return [argv[index] for index in range(argc.value)]
    finally:
        kernel32.LocalFree(ctypes.cast(argv, ctypes.c_void_p))


def registered_startup_directory(name=None):
    """Return the install directory only for an exact MyNas startup command."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if name is not None:
                command, kind = winreg.QueryValueEx(key, name)
            else:
                try:
                    command, kind = winreg.QueryValueEx(key, RUN_NAME)
                except FileNotFoundError:
                    command, kind = winreg.QueryValueEx(key, LEGACY_NAME)
    except (FileNotFoundError, OSError):
        return None
    if kind != winreg.REG_SZ:
        return None
    args = _windows_command_line_args(command)
    if not args or args[-1:] != ['--background']:
        return None
    if len(args) == 2:
        executable = Path(args[0])
        if executable.name.casefold() not in (APP_NAME.casefold()+'.exe', LEGACY_NAME.casefold()+'.exe'):
            return None
        directory = executable.parent
    elif len(args) == 3:
        interpreter, script = Path(args[0]), Path(args[1])
        if (interpreter.name.casefold() != 'pythonw.exe' or
                script.name.casefold() != 'open_nas.py' or
                not interpreter.is_absolute() or not script.is_absolute()):
            return None
        directory = script.parent
    else:
        return None
    if directory.name.casefold() not in (APP_NAME.casefold(), LEGACY_NAME.casefold()):
        return None
    if not Path(directory).is_absolute():
        return None
    return directory.resolve()


def set_startup(enabled):
    import winreg
    old_startup = registered_startup_directory(LEGACY_NAME)
    if old_startup is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, LEGACY_NAME)
            except FileNotFoundError:
                pass
    if enabled:
        command = startup_command()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, RUN_NAME)
        except FileNotFoundError:
            pass


def legacy_data_directory():
    registered = registered_startup_directory(LEGACY_NAME)
    if registered is not None and registered.name.casefold() == LEGACY_NAME.casefold() and registered.is_dir():
        return registered
    path = Path(os.environ['LOCALAPPDATA']) / LEGACY_NAME
    if not path.is_dir():
        return None
    modern = Path(os.environ['LOCALAPPDATA']) / APP_NAME
    modern_installed = modern.is_dir() and any(
        (modern / name).is_file() for name in (APP_NAME + '.exe', 'open_nas.py'))
    legacy_install_markers = (APP_NAME + '.exe', LEGACY_NAME + '.exe',
                              'open_nas.py', 'desktop.lock')
    # A modern installation's backup schedule and SQLite ledger can coexist
    # with an old, intentionally retained profile directory. Ignore that
    # unregistered fallback only when it has no sign of an installed or
    # running legacy app; leave every orphaned file in place.
    if (modern_installed and not path.is_symlink() and
            not any((path / name).exists() for name in legacy_install_markers)):
        return None
    return path.resolve()


def migrate_legacy_data(directory):
    """Move an old installation only after its owner has shut down.

    Never merge competing profiles or delete the user's files.
    """
    if directory is None:
        return False
    source = Path(directory)
    destination = install_dir()
    if source.resolve() == destination.resolve() or not source.is_dir():
        return False
    if source.name.casefold() != LEGACY_NAME.casefold():
        raise ValueError('Thư mục cũ không hợp lệ; đã giữ nguyên dữ liệu.')
    if source.is_symlink() or destination.is_symlink():
        raise ValueError('Thư mục dữ liệu là liên kết; không tự di chuyển.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    preserved = None
    if destination.exists():
        # A previously interrupted installer may leave data before the first
        # executable is copied. Keep that entire directory; never overwrite it.
        # Two real installed applications still require explicit reconciliation.
        if not destination.is_dir() or any((destination / name).exists() for name in
                (APP_NAME + '.exe', LEGACY_NAME + '.exe', 'open_nas.py', 'desktop.lock')):
            raise ValueError('Đã có hai bản cài MyNas. Hãy sao lưu và chọn bản dữ liệu cần giữ.')
        preserved = destination.with_name(APP_NAME + '-migration-preserved-' + uuid.uuid4().hex[:12])
        destination.rename(preserved)
    try:
        source.rename(destination)
    except Exception:
        if preserved is not None:
            preserved.rename(destination)
        raise
    return True


def copy_installed_files():
    destination = install_dir()
    destination.mkdir(parents=True, exist_ok=True)
    if getattr(sys, 'frozen', False):
        target = destination / (APP_NAME + '.exe')
        if Path(sys.executable).resolve() != target.resolve():
            temporary = destination / ('update-' + uuid.uuid4().hex + '.exe')
            try:
                shutil.copy2(sys.executable, temporary)
                os.replace(temporary, target)
            except PermissionError:
                raise ValueError('Đóng MyNas ở khay hệ thống rồi chạy lại bản cập nhật.') from None
            finally:
                temporary.unlink(missing_ok=True)
    else:
        target = destination / 'open_nas.py'
        if Path(__file__).resolve() != target.resolve():
            shutil.copy2(__file__, target)
        for name in ('setup_ui.py', 'desktop_runtime.py', 'transfer_ui.py', 'safe_backup.py',
                     'desktop_client.py', 'main_window.py', 'files_ui.py', 'backup_ui.py',
                     'package_check.py', 'control_center.py', 'folder_sync.py', 'network_drives.py', 'modern_theme.py', 'system_network.py', 'independent_network.py', 'windows_smb.py', 'window_bounds.py',
                     'media_cache.py', 'media_stream.py', 'windows_directory.py'):
            source_ui = Path(__file__).resolve().parent / name
            if source_ui.is_file() and source_ui.resolve() != (destination / name).resolve():
                shutil.copy2(source_ui, destination / name)
        source_assets = Path(__file__).resolve().parent / 'assets'
        if source_assets.is_dir() and source_assets.resolve() != (destination / 'assets').resolve():
            shutil.copytree(source_assets, destination / 'assets', dirs_exist_ok=True)
        source_native = Path(__file__).resolve().parent / 'native'
        if source_native.is_dir() and source_native.resolve() != (destination / 'native').resolve():
            shutil.copytree(source_native, destination / 'native', dirs_exist_ok=True)
    return target


def register_shortcut():
    # A single user-level Start Menu entry always targets the installed copy.
    # Paths are passed as environment values, never interpolated into code.
    folder = Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs'
    folder.mkdir(parents=True, exist_ok=True)
    args = launch_arguments('--settings')
    environment = os.environ.copy()
    environment.update(MYNAS_SHORTCUT=str(folder / 'MyNas.lnk'),
                       MYNAS_OLD_SHORTCUTS=json.dumps([str(folder / name) for name in ('Khoa NAS.lnk','My Nas.lnk','KhoaNAS.lnk')]),
                       MYNAS_LEGACY_TARGET=str(Path(os.environ['LOCALAPPDATA']) / LEGACY_NAME / (LEGACY_NAME + '.exe')),
                       MYNAS_REGISTERED_LEGACY_TARGET=str((registered_startup_directory(LEGACY_NAME) or Path(os.environ['LOCALAPPDATA']) / LEGACY_NAME) / (LEGACY_NAME + '.exe')),
                       MYNAS_TARGET=args[0],
                       MYNAS_ARGS=subprocess.list2cmdline(args[1:]),
                       MYNAS_DIRECTORY=str(install_dir()),
                       MYNAS_ICON=str(install_dir() / 'assets/mynas.ico') if not getattr(sys, 'frozen', False) else args[0])
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = ('$ErrorActionPreference="Stop"; $shell=New-Object -ComObject WScript.Shell; '
              '$link=$shell.CreateShortcut($env:MYNAS_SHORTCUT); '
              '$link.TargetPath=$env:MYNAS_TARGET; $link.Arguments=$env:MYNAS_ARGS; '
              '$link.WorkingDirectory=$env:MYNAS_DIRECTORY; $link.IconLocation=$env:MYNAS_ICON; '
              '$link.Description="MyNas"; $link.Save(); '
              'foreach ($path in (ConvertFrom-Json $env:MYNAS_OLD_SHORTCUTS)) { '
              'if (Test-Path -LiteralPath $path) { $old=$shell.CreateShortcut($path); '
              'if (($old.TargetPath -eq $env:MYNAS_TARGET -or $old.TargetPath -eq $env:MYNAS_LEGACY_TARGET -or $old.TargetPath -eq $env:MYNAS_REGISTERED_LEGACY_TARGET) -and $old.Arguments -eq $env:MYNAS_ARGS) { '
              'Remove-Item -LiteralPath $path } } }')
    subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script],
                   check=True, timeout=20, env=environment,
                   creationflags=subprocess.CREATE_NO_WINDOW,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def load_hosts():
    return load_hosts_from(install_dir())


def load_hosts_from(directory):
    try:
        value = json.loads((Path(directory) / 'allowed-hosts.json').read_text(encoding='utf-8'))
        if not isinstance(value, list):
            return []
        return sorted(set(valid_host(host) for host in value))
    except (OSError, ValueError, TypeError):
        return []


def install(hosts, startup=None):
    import winreg
    allowed = sorted(set(valid_host(host) for host in hosts))
    if not allowed:
        raise ValueError('Hãy nhập ít nhất một địa chỉ router được phép.')
    # Validate startup before changing any setting.
    if startup:
        startup_command()
    copy_installed_files()
    destination = install_dir()
    command = subprocess.list2cmdline(launch_arguments('%1'))
    # The protocol argument must always stay quoted, including encoded spaces.
    command = command.removesuffix('%1') + '"%1"'
    (destination / 'allowed-hosts.json').write_text(json.dumps(allowed), encoding='utf-8')
    for scheme in (SCHEME, LEGACY_SCHEME):
        base = 'Software\\Classes\\' + scheme
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:MyNas')
            winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r'\shell\open\command') as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, command)
    register_shortcut()
    if startup is not None:
        set_startup(startup)


def asset(name):
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'assets' / name


def show_setup():
    from desktop_runtime import run
    return run()


def open_link(link):
    host, unc = parse_link(link)
    if host not in load_hosts():
        raise ValueError('IP này chưa được cho phép. Mở MyNas để cập nhật IP router.')
    os.startfile(unc, 'explore')


def main():
    if os.name != 'nt':
        raise SystemExit('Windows is required.')
    parser = argparse.ArgumentParser()
    parser.add_argument('link', nargs='?')
    parser.add_argument('--install', action='store_true')
    parser.add_argument('--allow-host', action='append', default=[])
    parser.add_argument('--settings', action='store_true')
    parser.add_argument('--background', action='store_true')
    parser.add_argument('--verify-package', metavar='REPORT_JSON', help=argparse.SUPPRESS)
    parser.add_argument('--configure-windows-alias', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.configure_windows_alias:
        from system_network import configure_windows_alias
        try:
            configure_windows_alias()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return 1
        return 0
    if args.verify_package:
        from package_check import verify
        return verify(args.verify_package)
    if args.install and args.allow_host:
        from setup_ui import application, ensure_network_component, show_error
        application(asset('mynas.ico'))
        try:
            ensure_network_component()
            install(args.allow_host)
        except Exception as exc:
            show_error(str(exc), asset('mynas.ico'))
            return 1
        return 0
    from desktop_runtime import run
    return run(link=args.link, background=args.background)


if __name__ == '__main__':
    sys.exit(main())
