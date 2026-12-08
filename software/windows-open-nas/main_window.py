"""One native Qt desktop window for NAS files, backup and private networking."""
import ipaddress
import json
import os
import re
from pathlib import Path
import socket
import webbrowser

from PySide6.QtCore import QThread, QTimer, Signal, Slot, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox,
    QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget)

import open_nas as backend
from desktop_client import CredentialVault, DesktopClient, load_profile, save_profile
from setup_ui import application, hint


class CallWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self.work = work

    def run(self):
        try:
            self.succeeded.emit(self.work())
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.work = None


class MainWindow(QDialog):
    background_changed = Signal()

    def __init__(self, client=None, parent=None, on_saved=None):
        super().__init__(parent)
        application(backend.asset('khoa-nas.ico'))
        self.setWindowTitle('My Nas')
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setMinimumSize(800, 560)
        self.resize(1050, 720)
        self.client = client or DesktopClient()
        self.vault = CredentialVault()
        self.on_saved = on_saved
        self.jobs = set()
        self.connected = False
        self.active_host = ''
        self.active_remote = False
        self.engine_started = False
        self._last_state = None
        self._network_scope = ''
        self._state_job = None
        self._auto_attempted = False
        self._pending_link = None
        self._closing = False
        self.profile = load_profile(backend.install_dir())
        self._build()
        if not self.profile.get('host'):
            self.tabs.setCurrentIndex(2)
        self.poll = QTimer(self)
        self.poll.setInterval(4000)
        self.poll.timeout.connect(self.refresh_state)
        self.poll.start()
        QTimer.singleShot(0, self.start_engine)

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(str(backend.asset('github-avatar.png'))).scaled(
            32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        top.addWidget(logo)
        title = QLabel('My Nas')
        font = title.font(); font.setPointSize(16); font.setBold(True); title.setFont(font)
        top.addWidget(title)
        self.summary = QLabel('Chưa kết nối NAS')
        top.addWidget(self.summary)
        top.addStretch()
        self.connect_button = QPushButton('Kết nối NAS')
        self.connect_button.setObjectName('connectNas')
        self.connect_button.setAutoDefault(False)
        self.connect_button.clicked.connect(self.toggle_connection)
        top.addWidget(self.connect_button)
        outer.addLayout(top)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('mainTabs')
        outer.addWidget(self.tabs, 1)
        from files_ui import FilesWidget
        from backup_ui import BackupWidget
        self.files = FilesWidget(self.client, self)
        self.backup = BackupWidget(self.client, self)
        available = lambda: not self.backup.has_active_jobs()
        self.files.set_operation_guards(can_change_share=available,
            can_start_transfer=available, can_mutate=available)
        self.backup.can_start_backup = lambda: not self.files.has_active_jobs()
        self.tabs.addTab(self.files, 'Tệp tin')
        self.tabs.addTab(self.backup, 'Sao lưu')
        self.tabs.addTab(self.connection_page(), 'Kết nối')
        self.tabs.addTab(self.settings_page(), 'Cài đặt')
        self.notice = QLabel()
        self.notice.setObjectName('desktopNotice')
        self.notice.setWordWrap(True)
        self.notice.hide()
        outer.addWidget(self.notice)
        self.notice_timer = QTimer(self)
        self.notice_timer.setSingleShot(True)
        self.notice_timer.timeout.connect(self.notice.hide)
        # Browser share changes are reflected in the backup destination.
        if hasattr(self.files, 'share_changed'):
            self.files.share_changed.connect(self.share_changed)
        if hasattr(self.backup, 'background_changed'):
            self.backup.background_changed.connect(lambda *_: self.background_changed.emit())

    def connection_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        group = QGroupBox('NAS của bạn')
        form = QFormLayout(group)
        self.host = QComboBox()
        self.host.setObjectName('nasHost')
        self.host.setEditable(True)
        self.host.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        saved_hosts = backend.load_hosts()
        for address in saved_hosts:
            self.host.addItem(address)
        preferred_host = self.profile.get('host') or next((host for host in saved_hosts
            if ipaddress.ip_address(host) in ipaddress.ip_network('100.64.0.0/10')), next(iter(saved_hosts), ''))
        self.host.setEditText(str(preferred_host))
        self.mode = QComboBox()
        self.mode.addItems(['Từ xa · Tailscale trong My Nas', 'Mạng nội bộ · LAN'])
        default_remote = not preferred_host or ipaddress.ip_address(preferred_host) in ipaddress.ip_network('100.64.0.0/10')
        self.mode.setCurrentIndex(0 if self.profile.get('remote', default_remote) else 1)
        self.user = QLineEdit(str(self.profile.get('user', 'nas')))
        self.user.setObjectName('smbUser')
        self.password = QLineEdit()
        self.password.setObjectName('smbPassword')
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.connect_nas)
        self.remember = QCheckBox('Nhớ mật khẩu trên máy tính này')
        self.remember.setChecked(bool(self.profile.get('remember', False)))
        self.auto = QCheckBox('Tự kết nối khi mở My Nas')
        self.auto.setChecked(bool(self.profile.get('auto_connect', True)))
        self.user.editingFinished.connect(self.restore_password)
        self.host.lineEdit().editingFinished.connect(self.restore_password)
        self.mode.currentIndexChanged.connect(self.restore_password)
        form.addRow('Địa chỉ NAS:', self.host)
        form.addRow('Kết nối:', self.mode)
        form.addRow('Tài khoản SMB:', self.user)
        form.addRow('Mật khẩu SMB:', self.password)
        form.addRow('', self.remember)
        form.addRow('', self.auto)
        self.save_connection = QPushButton('Lưu kết nối')
        self.save_connection.setMaximumWidth(160)
        self.save_connection.setAutoDefault(False)
        self.save_connection.clicked.connect(self.save_current_profile)
        form.addRow('', self.save_connection)
        layout.addWidget(group)
        tailnet = QGroupBox('Tailscale tích hợp')
        network_layout = QVBoxLayout(tailnet)
        self.network_status = QLabel('Đang chuẩn bị kết nối…')
        self.network_status.setObjectName('tailnetState')
        network_layout.addWidget(self.network_status)
        self.peer_picker = QComboBox()
        self.peer_picker.addItem('Thiết bị trong tài khoản Tailscale', '')
        self.peer_picker.setEnabled(False)
        self.peer_picker.activated.connect(self.select_peer)
        network_layout.addWidget(self.peer_picker)
        buttons = QHBoxLayout()
        self.login_button = QPushButton('Đăng nhập Tailscale')
        self.login_button.setAutoDefault(False)
        self.login_button.clicked.connect(self.login)
        self.discover_button = QPushButton('Tìm thiết bị')
        self.discover_button.setAutoDefault(False)
        self.discover_button.clicked.connect(self.discover)
        self.logout_button = QPushButton('Đăng xuất')
        self.logout_button.setAutoDefault(False)
        self.logout_button.clicked.connect(self.logout)
        buttons.addWidget(self.login_button)
        buttons.addWidget(self.discover_button)
        buttons.addWidget(self.logout_button)
        buttons.addStretch()
        network_layout.addLayout(buttons)
        network_layout.addWidget(hint('Đăng nhập một lần bằng trình duyệt. My Nas tự giữ kết nối; không cần cài Tailscale riêng.'))
        layout.addWidget(tailnet)
        layout.addStretch()
        return page

    def settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        startup = QGroupBox('Windows')
        form = QVBoxLayout(startup)
        self.startup = QCheckBox('Khởi động cùng Windows')
        self.startup.setChecked(backend.startup_enabled())
        form.addWidget(self.startup)
        form.addWidget(hint('Chạy ở khay hệ thống để giữ kết nối và sao lưu tự động.'))
        save = QPushButton('Lưu thiết lập')
        save.setAutoDefault(False)
        save.clicked.connect(self.save_settings)
        form.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(startup)
        tools = QGroupBox('Công cụ Windows')
        tools_layout = QHBoxLayout(tools)
        explorer = QPushButton('Mở trong File Explorer')
        explorer.setAutoDefault(False)
        explorer.clicked.connect(self.open_explorer)
        mapped_copy = QPushButton('Sao chép ổ mạng…')
        mapped_copy.setAutoDefault(False)
        mapped_copy.clicked.connect(self.open_legacy_transfer)
        tools_layout.addWidget(explorer)
        tools_layout.addWidget(mapped_copy)
        tools_layout.addStretch()
        layout.addWidget(tools)
        layout.addWidget(hint('Explorer dùng kết nối mạng của Windows. Tệp tin và Sao lưu trong My Nas dùng kết nối tích hợp.'))
        about = QGroupBox('Giới thiệu')
        about_layout = QVBoxLayout(about)
        about_layout.addWidget(QLabel('My Nas ' + backend.APP_VERSION))
        about_layout.addWidget(QLabel('© Trần Đăng Khoa.'))
        licenses = QPushButton('Thư viện và giấy phép')
        licenses.setAutoDefault(False)
        licenses.clicked.connect(self.show_licenses)
        about_layout.addWidget(licenses, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(about)
        layout.addStretch()
        return page

    def show_licenses(self):
        if not getattr(self, '_license_dialog', None):
            dialog = QDialog(self)
            dialog.setWindowTitle('Thư viện và giấy phép · My Nas')
            dialog.resize(900, 650)
            layout = QVBoxLayout(dialog)
            tabs = QTabWidget(dialog)
            tabs.setObjectName('licenseTabs')
            dialog.tabs = tabs
            resources = (
                ('Thông tin', 'THIRD-PARTY-NOTICES.md',
                 'Chưa tìm thấy tệp thông tin giấy phép trong gói My Nas.'),
                ('Go và Tailscale', 'native-licenses.txt',
                 'Thông tin giấy phép Go/Tailscale được tạo khi đóng gói ứng dụng. '
                 'Tệp này không có trong bản mã nguồn hiện tại.'),
                ('Qt LGPL 3.0', 'licenses/LGPL-3.0.txt',
                 'Không tìm thấy văn bản giấy phép Qt LGPL 3.0 trong gói My Nas.'),
                ('Qt GPL 3.0', 'licenses/GPL-3.0.txt',
                 'Không tìm thấy văn bản giấy phép Qt GPL 3.0 trong gói My Nas.'),
            )
            for title, resource, missing_text in resources:
                page = QWidget(tabs)
                page_layout = QVBoxLayout(page)
                text = QTextBrowser(page)
                text.setReadOnly(True)
                text.setOpenExternalLinks(False)
                try:
                    content = backend.asset(resource).read_text(encoding='utf-8')
                except (OSError, UnicodeError):
                    content = missing_text
                text.setPlainText(content)
                page_layout.addWidget(text)
                tabs.addTab(page, title)
            layout.addWidget(tabs)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=dialog)
            buttons.button(QDialogButtonBox.StandardButton.Close).setText('Đóng')
            buttons.rejected.connect(dialog.close)
            buttons.accepted.connect(dialog.close)
            layout.addWidget(buttons)
            self._license_dialog = dialog
        self._license_dialog.show()
        self._license_dialog.raise_()
        self._license_dialog.activateWindow()

    def notify(self, text):
        self.notice.setText(text)
        self.notice.show()
        self.notice_timer.start(12000)

    def run_job(self, work, success=None, failure=None):
        if self._closing:
            return None
        worker = CallWorker(work, self)
        self.jobs.add(worker)
        worker.success_callback = success
        worker.failure_callback = failure or self.notify
        worker.succeeded.connect(self._job_succeeded)
        worker.failed.connect(self._job_failed)
        worker.finished.connect(lambda: self.jobs.discard(worker))
        worker.finished.connect(worker.deleteLater)
        worker.start()
        return worker

    @Slot(object)
    def _job_succeeded(self, result):
        worker = self.sender()
        callback = getattr(worker, 'success_callback', None)
        if callback and not self._closing:
            try:
                callback(result)
            except Exception:
                self.notify('Chưa cập nhật được giao diện. Làm mới hoặc kết nối lại NAS.')

    @Slot(str)
    def _job_failed(self, message):
        worker = self.sender()
        callback = getattr(worker, 'failure_callback', None)
        if callback and not self._closing:
            callback(message)

    def start_engine(self):
        self.run_job(self.client.start, self.engine_ready, self.engine_failed)

    def engine_ready(self, state):
        self.engine_started = True
        self.apply_state(state)
        self.restore_password()
        self.maybe_auto_connect()

    def engine_failed(self, text):
        self.network_status.setText('Chưa khởi động được kết nối từ xa')
        self.notify(text)
        # LAN files remain available even if private Tailscale failed to start.
        self.restore_password()
        self.maybe_auto_connect()

    def refresh_state(self):
        if not self.engine_started or (self._state_job and self._state_job.isRunning()):
            return
        self._state_job = self.run_job(lambda: self.client.call('state', timeout=8), self.apply_state)
        if self._state_job:
            self._state_job.finished.connect(lambda: setattr(self, '_state_job', None))

    def apply_state(self, state):
        state = state if isinstance(state, dict) else {}
        value = state.get('state', 'Stopped')
        previous = self._last_state
        self._last_state = value
        old_scope = self._network_scope
        scope = state.get('scope', '')
        self._network_scope = scope if isinstance(scope, str) and re.fullmatch(r'[0-9a-f]{64}', scope) else ''
        if self._network_scope != old_scope and self.mode.currentIndex() == 0:
            self._auto_attempted = False
            self.password.clear()
            self.restore_password()
        messages = {'Running': 'Đã kết nối Tailscale', 'NeedsLogin': 'Chưa đăng nhập Tailscale',
            'NeedsMachineAuth': 'Chờ phê duyệt thiết bị trong Tailscale', 'Starting': 'Đang kết nối Tailscale…',
            'Stopped': 'Tailscale chưa kết nối', 'NoState': 'Đang chuẩn bị Tailscale…'}
        self.network_status.setText(messages.get(value, 'Chưa kết nối được Tailscale'))
        self.login_button.setEnabled(value != 'Running')
        self.discover_button.setEnabled(value == 'Running')
        self.logout_button.setEnabled(value not in ('Stopped', 'NoState', 'NeedsLogin'))
        if value == 'Running':
            if previous != 'Running':
                self.discover()
            self.maybe_auto_connect()

    def maybe_auto_connect(self):
        if self._auto_attempted or self.connected or not self.profile.get('auto_connect', True):
            return
        if not self.host.currentText().strip() or not self.password.text():
            return
        if self.mode.currentIndex() == 0 and self.network_status.text() != 'Đã kết nối Tailscale':
            return
        if self.mode.currentIndex() == 0 and self.profile.get('network_scope') != self._network_scope:
            return
        self._auto_attempted = True
        self.connect_nas()

    def login(self):
        self.login_button.setEnabled(False)
        def ready(result):
            self.engine_started = True
            url = result.get('url', '') if isinstance(result, dict) else ''
            if url:
                from urllib.parse import urlsplit
                parsed = urlsplit(url)
                if parsed.scheme != 'https' or parsed.hostname not in ('login.tailscale.com', 'controlplane.tailscale.com'):
                    self.notify('Địa chỉ đăng nhập chưa hợp lệ. Hãy thử lại.')
                else:
                    webbrowser.open(url)
                    self.notify('Hoàn tất đăng nhập trong trình duyệt rồi quay lại My Nas.')
            self.refresh_state()
        def begin():
            if not self.engine_started:
                self.client.start()
            return self.client.call('login', timeout=25)
        self.run_job(begin, ready, lambda text: (self.login_button.setEnabled(True), self.notify(text)))

    def discover(self):
        self.discover_button.setEnabled(False)
        def apply(result):
            self.discover_button.setEnabled(True)
            current = self.host.currentText()
            devices = result.get('devices', []) if isinstance(result, dict) else []
            self.host.clear()
            self.peer_picker.clear()
            self.peer_picker.addItem('Chọn thiết bị NAS…', '')
            for device in devices:
                if not device.get('online'):
                    continue
                ip = device.get('ip', '')
                try:
                    backend.valid_host(ip)
                except ValueError:
                    continue
                self.host.addItem(ip)
                self.host.setItemData(self.host.count() - 1, device.get('name', ip), Qt.ItemDataRole.ToolTipRole)
                self.peer_picker.addItem(f"{device.get('name', ip)} · {ip}", ip)
            self.host.setEditText(current)
            self.peer_picker.setEnabled(self.peer_picker.count() > 1)
            self.notify('Đã tìm thấy %d thiết bị trực tuyến. Chọn địa chỉ NAS để kết nối.' % self.host.count())
        self.run_job(lambda: self.client.call('discover', timeout=12), apply,
            lambda text: (self.discover_button.setEnabled(True), self.notify(text)))

    def select_peer(self, index):
        address = self.peer_picker.itemData(index)
        if address:
            self.host.setEditText(address)
            self.mode.setCurrentIndex(0)
            self.restore_password()

    def restore_password(self):
        if not self.remember.isChecked() or not self.host.currentText().strip():
            return
        scope = self._network_scope if self.mode.currentIndex() == 0 else 'lan'
        if self.mode.currentIndex() == 0 and (not scope or self.profile.get('network_scope') != scope):
            self.password.clear()
            return
        try:
            self.vault.scope = scope
            password = self.vault.load(self.host.currentText().strip(), self.user.text().strip())
            self.password.setText(password)
        except Exception as error:
            self.notify(str(error))

    def current_profile(self):
        return {'host': backend.valid_host(self.host.currentText().strip()), 'user': self.user.text().strip(),
            'remote': self.mode.currentIndex() == 0, 'remember': self.remember.isChecked(),
            'auto_connect': self.auto.isChecked(), 'share': self.profile.get('share', ''),
            'network_scope': self._network_scope if self.mode.currentIndex() == 0 else 'lan'}

    def save_current_profile(self):
        try:
            profile = self.current_profile()
            if not profile['user']:
                raise ValueError('Hãy nhập tài khoản SMB.')
            self.persist_profile(profile, self.password.text())
            self.notify('Đã lưu kết nối.')
        except Exception as error:
            self.notify(str(error))

    def persist_profile(self, profile, password):
        previous = dict(self.profile)
        scope = profile.get('network_scope', '')
        if profile['remember'] and profile['remote'] and not scope:
            raise ValueError('Đăng nhập Tailscale trước khi lưu mật khẩu cho kết nối từ xa.')
        self.vault.scope = scope
        if profile['remember']:
            if password:
                self.vault.save(profile['host'], profile['user'], password)
        else:
            scopes = {scope}
            if previous.get('host') == profile['host'] and previous.get('user') == profile['user']:
                scopes.add(previous.get('network_scope', ''))
            for known_scope in scopes:
                self.vault.scope = known_scope
                self.vault.forget(profile['host'], profile['user'])
        self.vault.scope = scope
        save_profile(backend.install_dir(), profile)
        self.profile = profile

    def save_settings(self):
        try:
            hosts = backend.load_hosts()
            if self.host.currentText().strip():
                hosts = sorted(set(hosts + [backend.valid_host(self.host.currentText().strip())]))
            if hosts:
                backend.install(hosts, self.startup.isChecked())
            else:
                backend.copy_installed_files()
                backend.register_shortcut()
                backend.set_startup(self.startup.isChecked())
            if self.on_saved:
                self.on_saved()
            self.background_changed.emit()
            self.notify('Đã lưu thiết lập.')
        except Exception as error:
            self.notify(str(error))

    def toggle_connection(self):
        if self.connected:
            self.disconnect_nas()
        else:
            self.connect_nas()

    def has_active_jobs(self):
        return bool(self.jobs) or self.files.has_active_jobs() or self.backup.has_active_jobs()

    def connect_nas(self):
        if self.files.has_active_jobs() or self.backup.has_active_jobs():
            self.notify('Chờ tác vụ hiện tại kết thúc trước khi đổi kết nối.')
            return
        self._auto_attempted = True
        try:
            profile = self.current_profile()
            if not profile['user']:
                raise ValueError('Nhập tài khoản SMB.')
        except ValueError as error:
            self.tabs.setCurrentIndex(2)
            self.notify(str(error))
            return
        password = self.password.text()
        self.connect_button.setEnabled(False)
        self.connect_button.setText('Đang kết nối…')
        def work():
            return self.client.call('connect', {'host': profile['host'], 'user': profile['user'],
                'password': password, 'domain': '', 'remote': profile['remote']}, timeout=25)
        def success(result):
            self.connected = True
            self.active_host, self.active_remote = profile['host'], profile['remote']
            self.connect_button.setText('Ngắt kết nối')
            self.connect_button.setEnabled(True)
            self.summary.setText(profile['host'])
            try:
                self.persist_profile(profile, password)
            except Exception as error:
                self.notify(str(error))
            if not profile['remember']:
                self.password.clear()
            preferred = self.backup.preferred_share(profile['host']) or profile.get('share', '')
            if self._pending_link and self._pending_link[0] == profile['host']:
                preferred = self._pending_link[1]
                self._pending_link = None
            self.files.set_connection(profile['host'], result.get('shares', []), preferred_share=preferred)
            self.background_changed.emit()
            self.tabs.setCurrentIndex(0)
        def failure(text):
            self.connected = False
            self.connect_button.setText('Kết nối NAS')
            self.connect_button.setEnabled(True)
            self.summary.setText('Chưa kết nối NAS')
            self.files.disconnect_view()
            self.backup.disconnect_view()
            self.background_changed.emit()
            self.tabs.setCurrentIndex(2)
            self.notify(text)
        self.run_job(work, success, failure)

    def share_changed(self, share):
        self.backup.set_connection(self.active_host, share, self.active_remote)
        self.profile['share'] = share
        try:
            save_profile(backend.install_dir(), self.profile)
        except OSError:
            self.notify('Chưa lưu được chia sẻ vừa chọn. Kiểm tra dung lượng ổ Windows.')

    def disconnect_nas(self):
        if self.files.has_active_jobs() or self.backup.has_active_jobs():
            self.notify('Dừng sao chép hoặc sao lưu trước khi ngắt kết nối.')
            return
        self._auto_attempted = True
        self.connect_button.setEnabled(False)
        def done(_):
            self.connected = False
            self.connect_button.setEnabled(True)
            self.connect_button.setText('Kết nối NAS')
            self.summary.setText('Chưa kết nối NAS')
            self.files.disconnect_view()
            self.backup.disconnect_view()
        self.run_job(lambda: self.client.call('disconnect', timeout=15), done,
                     lambda text: (self.connect_button.setEnabled(True), self.notify(text)))

    def logout(self):
        if self.has_active_jobs():
            self.notify('Chờ hoặc dừng các tác vụ trước khi đăng xuất Tailscale.')
            return
        if QMessageBox.question(self, 'Đăng xuất Tailscale', 'Ngắt kết nối từ xa của My Nas trên máy này?') != QMessageBox.StandardButton.Yes:
            return
        def done(_):
            self.engine_started = False
            self.connected = False
            self.connect_button.setText('Kết nối NAS')
            self.summary.setText('Chưa kết nối NAS')
            self.files.disconnect_view()
            self.backup.disconnect_view()
            self.start_engine()
        self.run_job(lambda: self.client.call('logout', timeout=20), done)

    def open_nas_link(self, link):
        host, unc = backend.parse_link(link)
        if host not in backend.load_hosts():
            raise ValueError('Địa chỉ này chưa được cho phép. Thêm địa chỉ trong Kết nối.')
        share = unc.split('\\')[3]
        self.showNormal(); self.raise_(); self.activateWindow()
        if self.connected and self.active_host == host:
            self.files.open_share(share)
            self.tabs.setCurrentIndex(0)
        else:
            self._pending_link = (host, share)
            self.host.setEditText(host)
            self.mode.setCurrentIndex(0 if ipaddress.ip_address(host) in ipaddress.ip_network('100.64.0.0/10') else 1)
            self.restore_password()
            self.tabs.setCurrentIndex(2)
            if self.password.text():
                self.connect_nas()
            else:
                self.notify('Nhập mật khẩu SMB để mở thư mục trong My Nas.')

    def open_explorer(self):
        try:
            host = backend.valid_host(self.active_host or self.host.currentText().strip())
        except ValueError as error:
            self.notify(str(error)); return
        def probe():
            with socket.create_connection((host, 445), timeout=3):
                return True
        def opened(_):
            os.startfile('\\\\' + host, 'explore')
        self.run_job(probe, opened, lambda _: self.notify(
            'Windows chưa có đường tới NAS. Dùng tab Tệp tin để truy cập bằng Tailscale tích hợp.'))

    def open_legacy_transfer(self):
        from transfer_ui import TransferDialog
        if not hasattr(self, '_legacy_transfer') or not self._legacy_transfer.isVisible():
            self._legacy_transfer = TransferDialog(self, backend.load_hosts())
        self._legacy_transfer.show()

    def background_required(self):
        method = getattr(self.backup, 'background_required', None)
        return bool(method and method())

    def closeEvent(self, event):
        if self.has_active_jobs():
            event.ignore()
            self.notify('Tác vụ đang chạy. Dừng tác vụ hoặc chờ hoàn tất trước khi đóng.')
            return
        super().closeEvent(event)

    def reject(self):
        if self.has_active_jobs():
            self.notify('Tác vụ đang chạy. Dừng tác vụ hoặc chờ hoàn tất trước khi đóng.')
            return
        super().reject()

    def shutdown(self):
        self._closing = True
        self.poll.stop()
        self.client.close()
