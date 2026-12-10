"""Transfer centre for the MyNas Windows launcher."""
import os
from pathlib import Path
import subprocess
import threading
import time
from datetime import datetime
from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QFileDialog, QMessageBox, QPlainTextEdit,
    QDialogButtonBox, QFormLayout, QGroupBox, QScrollArea, QTabWidget,
    QToolButton, QWidget)
from safe_backup import backup_args, existing_robocopy, NasHealth, overloaded, NO_WINDOW, source_disk_number, source_disk_error

def logs_dir():
    return Path(os.environ['LOCALAPPDATA']) / 'NAS-Backup'

def friendly_error(error):
    translations = {
        'Use 1, 2 or 4 threads': 'Chọn 1, 2 hoặc 4 luồng.',
        'Select a local source and an SMB UNC destination': 'Chọn thư mục trên Windows và nhập đường dẫn NAS dạng \\\\IP\\Chia-se.',
        'Source must be absolute': 'Chọn đầy đủ đường dẫn thư mục nguồn.',
        'Tailscale unavailable': 'Chưa kết nối được Tailscale. Kiểm tra Tailscale trên Windows.',
        'NAS is not an online Tailscale peer': 'Chưa thấy NAS trực tuyến trong Tailscale. Kiểm tra tài khoản và kết nối.',
        'NAS health requires the trusted Tailscale IPv4': 'Giám sát cần IP Tailscale của NAS.',
        'NAS health permission or RPC failure': 'Chưa đăng nhập được router. Kiểm tra tài khoản và mật khẩu router.',
        'NAS available RAM not reported': 'Router chưa trả về trạng thái bộ nhớ. Thử lại sau.',
        'Cannot check active Robocopy': 'Chưa kiểm tra được tác vụ sao chép trên Windows.',
    }
    if str(error) in translations:
        return translations[str(error)]
    if isinstance(error, (ValueError, RuntimeError)) and any(ord(c) > 127 for c in str(error)):
        return str(error)
    return 'Chưa thực hiện được. Kiểm tra kết nối NAS, thư mục và tài khoản router rồi thử lại.'


