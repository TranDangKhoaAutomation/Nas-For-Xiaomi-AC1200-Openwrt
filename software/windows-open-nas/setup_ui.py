"""Windows-style Qt settings. Let the platform draw controls and colours."""
import json
import sys

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSizePolicy, QStyle, QStyleFactory, QTabWidget, QVBoxLayout,
    QWidget, QProgressBar,
)

from window_bounds import add_scroll_tab, install_window_bounds_guard


def application(icon):
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
        if sys.platform == 'win32':
            available = QStyleFactory.keys()
            for style in ('windows11', 'windowsvista', 'Windows'):
                if style in available:
                    app.setStyle(style)
                    break
    app.setApplicationName('MyNas')
    app.setOrganizationName('Trần Đăng Khoa')
    app.setWindowIcon(QIcon(str(icon)))
    install_window_bounds_guard(app)
    return app


def hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label


def show_error(text, icon):
    application(icon)
    QMessageBox.warning(None, 'MyNas', text)


def ensure_network_component():
    """Install the mandatory dependency before the dashboard or update handoff."""
    import system_network as vpn
    if vpn.dependency_ready():
        return
    class InstallWorker(QThread):
        phase = Signal(str)
        completed = Signal(object)
        failed = Signal(str)
        def run(self):
            try:
                self.completed.emit(vpn.install(progress=self.phase.emit))
            except Exception as error:
                self.failed.emit(str(error))
    class Bootstrap(QDialog):
        def reject(self):
            if not worker.isRunning():
                super().reject()
        def closeEvent(self, event):
            if worker.isRunning():
                event.ignore()
            else:
                super().closeEvent(event)
    dialog = Bootstrap()
    dialog.setWindowTitle('MyNas · Cài đặt')
    dialog.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
    dialog.setMinimumSize(420, 260)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(14)
    title = QLabel('Đang chuẩn bị MyNas')
    font = title.font(); font.setPointSize(19); font.setBold(True); title.setFont(font)
    layout.addWidget(title)
    layout.addWidget(hint('MyNas cài đồng thời dịch vụ VPN và driver mạng riêng có sẵn trong bộ cài. Không cần tải hay cài ứng dụng Tailscale khác. Xác nhận quyền quản trị khi Windows yêu cầu.'))
    message = QLabel('Đang kiểm tra các thành phần bắt buộc…')
    message.setWordWrap(True)
    layout.addWidget(message)
    bar = QProgressBar()
    bar.setRange(0, 0)
    layout.addWidget(bar)
    buttons = QDialogButtonBox()
    retry = buttons.addButton('Thử lại', QDialogButtonBox.ButtonRole.ActionRole)
    cancel = buttons.addButton('Thoát cài đặt', QDialogButtonBox.ButtonRole.RejectRole)
    retry.setEnabled(False); cancel.setEnabled(False)
    layout.addWidget(buttons)
    worker = InstallWorker(dialog)
    result = {}
    def start():
        retry.setEnabled(False); cancel.setEnabled(False)
        bar.setRange(0, 0)
        message.setText('Đang chuẩn bị thành phần mạng…')
        worker.start()
    def completed(state):
        result.update(state)
    def failed(error):
        result['error'] = error
    def finished():
        if result.get('error'):
            message.setText(result.pop('error'))
            bar.setRange(0, 100); bar.setValue(0)
            retry.setEnabled(True); cancel.setEnabled(True)
        elif result.get('restart_required'):
            message.setText('Windows yêu cầu khởi động lại để hoàn tất cài thành phần mạng. Hãy khởi động lại rồi mở MyNas.')
            bar.setRange(0, 100); bar.setValue(100)
            cancel.setEnabled(True)
        else:
            bar.setRange(0, 100); bar.setValue(100)
            dialog.accept()
    worker.phase.connect(message.setText)
    worker.completed.connect(completed)
    worker.failed.connect(failed)
    worker.finished.connect(finished)
    retry.clicked.connect(start)
    cancel.clicked.connect(dialog.reject)
    QTimer.singleShot(0, start)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        raise RuntimeError('Cài đặt MyNas chưa hoàn tất. Thành phần mạng phải sẵn sàng trước khi mở ứng dụng.')


