"""One per-user settings/tray process; local IPC never accepts executable paths."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

import open_nas as backend
from setup_ui import application, show_error, ensure_network_component


def server_name(directory=None):
    directory = Path(directory) if directory is not None else backend.install_dir()
    key = str(directory.resolve()).casefold().encode('utf-8')
    prefix = backend.LEGACY_NAME if directory.name.casefold() == backend.LEGACY_NAME.casefold() else backend.APP_NAME
    return prefix + '-' + hashlib.sha256(key).hexdigest()[:24]


def relay(message, timeout=700, directory=None):
    client = QLocalSocket()
    client.connectToServer(server_name(directory))
    if not client.waitForConnected(timeout):
        return None
    data = json.dumps(message).encode('utf-8') + b'\n'
    client.write(data)
    client.flush()
    if client.bytesAvailable() == 0:
        client.waitForReadyRead(timeout)
    reply = bytes(client.readAll())
    client.disconnectFromServer()
    try:
        return json.loads(reply)
    except (ValueError, UnicodeError):
        return {'ok': False}


def relocate(link, background):
    """Downloaded builds hand over to the stable installation, including updates."""
    if not getattr(sys, 'frozen', False):
        return False
    target = backend.install_dir() / (backend.APP_NAME + '.exe')
    source = Path(sys.executable)
    if source.resolve() == target.resolve():
        return False
    changed = not target.is_file() or hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(target.read_bytes()).digest()
    legacy = backend.registered_startup_directory()
    old_data = backend.legacy_data_directory() if changed else None
    legacy_hosts = backend.load_hosts_from(legacy) if legacy is not None else []
    if changed and not background:
        # Install prerequisites before moving or replacing existing application data.
        ensure_network_component()
    old_locations = {p for p in (legacy, old_data) if p is not None and p.resolve() != backend.install_dir().resolve()}
    for directory in old_locations:
        response = relay({'action': 'quit-for-update'}, directory=directory)
        if response is not None and not response.get('ok'):
            raise ValueError('Đóng cửa sổ MyNas cũ rồi mở lại bản cập nhật.')
        if response:
            time.sleep(0.8)
    if changed:
        response = relay({'action': 'quit-for-update'})
        if response is not None and not response.get('ok'):
            raise ValueError('Đóng cửa sổ cài đặt MyNas rồi chạy lại bản cập nhật.')
        if response:
            time.sleep(0.8)
        migrated = backend.migrate_legacy_data(old_data)
        try:
            backend.copy_installed_files()
        except Exception:
            if migrated and not target.exists():
                backend.install_dir().rename(old_data)
            raise
        # Keep the old binary as a clearly named rollback copy until a live check.
        previous = backend.install_dir() / (backend.LEGACY_NAME + '.exe')
        if migrated and previous.is_file():
            previous.rename(backend.install_dir() / 'MyNas-previous.exe')
    hosts = sorted(set(backend.load_hosts() + legacy_hosts))
    if hosts and changed:
        # Preserve the existing startup choice. Only saving the checkbox changes it.
        backend.install(hosts, startup=True if legacy is not None else None)
    else:
        backend.register_shortcut()
        if changed and legacy is not None:
            backend.set_startup(True)
    args = ['--background'] if background else [link] if link else ['--settings']
    subprocess.Popen([str(target), *args], creationflags=subprocess.CREATE_NO_WINDOW)
    return True


class DesktopRuntime:
    def __init__(self, app):
        self.app = app
        self.window = None
        self.tray = None
        self.menu = None
        self.clients = set()
        backend.install_dir().mkdir(parents=True, exist_ok=True)
        self.lock = QLockFile(str(backend.install_dir() / 'desktop.lock'))
        self.lock.setStaleLockTime(0)
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.accept)
        self.app.aboutToQuit.connect(self.cleanup)

    def start(self):
        return self.lock.tryLock(0) and self.server.listen(server_name())

    def cleanup(self):
        if self.window is not None and hasattr(self.window, 'shutdown'):
            self.window.shutdown()
        if self.tray:
            self.tray.hide()
        self.server.close()
        self.lock.unlock()

    def settings(self):
        if self.window is not None:
            self.window.showNormal()
            self.window.raise_()
            self.window.activateWindow()
            return
        from main_window import MainWindow
        self.window = MainWindow(on_saved=self.update_tray)
        self.window.finished.connect(self.closed)
        self.window.background_changed.connect(self.update_tray)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def closed(self, _result):
        self.update_tray()
        if self.tray is None or not self.tray.isVisible():
            self.app.quit()

    def update_tray(self):
        enabled = backend.startup_enabled() or bool(self.window and
            (self.window.connected or self.window.background_required()))
        if not enabled:
            if self.tray:
                self.tray.hide()
            return
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        if self.tray is None:
            self.tray = QSystemTrayIcon(QIcon(str(backend.asset('mynas.ico'))), self.app)
            self.tray.setToolTip('MyNas')
            self.tray.activated.connect(lambda reason: self.settings() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.menu = QMenu()
        self.menu.addAction('Mở MyNas', self.settings)
        hosts = backend.load_hosts()
        if hosts:
            self.menu.addSeparator()
            for host in hosts:
                self.menu.addAction('Mở NAS · ' + host, lambda checked=False, h=host: self.open_host(h))
        self.menu.addSeparator()
        self.menu.addAction('Thoát', self.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.show()

    def accept(self):
        while self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            client.setReadBufferSize(4097)
            client._buffer = bytearray()
            self.clients.add(client)
            client.readyRead.connect(lambda c=client: self.read(c))
            client.disconnected.connect(lambda c=client: self.release(c))
            client._timeout = QTimer(client)
            client._timeout.setSingleShot(True)
            client._timeout.timeout.connect(client.abort)
            client._timeout.start(2500)
            if client.bytesAvailable():
                self.read(client)

    def release(self, client):
        self.clients.discard(client)
        client.deleteLater()

    def read(self, client):
        client._buffer.extend(bytes(client.readAll()))
        if len(client._buffer) > 4096:
            client.abort()
            return
        if b'\n' not in client._buffer:
            return
        ok = False
        status = None
        try:
            message = json.loads(bytes(client._buffer).decode('utf-8'))
            if not isinstance(message, dict) or set(message) - {'action', 'link'}:
                raise ValueError('invalid request')
            action = message.get('action')
            if action == 'settings':
                self.settings()
                ok = True
            elif action == 'background':
                ok = True
            elif action == 'status':
                # Read-only diagnostics, never credentials, addresses or auth URLs.
                window = self.window
                status = {'version': backend.APP_VERSION,
                    'connected': bool(window and getattr(window, 'connected', False)),
                    'mounted': bool(window and getattr(getattr(window, 'files', None), '_mounted_share', '')),
                    'tailnet': getattr(window, '_last_state', None) if window else None}
                ok = True
            elif action == 'open' and isinstance(message.get('link'), str):
                self.open_link(message['link'])
                ok = True
            elif action == 'quit-for-update' and not (self.window and
                    (self.window.isVisible() or self.window.has_active_jobs())):
                ok = True
                QTimer.singleShot(150, self.app.quit)
        except (ValueError, OSError, TypeError):
            # Never display or execute untrusted IPC fields as a command.
            pass
        reply = {'ok': ok}
        if status is not None:
            reply['status'] = status
        client.write(json.dumps(reply).encode() + b'\n')
        client.flush()
        client.disconnectFromServer()

    def open_link(self, link):
        host, _unc = backend.parse_link(link)
        if host not in backend.load_hosts():
            raise ValueError('IP này chưa được cho phép. Mở MyNas để cập nhật IP router.')
        self.settings()
        self.window.open_nas_link(link)

    def open_host(self, host):
        self.settings()
        self.window.host.setEditText(backend.valid_host(host))
        self.window.restore_password()
        self.window.tabs.setCurrentIndex(2)

    def quit(self):
        if self.window and self.window.has_active_jobs():
            self.settings()
            self.window.notify('Dừng tác vụ đang chạy trước khi thoát MyNas.')
            return
        self.app.quit()


def run(link=None, background=False):
    app = application(backend.asset('mynas.ico'))
    app.setApplicationVersion(backend.APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    try:
        if background and not backend.startup_enabled():
            return 0
        if relocate(link, background):
            return 0
        request = {'action': 'open', 'link': link} if link else {'action': 'background' if background else 'settings'}
        if link:
            # Validate before forwarding. Receiver also repeats allowlist validation.
            host, _unc = backend.parse_link(link)
            if host not in backend.load_hosts():
                raise ValueError('IP này chưa được cho phép. Mở MyNas để cập nhật IP router.')
        response = relay(request, timeout=250)
        if response is not None:
            if not response.get('ok'):
                raise ValueError('MyNas chưa hoàn tất thao tác. Hãy thử lại.')
            return 0
        if not background and getattr(sys, 'frozen', False):
            ensure_network_component()
        runtime = DesktopRuntime(app)
        if not runtime.start():
            response = relay(request, timeout=1200)
            if response and response.get('ok'):
                return 0
            raise ValueError('MyNas đang khởi động. Hãy mở lại sau giây lát.')
        runtime.update_tray()
        if link:
            runtime.open_link(link)
        elif background:
            # One private node supplies in-app connectivity and scheduled backup.
            # Creating the window does not display it for a logon launch.
            from main_window import MainWindow
            runtime.window = MainWindow(on_saved=runtime.update_tray)
            runtime.window.finished.connect(runtime.closed)
            runtime.window.background_changed.connect(runtime.update_tray)
        elif not background:
            runtime.settings()
        if background and (not runtime.tray or not runtime.tray.isVisible()):
            runtime.cleanup()
            return 0
        return app.exec()
    except Exception as exc:
        if not background:
            show_error(str(exc), backend.asset('mynas.ico'))
        return 1