class TransferWorker(QThread):
    update = Signal(str)
    health = Signal(str)
    finished_status = Signal(str)
    def __init__(self, source, dest, threads, host, user, password, monitor_only=False, parent=None):
        super().__init__(parent)
        self.source, self.dest, self.threads = source, dest, threads
        self.host, self.user, self.password = host, user, password
        self.monitor_only = monitor_only
        self.stop_event = threading.Event()

    def run(self):
        proc = None
        log = None
        offset = 0
        number = None
        started = datetime.now().isoformat()
        try:
            # No credentials are stored in the log or command line.
            pw, self.password = self.password, ''
            status = NasHealth(self.host, self.user, pw)
            pw = ''
            load, ram = status.sample()
            self.health.emit(f'Tải NAS: {load:.2f}  ·  RAM còn trống: {ram:.1f}%')
            if overloaded(load, ram) and not self.monitor_only:
                raise RuntimeError('NAS đang bận. Chờ tải giảm rồi thử lại.')
            if not self.monitor_only:
                if existing_robocopy():
                    raise RuntimeError('Đã có lượt sao chép đang chạy. Chọn Giám sát để theo dõi.')
                if not Path(self.source).is_dir() or not Path(self.dest).is_dir():
                    raise RuntimeError('Chưa truy cập được thư mục nguồn hoặc thư mục NAS.')
                number = source_disk_number(self.source)
                folder = logs_dir()
                folder.mkdir(parents=True, exist_ok=True)
                log = folder / ('MyNas-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.log')
                args = backup_args(self.source, self.dest, self.threads, log)
                self.update.emit('Nhật ký: ' + str(log))
                proc = subprocess.Popen(args, creationflags=NO_WINDOW, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
            else:
                self.update.emit('Đang giám sát NAS.')
            strikes = 0
            while not self.stop_event.wait(5):
                if proc is not None and proc.poll() is not None:
                    code = proc.returncode
                    self.finished_status.emit('Đã kết thúc lượt sao chép. Xem nhật ký để biết tệp đã bỏ qua.' if code < 8 else 'Sao chép gặp lỗi. Mở nhật ký để kiểm tra.')
                    return
                if log is not None:
                    try:
                        with log.open('rb') as fp:
                            fp.seek(offset)
                            data = fp.read(32768)
                            offset = fp.tell()
                        if data:
                            lines = data.decode('utf-16-le', errors='replace').splitlines()
                            for line in lines[-12:]:
                                if line.strip():
                                    self.update.emit(line.strip())
                    except OSError:
                        pass
                if proc is not None:
                    try:
                        if source_disk_error(number, started) or not Path(self.source).is_dir():
                            raise RuntimeError('Source disk I/O or disconnection')
                    except Exception:
                        self.update.emit('Đã dừng vì ổ nguồn mất kết nối hoặc không kiểm tra được trạng thái ổ.')
                        proc.terminate()
                        proc.wait(timeout=10)
                        self.finished_status.emit('Đã dừng. Kiểm tra ổ nguồn và xem nhật ký.')
                        return
                try:
                    load, ram = status.sample()
                    self.health.emit(f'Tải NAS: {load:.2f}  ·  RAM còn trống: {ram:.1f}%')
                    strikes = strikes + 1 if overloaded(load, ram) else 0
                except Exception:
                    self.health.emit('Chưa đọc được trạng thái NAS.')
                    strikes += 1
                if strikes >= 2 and proc is not None:
                    self.update.emit('Đã dừng vì NAS quá tải hoặc mất phản hồi. Kiểm tra NAS rồi thử lại với 2 luồng.')
                    proc.terminate()
                    proc.wait(timeout=10)
                    self.finished_status.emit('Đã dừng lượt sao chép. Tệp đang dở cần được kiểm tra.')
                    return
                if strikes >= 2 and self.monitor_only:
                    self.health.emit('NAS đang tải cao hoặc không phản hồi. Kiểm tra lượt sao chép đang chạy.')
            if proc is not None and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
            self.finished_status.emit('Đã dừng. Kiểm tra các tệp đang dở trong nhật ký.')
        except Exception as exc:
            # Never expose credentials or RPC response.
            self.finished_status.emit(friendly_error(exc))
        finally:
            self.password = ''
            if proc is not None and proc.poll() is None:
                proc.terminate()

class TransferDialog(QDialog):
    def __init__(self, parent=None, hosts=()):
        super().__init__(parent)
        self.setWindowTitle('MyNas · Sao chép và giám sát')
        self.setMinimumSize(420, 300)
        self.resize(660, 470)
        self.worker = None
        outer = QVBoxLayout(self)
        body = QWidget()
        body.setMinimumSize(0, 0)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        self.body_scroll = QScrollArea(self)
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setWidget(body)
        outer.addWidget(self.body_scroll, 1)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        copy_page = QWidget()
        copy_layout = QVBoxLayout(copy_page)
        copy_layout.setContentsMargins(16, 18, 16, 16)
        copy_layout.setSpacing(12)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.source = QLineEdit()
        self.source.setPlaceholderText('Chọn thư mục cần sao chép')
        self.source.setAccessibleName('Thư mục nguồn Windows')
        source_row = QHBoxLayout()
        source_row.addWidget(self.source, 1)
        browse = QPushButton('Duyệt…')
        browse.setAutoDefault(False)
        browse.clicked.connect(self.choose_source)
        source_row.addWidget(browse)
        form.addRow('Nguồn:', source_row)
        self.dest = QLineEdit()
        self.dest.setPlaceholderText(r'\\IP-NAS\Chia-se\Thu-muc')
        self.dest.setAccessibleName('Thư mục đích NAS')
        form.addRow('Đích NAS:', self.dest)
        self.threads = QComboBox()
        self.threads.addItems(['1', '2', '4'])
        self.threads.setCurrentText('4')
        self.threads.setAccessibleName('Số luồng sao chép')
        form.addRow('Số luồng:', self.threads)
        copy_layout.addLayout(form)
        from setup_ui import hint
        copy_layout.addWidget(hint('Giữ tệp nguồn. Tệp trùng hoặc khác thông tin được bỏ qua để kiểm tra.'))
        copy_layout.addStretch()
        self.tabs.addTab(copy_page, 'Sao chép')

        router_page = QWidget()
        router_layout = QVBoxLayout(router_page)
        router_layout.setContentsMargins(16, 18, 16, 16)
        router_form = QFormLayout()
        router_form.setVerticalSpacing(12)
        self.host = QLineEdit(next((h for h in hosts if h.startswith('100.')), ''))
        self.host.setAccessibleName('IP Tailscale của NAS')
        self.host.setPlaceholderText('IP Tailscale của NAS')
        self.user = QLineEdit('root')
        self.user.setAccessibleName('Tài khoản quản trị router')
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setAccessibleName('Mật khẩu quản trị router')
        router_form.addRow('Địa chỉ:', self.host)
        router_form.addRow('Tài khoản router:', self.user)
        router_form.addRow('Mật khẩu router:', self.password)
        router_layout.addLayout(router_form)
        router_layout.addWidget(hint('Dùng để theo dõi tải NAS qua Tailscale. Mật khẩu không được lưu.'))
        router_layout.addStretch()
        self.tabs.addTab(router_page, 'Giám sát')

        group = QGroupBox('Trạng thái')
        status = QVBoxLayout(group)
        status.setContentsMargins(12, 14, 12, 12)
        self.health = QLabel('Chưa kết nối giám sát')
        self.health.setWordWrap(True)
        status.addWidget(self.health)
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.hide()
        status.addWidget(self.result)
        layout.addWidget(group)
        detail_row = QHBoxLayout()
        details = QToolButton()
        details.setText('Chi tiết')
        details.setCheckable(True)
        details.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        details.setArrowType(Qt.ArrowType.RightArrow)
        detail_row.addWidget(details)
        detail_row.addStretch()
        logs = QPushButton('Mở nhật ký')
        logs.setAutoDefault(False)
        logs.clicked.connect(self.open_logs)
        detail_row.addWidget(logs)
        layout.addLayout(detail_row)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(150)
        self.output.hide()
        layout.addWidget(self.output, 1)
        def show_details(checked):
            from PySide6.QtCore import Qt
            details.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
            self.output.setVisible(checked)
            if checked:
                self.resize(self.width(), max(self.height(), 610))
        details.toggled.connect(show_details)

        buttons = QDialogButtonBox()
        self.start = buttons.addButton('Sao chép', QDialogButtonBox.ButtonRole.ActionRole)
        self.monitor = buttons.addButton('Giám sát', QDialogButtonBox.ButtonRole.ActionRole)
        self.stop = buttons.addButton('Dừng', QDialogButtonBox.ButtonRole.ActionRole)
        close = buttons.addButton('Đóng', QDialogButtonBox.ButtonRole.RejectRole)
        self.stop.setEnabled(False)
        self.start.clicked.connect(lambda: self.launch(False))
        self.monitor.clicked.connect(lambda: self.launch(True))
        self.stop.clicked.connect(self.stop_worker)
        close.clicked.connect(self.reject)
        outer.addWidget(buttons)

    def choose_source(self):
        p = QFileDialog.getExistingDirectory(self, 'Chọn thư mục hoặc ổ đĩa', self.source.text())
        if p:
            self.source.setText(os.path.normpath(p))

    def launch(self, monitor_only):
        if self.worker is not None and self.worker.isRunning():
            return
        host = self.host.text().strip()
        if not host or not self.user.text().strip():
            QMessageBox.warning(self,'MyNas','Nhập IP Tailscale và tài khoản router trong tab Giám sát.')
            return
        if not monitor_only:
            try:
                backup_args(self.source.text().strip(),self.dest.text().strip(),
                            int(self.threads.currentText()),'check.log')
                if self.dest.text().strip().split('\\')[2].casefold() != host.casefold():
                    raise ValueError('Đích NAS phải dùng đúng IP đang giám sát.')
            except (ValueError,IndexError) as exc:
                QMessageBox.warning(self,'MyNas',friendly_error(exc))
                return
            if QMessageBox.question(self,'Xác nhận sao chép',
                    'Sao chép toàn bộ thư mục nguồn đến đích đã nhập? Không ghi đè file xung đột.') != QMessageBox.StandardButton.Yes:
                return
        self.worker = TransferWorker(self.source.text().strip(), self.dest.text().strip(),
                    int(self.threads.currentText()),host,self.user.text().strip(),self.password.text(),
                    monitor_only,self)
        self.password.clear()
        self.worker.update.connect(self.output.appendPlainText)
        self.worker.health.connect(self.health.setText)
        self.worker.finished_status.connect(self.show_result)
        self.worker.finished.connect(self.idle)
        self.start.setEnabled(False); self.monitor.setEnabled(False); self.stop.setEnabled(True)
        self.worker.start()

    def show_result(self, text):
        self.result.setText(text)
        self.result.show()
        self.output.appendPlainText(text)

    def idle(self):
        self.start.setEnabled(True); self.monitor.setEnabled(True); self.stop.setEnabled(False)

    def stop_worker(self):
        if self.worker:
            self.worker.stop_event.set()

    def open_logs(self):
        p = logs_dir()
        p.mkdir(parents=True,exist_ok=True)
        os.startfile(str(p))

    def reject(self):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self,'MyNas','Bấm Dừng và chờ kết thúc trước khi đóng cửa sổ.')
            return
        super().reject()

    def closeEvent(self,event):
        if self.worker is not None and self.worker.isRunning():
            event.ignore()
            QMessageBox.information(self,'MyNas','Bấm Dừng và chờ kết thúc trước khi đóng cửa sổ.')
        else:
            super().closeEvent(event)