def create_setup(install, install_dir, valid_host, asset, startup_enabled, on_saved=None):
    application(asset('mynas.ico'))
    window = QDialog()
    window.setWindowTitle('MyNas · Cài đặt')
    window.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
    window.setMinimumSize(420, 280)
    window.resize(600, 390)
    layout = QVBoxLayout(window)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)

    header = QHBoxLayout()
    logo = QLabel()
    logo.setPixmap(QPixmap(str(asset('github-avatar.png'))).scaled(
        36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    logo.setAccessibleName('Logo Trần Đăng Khoa')
    header.addWidget(logo)
    title = QLabel('MyNas')
    font = QFont(title.font())
    font.setPointSize(17)
    font.setWeight(QFont.Weight.DemiBold)
    title.setFont(font)
    header.addWidget(title)
    header.addStretch()
    layout.addLayout(header)

    tabs = QTabWidget()
    tabs.setObjectName('settingsTabs')
    tabs.setMinimumSize(0, 0)
    layout.addWidget(tabs, 1)
    connection = QWidget()
    connect_layout = QVBoxLayout(connection)
    connect_layout.setContentsMargins(16, 18, 16, 16)
    connect_layout.setSpacing(12)
    group = QGroupBox('Router NAS')
    form = QFormLayout(group)
    form.setContentsMargins(14, 16, 14, 14)
    form.setVerticalSpacing(10)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
    address = QLineEdit()
    address.setObjectName('hosts')
    address.setAccessibleName('Địa chỉ IP router được phép')
    address.setPlaceholderText('IP LAN hoặc Tailscale')
    address.setClearButtonEnabled(True)
    try:
        saved = json.loads((install_dir() / 'allowed-hosts.json').read_text(encoding='utf-8'))
        address.setText(', '.join(valid_host(host) for host in saved))
    except (OSError, ValueError, TypeError):
        pass
    form.addRow('Địa chỉ IP:', address)
    form.addRow('', hint('Nhiều địa chỉ cách nhau bằng dấu phẩy.'))
    connect_layout.addWidget(group)
    connect_layout.addWidget(hint('Lưu địa chỉ một lần, sau đó dùng nút Mở thư mục NAS trên giao diện router.'))
    connect_layout.addStretch()
    add_scroll_tab(tabs, connection, 'Kết nối')

    general = QWidget()
    general_layout = QVBoxLayout(general)
    general_layout.setContentsMargins(16, 18, 16, 16)
    general_layout.setSpacing(16)
    startup_group = QGroupBox('Khởi động')
    startup_layout = QVBoxLayout(startup_group)
    startup_layout.setContentsMargins(14, 16, 14, 14)
    startup = QCheckBox('Khởi động cùng Windows')
    startup.setObjectName('startup')
    startup.setChecked(startup_enabled())
    startup.setAccessibleName('Khởi động cùng Windows')
    startup_layout.addWidget(startup)
    startup_layout.addWidget(hint('Chạy ở khay hệ thống khi đăng nhập Windows.'))
    general_layout.addWidget(startup_group)
    tools = QGroupBox('Công cụ')
    tools_layout = QVBoxLayout(tools)
    tools_layout.setContentsMargins(14, 16, 14, 14)
    transfer = QPushButton('Sao chép và giám sát NAS…')
    transfer.setObjectName('transfer')
    transfer.setAutoDefault(False)
    def open_transfer():
        from transfer_ui import TransferDialog
        hosts = [h.strip() for h in address.text().split(',') if h.strip()]
        TransferDialog(window, hosts).exec()
    transfer.clicked.connect(open_transfer)
    tools_layout.addWidget(transfer, 0, Qt.AlignmentFlag.AlignLeft)
    general_layout.addWidget(tools)
    general_layout.addStretch()
    add_scroll_tab(tabs, general, 'Chung')

    about = QWidget()
    about_layout = QVBoxLayout(about)
    about_layout.setContentsMargins(20, 20, 20, 20)
    from open_nas import APP_VERSION
    version = QLabel('MyNas ' + APP_VERSION)
    version_font = QFont(version.font())
    version_font.setPointSize(14)
    version_font.setWeight(QFont.Weight.DemiBold)
    version.setFont(version_font)
    about_layout.addWidget(version)
    about_layout.addWidget(QLabel('© Trần Đăng Khoa.'))
    about_layout.addWidget(hint('Mở thư mục NAS từ router và quản lý tác vụ sao chép trên Windows.'))
    about_layout.addStretch()
    add_scroll_tab(tabs, about, 'Giới thiệu')

    status = QHBoxLayout()
    status_icon = QLabel()
    status_icon.hide()
    notice = QLabel()
    notice.setObjectName('notice')
    notice.setWordWrap(True)
    notice.setAccessibleName('Trạng thái thiết lập')
    notice.hide()
    status.addWidget(status_icon, 0, Qt.AlignmentFlag.AlignTop)
    status.addWidget(notice, 1)
    layout.addLayout(status)

    buttons = QDialogButtonBox()
    help_button = buttons.addButton('Trợ giúp', QDialogButtonBox.ButtonRole.HelpRole)
    close = buttons.addButton('Đóng', QDialogButtonBox.ButtonRole.RejectRole)
    primary = buttons.addButton('Lưu thiết lập', QDialogButtonBox.ButtonRole.AcceptRole)
    primary.setObjectName('primary')
    help_button.setAutoDefault(False)
    close.setAutoDefault(False)
    primary.setAutoDefault(True)
    primary.setDefault(True)
    close.clicked.connect(window.reject)
    help_button.clicked.connect(lambda: QMessageBox.information(window, 'MyNas · Trợ giúp',
        'Kết nối: lấy IP trong trang Hướng dẫn kết nối của router.\n\n'
        'Chung: chọn chạy ở khay hệ thống hoặc mở công cụ sao chép.\n\n'
        'Khi truy cập từ xa, Tailscale cần đang kết nối.'))
    layout.addWidget(buttons)

    def notify(text, failed=False):
        notice.setText(text)
        notice.setProperty('error', failed)
        notice.show()
        standard = QStyle.StandardPixmap.SP_MessageBoxWarning if failed else QStyle.StandardPixmap.SP_DialogApplyButton
        status_icon.setPixmap(window.style().standardIcon(standard).pixmap(18, 18))
        status_icon.show()

    def submit():
        try:
            install([host.strip() for host in address.text().split(',') if host.strip()], startup.isChecked())
        except Exception as exc:
            notify(str(exc), True)
            tabs.setCurrentWidget(connection)
            address.setFocus()
            return
        notify('Đã lưu thiết lập.')
        if on_saved:
            on_saved()
    primary.clicked.connect(submit)
    address.setFocus()
    return window


def run_setup(install, install_dir, valid_host, asset, startup_enabled=lambda: False):
    window = create_setup(install, install_dir, valid_host, asset, startup_enabled)
    window.exec()
