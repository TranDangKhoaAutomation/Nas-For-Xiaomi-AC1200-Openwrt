"""One native Qt desktop window for NAS files, backup and private networking."""
import ipaddress
import json
import os
import re
from pathlib import Path
import socket
import webbrowser

from PySide6.QtCore import QThread, QTimer, Signal, Slot, Qt, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox,
    QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QTabWidget, QTextBrowser, QListWidget, QListWidgetItem, QFrame,
    QVBoxLayout, QWidget)

import open_nas as backend
from desktop_client import CredentialVault, DesktopClient, load_profile, save_profile
from windows_smb import RoutedClient
from setup_ui import application, hint
from window_bounds import add_scroll_tab
import system_network as vpn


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
        application(backend.asset('mynas.ico'))
        self.setWindowTitle('MyNas')
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setMinimumSize(440, 300)
        self.resize(1220, 780)
        self.client = client or RoutedClient(embedded=DesktopClient())
        self._real_client = client is None
        self._system_state = {'state': 'Unknown', 'scope': '', 'peers': [], 'ips': []}
        self._vpn_job = None
        self._vpn_busy = False
        self._nas_vpn_pending = None
        self._manual_nas_cancelled = False
        self._nas_connecting = False
        self._windows_alias_authenticated = False
        self._system_scope = ''
        self._active_system_scope = ''
        self._system_route_lost = False
        self._embedded_starting = False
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
        QTimer.singleShot(0, self.start_selected_network)
        self.vpn_poll = QTimer(self)
        self.vpn_poll.setInterval(12000)
        self.vpn_poll.timeout.connect(self.refresh_system)
        if self._real_client:
            self.vpn_poll.start()
            QTimer.singleShot(150, self.refresh_system)

    def _build(self):
        from modern_theme import STYLE, icon, label
        self.setObjectName('nasShell')
        self.setStyleSheet(STYLE)
        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(196)
        navbox = QVBoxLayout(sidebar)
        navbox.setContentsMargins(12, 20, 12, 14)
        navbox.setSpacing(10)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon('server', '#50dfc2', 28).pixmap(QSize(28, 28)))
        brand.addWidget(logo)
        brand.addWidget(label('MyNas', 'brand'), 1)
        navbox.addLayout(brand)
        navbox.addWidget(label('PERSONAL CLOUD', 'sidebarSection'))
        navbox.addSpacing(12)
        navbox.addWidget(label('KHÔNG GIAN LÀM VIỆC', 'sidebarSection'))
        self.navigation = QListWidget()
        self.navigation.setObjectName('sideNavigation')
        self.navigation.setIconSize(QSize(20, 20))
        self.navigation.setUniformItemSizes(True)
        self.navigation.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        navbox.addWidget(self.navigation, 1)
        navbox.addWidget(label('MyNas  ·  ' + backend.APP_VERSION, 'sidebarFooter'))
        navbox.addWidget(label('Private workspace', 'sidebarFooter'))
        shell.addWidget(sidebar)
        workspace = QWidget()
        outer = QVBoxLayout(workspace)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QFrame()
        header.setObjectName('workspaceHeader')
        header.setMinimumHeight(58)
        top = QHBoxLayout(header)
        top.setContentsMargins(19, 8, 19, 8)
        self.workspace_title = label('Tổng quan', 'workspaceTitle')
        top.addWidget(self.workspace_title)
        top.addStretch()
        self.summary = QLabel('Chưa kết nối NAS')
        self.summary.setObjectName('connectionBadge')
        top.addWidget(self.summary)
        self.connect_button = QPushButton('Kết nối NAS')
        self.connect_button.setObjectName('connectNas')
        self.connect_button.setAutoDefault(False)
        self.connect_button.clicked.connect(self.toggle_connection)
        top.addWidget(self.connect_button)
        outer.addWidget(header)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('mainTabs')
        self.tabs.tabBar().hide()
        self.tabs.setMinimumSize(0, 0)
        self.content_scroll = QScrollArea(workspace)
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setWidget(self.tabs)
        outer.addWidget(self.content_scroll, 1)
        shell.addWidget(workspace, 1)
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
        from control_center import ControlCenter
        self.control_center = ControlCenter(self, backend.install_dir())
        self.tabs.addTab(self.control_center.dashboard, 'Tổng quan')
        self.tabs.addTab(self.control_center.drive_page, 'Ổ mạng')
        self.tabs.addTab(self.control_center.sync_page, 'Đồng bộ')
        self._nav_order = [4, 5, 6, 0, 1, 2, 3]
        for i, kind in zip(self._nav_order, ('dashboard', 'drive', 'sync', 'folder', 'backup', 'network', 'settings')):
            item = QListWidgetItem(icon(kind, '#c0d5e6', 20), self.tabs.tabText(i))
            item.setSizeHint(QSize(160, 41))
            self.navigation.addItem(item)
        self.tabs.currentChanged.connect(lambda i: self.workspace_title.setText(self.tabs.tabText(i)))
        self.navigation.currentRowChanged.connect(lambda i: self.tabs.setCurrentIndex(self._nav_order[i]) if 0 <= i < len(self._nav_order) else None)
        self.tabs.currentChanged.connect(lambda i: self.navigation.setCurrentRow(self._nav_order.index(i)) if i in self._nav_order else None)
        self.tabs.setCurrentIndex(4)
        self.navigation.setCurrentRow(0)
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
        if backend.NAS_ALIAS_IP in saved_hosts or self.profile.get('host') == backend.NAS_ALIAS_IP:
            self.host.addItem(backend.NAS_ALIAS)
        for address in saved_hosts:
            self.host.addItem(address)
        if self.host.findText(backend.NAS_ALIAS_IP) < 0 and self.host.findText(backend.NAS_ALIAS) >= 0:
            self.host.addItem(backend.NAS_ALIAS_IP)
        preferred_host = self.profile.get('host') or next((host for host in saved_hosts
            if ipaddress.ip_address(host) in ipaddress.ip_network('100.64.0.0/10')), next(iter(saved_hosts), ''))
        self.host.setEditText(backend.display_host(str(preferred_host)))
        self.host.lineEdit().setPlaceholderText('mynas hoặc IP NAS')
        self.host.setToolTip('mynas = 100.114.53.95; IP vẫn dùng được')
        self.mode = QComboBox()
        self.mode.addItems(['Từ xa · Engine riêng (dự phòng)', 'Mạng nội bộ · LAN', 'Từ xa · VPN MyNas (khuyên dùng)'])
        default_remote = not preferred_host or vpn.is_tailnet_ip(preferred_host)
        saved_mode = self.profile.get('connection_mode')
        if saved_mode in ('system', 'embedded', 'lan'):
            selected = {'embedded':0, 'lan':1, 'system':2}[saved_mode]
        elif self.profile.get('remote', default_remote):
            selected = 2 if self._real_client else 0
        else:
            selected = 1
        self.mode.setCurrentIndex(selected)
        self.user = QLineEdit(str(self.profile.get('user', 'nas')))
        self.user.setObjectName('smbUser')
        self.password = QLineEdit()
        self.password.setObjectName('smbPassword')
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.connect_nas)
        self.remember = QCheckBox('Nhớ mật khẩu trên máy tính này')
        self.remember.setChecked(bool(self.profile.get('remember', False)))
        self.auto = QCheckBox('Tự kết nối khi mở MyNas')
        self.auto.setChecked(bool(self.profile.get('auto_connect', True)))
        self.user.editingFinished.connect(self.restore_password)
        self.host.lineEdit().editingFinished.connect(self.restore_password)
        self.mode.currentIndexChanged.connect(self.network_mode_changed)
        form.addRow('Địa chỉ NAS:', self.host)
        form.addRow('', hint('Tên nhanh: mynas → 100.114.53.95. Cả tên và IP sử dụng cùng kết nối VPN/SMB.'))
        form.addRow('Kết nối:', self.mode)
        form.addRow('Tài khoản SMB:', self.user)
        form.addRow('Mật khẩu SMB:', self.password)
        self.share_hint = QLineEdit(str(self.profile.get('share', '')))
        self.share_hint.setPlaceholderText('Để trống để tự chọn; không giới hạn danh sách chia sẻ')
        form.addRow('Chia sẻ ưu tiên:', self.share_hint)
        form.addRow('', self.remember)
        form.addRow('', self.auto)
        self.save_connection = QPushButton('Lưu kết nối')
        self.save_connection.setMaximumWidth(160)
        self.save_connection.setAutoDefault(False)
        self.save_connection.clicked.connect(self.save_current_profile)
        form.addRow('', self.save_connection)
        layout.addWidget(group)
        system = QGroupBox('MyNas Network · mạng riêng cấp Windows')
        system_layout = QVBoxLayout(system)
        self.system_status = QLabel('Đang kiểm tra thành phần mạng…')
        self.system_status.setWordWrap(True)
        system_layout.addWidget(self.system_status)
        self.system_peers = QComboBox()
        self.system_peers.addItem('Chọn thiết bị NAS trong VPN Windows', '')
        self.system_peers.activated.connect(self.select_system_peer)
        system_layout.addWidget(self.system_peers)
        system_actions = QHBoxLayout()
        self.system_install = QPushButton('Khôi phục thành phần mạng')
        self.system_install.clicked.connect(self.install_system)
        self.system_connect = QPushButton('Bật / đăng nhập VPN')
        self.system_connect.clicked.connect(self.toggle_system_vpn)
        self.system_refresh = QPushButton('Làm mới')
        self.system_refresh.clicked.connect(self.refresh_system)
        for control in (self.system_install, self.system_connect, self.system_refresh):
            control.setAutoDefault(False)
            system_actions.addWidget(control)
        system_actions.addStretch()
        system_layout.addLayout(system_actions)
        system_layout.addWidget(hint('MyNas tự quản lý dịch vụ mạng và adapter riêng, không cần cài Tailscale độc lập. VPN dùng chung cho ổ mạng, Pushd, đồng bộ và duyệt tệp.'))
        self.alias_status = hint('Đường dẫn Windows \\\\mynas tự thiết lập khi kết nối NAS. Có thể cần UAC lần đầu.')
        system_layout.addWidget(self.alias_status)
        layout.addWidget(system)
        tailnet = QGroupBox('Engine riêng · dự phòng chỉ trong MyNas')
        self.embedded_group = tailnet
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
        network_layout.addWidget(hint('Chế độ dự phòng chỉ truy cập trong MyNas; không cấp mạng cho ổ Windows.'))
        layout.addWidget(tailnet)
        tailnet.setVisible(self.mode.currentIndex() == 0)
        self.render_system_status()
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
        layout.addWidget(hint('Explorer dùng kết nối mạng của Windows. Tệp tin và Sao lưu trong MyNas dùng kết nối tích hợp.'))
        about = QGroupBox('Giới thiệu')
        about_layout = QVBoxLayout(about)
        about_layout.addWidget(QLabel('MyNas ' + backend.APP_VERSION))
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
            dialog.setWindowTitle('Thư viện và giấy phép · MyNas')
            dialog.setMinimumSize(400, 260)
            dialog.resize(900, 650)
            layout = QVBoxLayout(dialog)
            tabs = QTabWidget(dialog)
            tabs.setMinimumSize(0, 0)
            tabs.setObjectName('licenseTabs')
            dialog.tabs = tabs
            resources = (
                ('Thông tin', 'THIRD-PARTY-NOTICES.md',
                 'Chưa tìm thấy tệp thông tin giấy phép trong gói MyNas.'),
                ('Go và Tailscale', 'native-licenses.txt',
                 'Thông tin giấy phép Go/Tailscale được tạo khi đóng gói ứng dụng. '
                 'Tệp này không có trong bản mã nguồn hiện tại.'),
                ('Qt LGPL 3.0', 'licenses/LGPL-3.0.txt',
                 'Không tìm thấy văn bản giấy phép Qt LGPL 3.0 trong gói MyNas.'),
                ('Qt GPL 3.0', 'licenses/GPL-3.0.txt',
                 'Không tìm thấy văn bản giấy phép Qt GPL 3.0 trong gói MyNas.'),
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
                add_scroll_tab(tabs, page, title)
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

    def network_mode_changed(self, *_):
        if self._nas_vpn_pending is not None and self.mode.currentIndex() != 2:
            self._pending_link = None
            self.clear_pending_nas()
        self._auto_attempted = False
        self.password.clear()
        self.embedded_group.setVisible(self.mode.currentIndex() == 0)
        self.restore_password()
        self.start_selected_network()

    def start_selected_network(self):
        if self._closing:
            return
        if self.mode.currentIndex() == 0:
            self.start_engine()
        elif self.mode.currentIndex() == 2:
            self.refresh_system()
        else:
            self.restore_password()
            self.maybe_auto_connect()

    def render_system_status(self):
        data = self._system_state
        state = data.get('state', 'Unknown')
        messages = {'Missing':'Chưa cài thành phần VPN Windows',
            'Conflict':'Tailscale cũ đang chạy. Bấm Bật / đăng nhập VPN để chuyển sang MyNas Network.',
            'Unknown':'Đang kiểm tra thành phần mạng…',
            'Unavailable':'Không truy cập được dịch vụ VPN Windows. Kiểm tra dịch vụ hoặc khởi động lại máy.',
            'Stopped':'VPN Windows đang tắt', 'NeedsLogin':'VPN Windows cần đăng nhập',
            'NeedsMachineAuth':'Thiết bị đang chờ phê duyệt trong tài khoản Tailscale',
            'Starting':'VPN Windows đang kết nối…', 'NoState':'VPN Windows đang chuẩn bị',
            'Running':'MyNas Network đã kết nối'}
        message = messages.get(state, 'Chưa xác định được trạng thái VPN Windows')
        if state == 'Running':
            message += '  ·  ' + (', '.join(data.get('ips', [])) or 'Đang lấy IP')
        self.system_status.setText(message)
        if state != 'Running':
            self._windows_alias_authenticated = False
            self.alias_status.setText('Đường dẫn mynas sẵn sàng sau khi VPN và NAS kết nối.')
        busy = self._vpn_busy or self._nas_connecting
        self.system_install.setVisible(state == 'Missing')
        self.system_install.setEnabled(not busy and state == 'Missing')
        stopping = state in ('Running','Starting','NeedsMachineAuth') or self._nas_vpn_pending is not None
        self.system_connect.setText('Đang xử lý…' if busy else 'Ngắt VPN' if state == 'Running' else 'Hủy kết nối VPN' if stopping else 'Bật / đăng nhập VPN')
        self.system_connect.setEnabled(not busy and state != 'Unknown' and (stopping or not self.connected))
        self.system_refresh.setEnabled(not busy and self._vpn_job is None)
        options = [('Chọn thiết bị NAS trong VPN Windows', '')]
        for peer in sorted(data.get('peers', []), key=lambda x: x.get('name','').casefold()):
            ip = peer.get('ip','')
            if not vpn.is_tailnet_ip(ip):
                continue
            suffix = ' · Online' if peer.get('online') else ' · Offline'
            label = backend.display_host(ip) if ip == backend.NAS_ALIAS_IP else peer.get('name', ip)
            options.append((f"{label} · {ip}{suffix}", ip))
        existing = [(self.system_peers.itemText(i),self.system_peers.itemData(i)) for i in range(self.system_peers.count())]
        # Polling must not close or reset a dropdown the user is interacting with.
        if options != existing and not self.system_peers.view().isVisible():
            current = self.system_peers.currentData()
            blocked = self.system_peers.blockSignals(True)
            try:
                self.system_peers.clear()
                for caption, ip in options:
                    self.system_peers.addItem(caption, ip)
                index = self.system_peers.findData(current)
                if index >= 0:
                    self.system_peers.setCurrentIndex(index)
            finally:
                self.system_peers.blockSignals(blocked)
        self.system_peers.setEnabled(state == 'Running' and self.system_peers.count() > 1)

    def apply_system_state(self, state):
        if self._vpn_busy:
            return
        previous = self._system_scope
        self._system_state = dict(state or {})
        # Do not retain authentication links after use.
        self._system_state.pop('url', None)
        self._system_scope = self._system_state.get('scope', '') if self._system_state.get('state') == 'Running' else ''
        if self.mode.currentIndex() == 2 and previous != self._system_scope:
            had_password = bool(self.password.text())
            self.password.clear()
            self._auto_attempted = False
            self.restore_password()
            if had_password and self._system_scope and not self.password.text():
                self.notify('VPN đã đổi danh tính. Nhập lại mật khẩu SMB để kết nối an toàn.')
        self.render_system_status()
        # Windows VPN can stop or change identity outside MyNas. Do not keep
        # a stale connected session or silently start a VPN the user stopped.
        current_state = self._system_state.get('state')
        invalid_route = bool(self.connected and self._active_system_scope and (
            current_state in ('Stopped','Missing','Conflict','NeedsLogin','NeedsMachineAuth') or
            (current_state == 'Running' and (self._system_scope != self._active_system_scope or
             not any(peer.get('ip') == self.active_host for peer in self._system_state.get('peers', []))))))
        if invalid_route:
            if not self._system_route_lost:
                self._system_route_lost = True
                self.summary.setText('VPN mất kết nối · NAS cần kết nối lại')
                self.notify('VPN Windows đã ngắt hoặc đổi danh tính. MyNas sẽ đóng phiên NAS an toàn.')
            if not self._nas_connecting and not self.files.has_active_jobs() and not self.backup.has_active_jobs() and not self.control_center.busy:
                self.disconnect_nas(after=lambda: self.notify('Phiên NAS đã ngắt do VPN thay đổi. Bấm Kết nối NAS để kết nối lại.'))
            return
        if self._system_route_lost and self.connected and not self._nas_connecting:
            self._system_route_lost = False
            self.summary.setText(backend.display_host(self.active_host) + ' · SMB Windows')
        if self._nas_vpn_pending is not None:
            self.resume_pending_nas()
        elif self.mode.currentIndex() == 2:
            self.maybe_auto_connect()

    def refresh_system(self):
        if self._closing or self._vpn_busy or self._vpn_job is not None:
            return
        self._vpn_job = self.run_job(vpn.status, self.apply_system_state,
            lambda _: self.apply_system_state({'state':'Unavailable','scope':'','peers':[],'ips':[]}))
        if self._vpn_job:
            self._vpn_job.finished.connect(self.finish_system_poll)

    def finish_system_poll(self):
        self._vpn_job = None
        self.render_system_status()

    def vpn_action(self, work, completed, failed=None, allow_connected=False):
        if self._closing or self._vpn_busy:
            return
        if (self.connected and not allow_connected) or self._nas_connecting or self.files.has_active_jobs() or self.backup.has_active_jobs() or getattr(getattr(self,'control_center',None),'busy',False):
            self.notify('Ngắt phiên NAS và chờ tác vụ kết thúc trước khi đổi VPN Windows.')
            return
        self._vpn_busy = True
        self.render_system_status()
        def done(result):
            self._vpn_busy = False
            self.apply_system_state(result)
            completed(result)
        def fail(message):
            self._vpn_busy = False
            self.render_system_status()
            if failed:
                failed(message)
            else:
                self.notify(message)
            self.refresh_system()
        if self.run_job(work, done, fail) is None:
            self._vpn_busy = False
            self.render_system_status()

    def install_system(self):
        if self._system_state.get('state') != 'Missing':
            self.refresh_system()
            return
        if QMessageBox.question(self, 'Cài VPN Windows',
            'MyNas sẽ cài thành phần mạng riêng đã nhúng trong EXE và yêu cầu quyền quản trị Windows. Tiếp tục?') != QMessageBox.StandardButton.Yes:
            return
        self.notify('Đang kiểm tra bộ cài MyNas Network. Xác nhận UAC khi Windows yêu cầu.')
        self.vpn_action(vpn.install, lambda result: self.notify(
            'Đã cài thành phần mạng. Khởi động lại Windows nếu được yêu cầu.' if result.get('restart_required')
            else 'Đã cài thành phần mạng. Bấm Bật / đăng nhập VPN.'))

    def toggle_system_vpn(self):
        if self._vpn_busy or self._nas_connecting:
            return
        if self._system_state.get('state') in ('Running','Starting','NeedsMachineAuth') or self._nas_vpn_pending is not None:
            self.disconnect_system()
        else:
            self.connect_system()

    def connect_system(self):
        if self.connected or self._vpn_busy or self._nas_connecting:
            return
        self.mode.setCurrentIndex(2)
        if not self.host.currentText().strip():
            self.host.setEditText(backend.NAS_ALIAS)
        else:
            try:
                if not vpn.is_tailnet_ip(backend.valid_host(self.host.currentText().strip())):
                    self.host.setEditText(backend.NAS_ALIAS)
                    self.password.clear()
            except ValueError:
                pass
        self._manual_nas_cancelled = False
        if self.tabs.currentIndex() != 2:
            self._pending_link = None
        # Both connect buttons use the same VPN -> SMB workflow.
        self.connect_nas()

    def disconnect_system(self):
        if self._vpn_busy or self._nas_connecting:
            return
        if self.files.has_active_jobs() or self.backup.has_active_jobs() or self.control_center.busy:
            self.notify('Dừng tác vụ đang chạy trước khi ngắt VPN.')
            return
        if QMessageBox.question(self, 'Ngắt VPN Windows',
            'Thao tác này ngắt MyNas Network trên toàn Windows, bao gồm các ổ mạng đang dùng. Tiếp tục?') != QMessageBox.StandardButton.Yes:
            return
        self._manual_nas_cancelled = True
        self._pending_link = None
        self.clear_pending_nas()
        if self.connected and self._active_system_scope:
            # Remote SMB cannot stay connected after its underlying VPN stops.
            self.disconnect_nas(after=self.disconnect_owned_vpn)
        else:
            self.vpn_action(vpn.disconnect, lambda _: self.notify('Đã ngắt VPN Windows.'), allow_connected=True)

    def select_system_peer(self, index):
        address = self.system_peers.itemData(index)
        if address:
            self.mode.setCurrentIndex(2)
            if address == backend.NAS_ALIAS_IP:
                for entry in (backend.NAS_ALIAS, backend.NAS_ALIAS_IP):
                    if self.host.findText(entry) < 0:
                        self.host.addItem(entry)
            self.host.setEditText(backend.display_host(address))
            self.restore_password()

    def start_engine(self):
        if self.engine_started or self._embedded_starting:
            return
        self._embedded_starting = True
        self.run_job(self.client.start, self.engine_ready, self.engine_failed)

    def engine_ready(self, state):
        self._embedded_starting = False
        self.engine_started = True
        self.apply_state(state)
        self.restore_password()
        self.maybe_auto_connect()

    def engine_failed(self, text):
        self._embedded_starting = False
        self.engine_started = False
        self.login_button.setEnabled(True)
        self.discover_button.setEnabled(False)
        self.logout_button.setEnabled(False)
        self.network_status.setText('Engine riêng chưa khởi động được. Thử đăng nhập lại hoặc chọn VPN Windows.')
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
        if self._manual_nas_cancelled or self._nas_connecting or self._nas_vpn_pending is not None or self._auto_attempted or self.connected or not self.auto.isChecked() or not self.profile.get('auto_connect', True):
            return
        if not self.host.currentText().strip():
            return
        if (self._real_client and self.mode.currentIndex() == 2 and
                self._system_state.get('state') == 'Stopped' and not self._vpn_busy and
                self.profile.get('host') and self.profile.get('network_scope') and self.profile.get('remember')):
            # A saved automatic connection can start our own stopped VPN.
            # Do not automatically switch another VPN or repeat a failed login.
            self._auto_attempted = True
            self.connect_nas()
            return
        if not self.password.text():
            return
        if self.mode.currentIndex() == 0 and self.network_status.text() != 'Đã kết nối Tailscale':
            return
        if self.mode.currentIndex() == 0 and self.profile.get('network_scope') != self._network_scope:
            return
        if self.mode.currentIndex() == 2 and (not self._system_scope or self.profile.get('network_scope') != self._system_scope or self._vpn_busy):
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
                    self.notify('Hoàn tất đăng nhập trong trình duyệt rồi quay lại MyNas.')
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
                if ip == backend.NAS_ALIAS_IP:
                    self.host.addItem(backend.NAS_ALIAS)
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
            self.host.setEditText(backend.display_host(address))
            self.mode.setCurrentIndex(0)
            self.restore_password()

    def restore_password(self):
        if not self.remember.isChecked() or not self.host.currentText().strip():
            return
        scope = self._network_scope if self.mode.currentIndex() == 0 else self._system_scope if self.mode.currentIndex() == 2 else 'lan'
        if self.mode.currentIndex() != 1 and (not scope or self.profile.get('network_scope') != scope):
            self.password.clear()
            return
        try:
            self.vault.scope = scope
            password = self.vault.load(backend.valid_host(self.host.currentText().strip()), self.user.text().strip())
            self.password.setText(password)
        except Exception as error:
            self.notify(str(error))

    def current_profile(self):
        return {'host': backend.valid_host(self.host.currentText().strip()), 'user': self.user.text().strip(),
            'remote': self.mode.currentIndex() != 1, 'remember': self.remember.isChecked(),
            'connection_mode': ('embedded','lan','system')[self.mode.currentIndex()],
            'auto_connect': self.auto.isChecked(), 'share': self.share_hint.text().strip(),
            'network_scope': self._network_scope if self.mode.currentIndex() == 0 else self._system_scope if self.mode.currentIndex() == 2 else 'lan'}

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

    def clear_pending_nas(self):
        self._nas_vpn_pending = None
        self._auto_attempted = True
        if not self.connected and not self._nas_connecting:
            self.connect_button.setText('Kết nối NAS')
            self.connect_button.setEnabled(True)
        self.render_system_status()

    def resume_pending_nas(self):
        if self._nas_vpn_pending is None or self._vpn_busy:
            return
        import time
        target, deadline = self._nas_vpn_pending
        try:
            selected_host = backend.valid_host(self.host.currentText().strip())
        except ValueError:
            selected_host = ''
        if (self.mode.currentIndex() != 2 or
                target != (selected_host, self.user.text().strip(), self.share_hint.text().strip())):
            self._pending_link = None
            self.clear_pending_nas()
            self.notify('Đã đổi cấu hình. Bấm Kết nối NAS để dùng cấu hình mới.')
            return
        if time.monotonic() >= deadline:
            self._pending_link = None
            self.clear_pending_nas()
            self.notify('Chưa hoàn tất VPN. Bấm Kết nối NAS để thử lại.')
            return
        if self._system_state.get('state') != 'Running' or not self._system_scope:
            return
        if not any(p.get('ip') == target[0] for p in self._system_state.get('peers', [])):
            return
        self.clear_pending_nas()
        # Never reuse a password from a different VPN identity.
        if not self.password.text():
            self.restore_password()
        if not self.password.text():
            self.notify('VPN đã kết nối. Vào Kết nối, nhập mật khẩu SMB để kết nối NAS.')
            return
        self.connect_nas()

    def start_nas_vpn(self, profile):
        import time
        if self._vpn_busy or self._nas_vpn_pending is not None:
            return
        if self.control_center.busy or self.files.has_active_jobs() or self.backup.has_active_jobs():
            self.notify('Chờ tác vụ hiện tại hoàn tất trước khi bật VPN.')
            return
        state = self._system_state.get('state')
        switch = state == 'Conflict'
        if switch and QMessageBox.question(self, 'Chuyển sang MyNas Network',
                'Tạm dừng Tailscale cũ để bật mạng riêng MyNas? Kết nối mạng đang dùng có thể bị gián đoạn.') != QMessageBox.StandardButton.Yes:
            return
        if state == 'Missing' and QMessageBox.question(self, 'Khôi phục MyNas Network',
                'Cài lại thành phần mạng đã nhúng trong MyNas? Windows có thể yêu cầu UAC.') != QMessageBox.StandardButton.Yes:
            return
        self._nas_vpn_pending = ((profile['host'], profile['user'], profile['share']), time.monotonic()+180)
        self.render_system_status()
        self.connect_button.setEnabled(False)
        self.connect_button.setText('Đang bật VPN…')
        self.notify('MyNas đang chuẩn bị VPN và kết nối NAS.')
        def work():
            if state == 'Missing':
                vpn.install()
            return vpn.connect(allow_switch=switch)
        def completed(result):
            # apply_system_state may already have resumed SMB on success.
            if self._nas_vpn_pending is None:
                return
            self.connect_button.setText('Hủy kết nối')
            self.connect_button.setEnabled(True)
            url = vpn.login_url(result.get('url',''))
            if url:
                webbrowser.open(url)
                self.notify('Đăng nhập trong trình duyệt. MyNas tự kết nối NAS sau khi xác thực.')
            else:
                self.notify('Đang chờ VPN và thiết bị NAS sẵn sàng.')
        def failed(message):
            self._pending_link = None
            self.clear_pending_nas()
            self.notify('Chưa bật được MyNas Network: '+message)
        self.vpn_action(work, completed, failed)

    def toggle_connection(self):
        if self._vpn_busy or self._nas_connecting:
            return
        if self._nas_vpn_pending is not None:
            self._manual_nas_cancelled = True
            self._pending_link = None
            self.clear_pending_nas()
            self.notify('Đã hủy yêu cầu kết nối NAS.')
            return
        if self.connected:
            if self.files.has_active_jobs() or self.backup.has_active_jobs() or self.control_center.busy:
                self.notify('Chờ tác vụ đang chạy hoàn tất trước khi ngắt kết nối.')
                return
            # Disconnect NAS only; the VPN has its own disconnect button.
            self.disconnect_nas()
        else:
            self._manual_nas_cancelled = False
            if self.tabs.currentIndex() != 2:
                self._pending_link = None
            self.connect_nas()

    def disconnect_owned_vpn(self):
        self.connect_button.setEnabled(False)
        self.connect_button.setText('Đang ngắt VPN…')
        def finished(_):
            self.clear_pending_nas()
            self.notify('Đã ngắt NAS và VPN MyNas.')
        def failed(message):
            self.clear_pending_nas()
            self.notify('Đã ngắt NAS; chưa ngắt được VPN MyNas: '+message)
        self.vpn_action(vpn.disconnect, finished, failed)

    def has_active_jobs(self):
        return bool(self.jobs) or self.files.has_active_jobs() or self.backup.has_active_jobs()

    def connect_nas(self):
        if self._vpn_busy or self._nas_connecting or self._nas_vpn_pending is not None or self.connected:
            return
        if self.files.has_active_jobs() or self.backup.has_active_jobs():
            self.notify('Chờ tác vụ hiện tại kết thúc trước khi đổi kết nối.')
            return
        self._manual_nas_cancelled = False
        self._auto_attempted = True
        if self.mode.currentIndex() == 2 and not self.host.currentText().strip():
            self.host.setEditText(backend.NAS_ALIAS)
        try:
            profile = self.current_profile()
        except ValueError as error:
            self.notify('Kiểm tra thiết lập tại trang Kết nối: ' + str(error))
            return
        if profile['connection_mode'] == 'system':
            if not vpn.is_tailnet_ip(profile['host']):
                self.notify('Vào Kết nối và chọn địa chỉ VPN của NAS.')
                return
            if not profile['network_scope'] or self._system_state.get('state') != 'Running':
                self.start_nas_vpn(profile)
                return
        if not profile['user']:
            self.notify('VPN có thể đã sẵn sàng. Nhập tài khoản SMB tại trang Kết nối để kết nối NAS.')
            return
        if profile['connection_mode'] == 'lan' and vpn.is_tailnet_ip(profile['host']):
            self.notify('Chọn chế độ VPN Windows hoặc engine riêng cho IP Tailscale.')
            return
        if not self.password.text() and self.mode.currentIndex() == 2:
            self.restore_password()
            if not self.password.text():
                self.notify('Vào Kết nối, nhập mật khẩu SMB để hoàn tất kết nối NAS.')
                return
        password = self.password.text()
        self._nas_connecting = True
        self.connect_button.setEnabled(False)
        self.connect_button.setText('Đang kết nối…')
        self.notify('Đang kết nối NAS…')
        self.render_system_status()
        def work():
            if profile['connection_mode'] == 'system':
                vpn.require_peer(profile['host'], profile['network_scope'])
            params = {'host': profile['host'], 'user': profile['user'],
                'password': password, 'domain': '', 'remote': profile['connection_mode'] == 'embedded'}
            if isinstance(self.client, RoutedClient):
                params['system_scope'] = profile['network_scope'] if profile['connection_mode'] == 'system' else ''
                params['share_hint'] = profile.get('share','')
            return self.client.call('connect', params, timeout=25)
        def success(result):
            self._nas_connecting = False
            self.connected = True
            self._system_route_lost = False
            self.render_system_status()
            self.notify('Đã kết nối NAS.')
            if 'alias_ready' in result:
                self._windows_alias_authenticated = bool(result['alias_ready'])
                self.alias_status.setText('Đường dẫn Windows: ' + (chr(92)*2+'mynas · Sẵn sàng' if result['alias_ready'] else 'Dùng IP dự phòng; tên mynas chưa sẵn sàng.'))
                if not result['alias_ready']:
                    self.notify(result.get('alias_warning') or 'Chưa thiết lập được tên mynas trong Windows; kết nối IP vẫn hoạt động.')
            self.active_host, self.active_remote = profile['host'], profile['connection_mode'] == 'embedded'
            self._active_system_scope = profile['network_scope'] if profile['connection_mode'] == 'system' else ''
            self.connect_button.setText('Ngắt kết nối')
            self.connect_button.setEnabled(True)
            label = backend.display_host(profile['host'])
            if label != profile['host']:
                label += ' · ' + profile['host']
            self.summary.setText(label + (' · SMB Windows' if result.get('route') == 'windows-smb' else ''))
            try:
                self.persist_profile(profile, password)
            except Exception as error:
                self.notify(str(error))
            if not profile['remember']:
                self.password.clear()
            preferred = self.backup.preferred_share(profile['host']) or profile.get('share', '')
            open_requested_share = bool(self._pending_link and self._pending_link[0] == profile['host'])
            if open_requested_share:
                preferred = self._pending_link[1]
            self._pending_link = None
            self.files.set_connection(profile['host'], result.get('shares', []), preferred_share=preferred)
            self.control_center.nas_connected()
            if result.get('share_warning'):
                self.notify(result['share_warning'])
            self.control_center.refresh()
            self.background_changed.emit()
            # Only an explicit, still-current deep link may navigate. Do not
            # steal another page if the user moved there while connecting.
            if open_requested_share and self.tabs.currentIndex() == 2:
                self.tabs.setCurrentIndex(0)
        def failure(text):
            self._pending_link = None
            self._nas_connecting = False
            self.connected = False
            self.render_system_status()
            self.connect_button.setText('Kết nối NAS')
            self.connect_button.setEnabled(True)
            self.summary.setText('Chưa kết nối NAS')
            self.files.disconnect_view()
            self.backup.disconnect_view()
            self.control_center.refresh()
            self.background_changed.emit()
            self.notify('Kết nối NAS thất bại: ' + text)
            self.notice_timer.stop()
        self.run_job(work, success, failure)

    def share_changed(self, share):
        self.backup.set_connection(self.active_host, share, self.active_remote)
        self.profile['share'] = share
        self.share_hint.setText(share)
        try:
            save_profile(backend.install_dir(), self.profile)
        except OSError:
            self.notify('Chưa lưu được chia sẻ vừa chọn. Kiểm tra dung lượng ổ Windows.')

    def disconnect_nas(self, after=None):
        if self.files.has_active_jobs() or self.backup.has_active_jobs() or self.control_center.busy:
            self.notify('Dừng sao chép hoặc sao lưu trước khi ngắt kết nối.')
            return
        self._manual_nas_cancelled = True
        self._pending_link = None
        self._auto_attempted = True
        self._nas_connecting = True
        self.render_system_status()
        self.connect_button.setEnabled(False)
        def done(_):
            self._nas_connecting = False
            self.connected = False
            self.connect_button.setEnabled(True)
            self.connect_button.setText('Kết nối NAS')
            self.summary.setText('Chưa kết nối NAS')
            self.files.disconnect_view()
            self.backup.disconnect_view()
            self.active_host = ''
            self.active_remote = False
            self._active_system_scope = ''
            self._system_route_lost = False
            self._windows_alias_authenticated = False
            self.render_system_status()
            self.control_center.refresh()
            self.background_changed.emit()
            if after:
                after()
        def failed(text):
            self._nas_connecting = False
            self.render_system_status()
            self.connect_button.setEnabled(True)
            self.notify(text)
        self.run_job(lambda: self.client.call('disconnect', timeout=15), done, failed)

    def logout(self):
        if self.has_active_jobs():
            self.notify('Chờ hoặc dừng các tác vụ trước khi đăng xuất Tailscale.')
            return
        if QMessageBox.question(self, 'Đăng xuất Tailscale', 'Ngắt kết nối từ xa của MyNas trên máy này?') != QMessageBox.StandardButton.Yes:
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
        if self.connected:
            if self.active_host != host:
                self.notify('Đang kết nối NAS khác. Ngắt phiên hiện tại trước khi mở liên kết này.')
                return
            if share not in self.files.shares:
                self.notify('Không tìm thấy chia sẻ được yêu cầu trên NAS.')
                return
            self.files.open_share(share)
            self.tabs.setCurrentIndex(0)
        else:
            self._pending_link = (host, share)
            self.host.setEditText(backend.display_host(host))
            self.mode.setCurrentIndex(2 if vpn.is_tailnet_ip(host) and self._real_client else 0 if vpn.is_tailnet_ip(host) else 1)
            self.restore_password()
            self.tabs.setCurrentIndex(2)
            if self.password.text():
                self.connect_nas()
            else:
                self.notify('Nhập mật khẩu SMB để mở thư mục trong MyNas.')

    def open_explorer(self):
        try:
            host = backend.valid_host(self.active_host or self.host.currentText().strip())
        except ValueError as error:
            self.notify(str(error)); return
        scope = self._active_system_scope or self._system_scope
        alias_authenticated = self._windows_alias_authenticated
        def probe():
            if vpn.is_tailnet_ip(host):
                vpn.require_peer(host, scope)
            with socket.create_connection((host, 445), timeout=3):
                pass
            return backend.NAS_ALIAS if alias_authenticated and host == backend.NAS_ALIAS_IP and vpn.windows_alias_ready() else host
        def opened(address):
            os.startfile('\\\\' + address, 'explore')
        self.run_job(probe, opened, lambda _: self.notify(
            'Windows chưa có đường tới NAS. Bật VPN Windows và kiểm tra địa chỉ NAS.'))

    def open_legacy_transfer(self):
        from transfer_ui import TransferDialog
        if not hasattr(self, '_legacy_transfer') or not self._legacy_transfer.isVisible():
            self._legacy_transfer = TransferDialog(self, backend.load_hosts())
        self._legacy_transfer.show()

    def background_required(self):
        method = getattr(self.backup, 'background_required', None)
        return bool(method and method()) or self.control_center.background_required()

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
        self.vpn_poll.stop()
        self.control_center.shutdown()
        self.files.shutdown_previews()
        self.client.close()
