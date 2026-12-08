"""Incremental, conflict-safe backups and a lightweight router monitor."""
from __future__ import annotations

import json
import ctypes
from concurrent.futures import ThreadPoolExecutor, as_completed
import ntpath
import os
from pathlib import Path, PurePosixPath
import sqlite3
import threading
import time

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QToolButton,
    QVBoxLayout, QWidget,
)


def _data_dir():
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'KhoaNAS-Open'


def _db_path():
    return _data_dir() / 'backup-ledger.sqlite3'


def _get_drive_type(root):
    """Query only the local Windows drive classification, never a network path."""
    try:
        return ctypes.windll.kernel32.GetDriveTypeW(str(root))
    except (AttributeError, OSError):
        return 0


def _validate_source_location(source, get_drive_type=None):
    raw = os.fspath(source).strip()
    if raw.startswith(('\\\\', '//')):
        raise ValueError('Nguồn sao lưu phải nằm trên ổ đĩa Windows cục bộ hoặc USB, không chọn thư mục NAS/ổ mạng.')
    drive, tail = ntpath.splitdrive(raw)
    if len(drive) != 2 or drive[1] != ':' or not tail.startswith(('\\', '/')):
        raise ValueError('Chọn thư mục trên ổ đĩa Windows cục bộ hoặc USB.')
    drive_type = (get_drive_type or _get_drive_type)(drive + '\\')
    # DRIVE_REMOVABLE=2 and DRIVE_FIXED=3. DRIVE_REMOTE=4 is deliberately rejected.
    if drive_type not in (2, 3):
        raise ValueError('Nguồn sao lưu phải nằm trên ổ đĩa Windows cục bộ hoặc USB, không chọn thư mục NAS/ổ mạng.')
    return Path(raw)


def _clean_rel(value):
    raw = str(value or '').strip()
    if raw.startswith(('\\', '/')) or (len(raw) > 1 and raw[1] == ':'):
        raise ValueError('Đường dẫn đích NAS phải nằm bên trong chia sẻ đã chọn.')
    text = raw.replace('/', '\\')
    bits = text.split('\\') if text else []
    reserved = {'CON','PRN','AUX','NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    if any(not part or part in ('.', '..') or part.endswith((' ', '.')) or
           any(ord(c) < 32 or c in '<>:"|?*\0' for c in part) or part.split('.')[0].upper() in reserved for part in bits):
        raise ValueError('Đường dẫn đích NAS không hợp lệ.')
    return '\\'.join(bits)


def _entry_list(value):
    if isinstance(value, bytes):
        value = value.decode('utf-8')
    if isinstance(value, str):
        value = json.loads(value)
    if isinstance(value, dict):
        rows = value.get('entries', [])
    else:
        rows = []
    return [x for x in rows if isinstance(x, dict) and x.get('name') not in ('.', '..')]


def _walk_local(source, cancelled=lambda: False):
    """Return files below source without following symlinks or junctions."""
    root = Path(source)
    if not root.is_dir():
        raise RuntimeError('Không tìm thấy thư mục nguồn. Kiểm tra ổ đĩa và quyền truy cập.')
    rows = []
    stack = [root]
    while stack:
        if cancelled():
            raise InterruptedError('Đã hủy.')
        folder = stack.pop()
        try:
            with os.scandir(folder) as scan:
                entries = list(scan)
        except OSError as exc:
            raise RuntimeError(f'Không đọc được thư mục nguồn {folder}: {exc}') from None
        for item in entries:
            try:
                st = item.stat(follow_symlinks=False)
            except OSError as exc:
                raise RuntimeError(f'Không đọc được thông tin {item.path}: {exc}') from None
            if item.is_symlink() or getattr(st, 'st_file_attributes', 0) & getattr(__import__('stat'), 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
                continue
            if item.is_dir(follow_symlinks=False):
                stack.append(Path(item.path))
            elif item.is_file(follow_symlinks=False):
                rel = Path(item.path).relative_to(root).as_posix()
                rows.append((rel, int(st.st_size), int(st.st_mtime_ns)))
    rows.sort(key=lambda x: x[0].casefold())
    return rows


def _local_fingerprint(source, rel, size, mtime_ns):
    return f'{Path(source).resolve()}|{rel.casefold()}|{size}|{mtime_ns}'


def _ledger_has(db, key, fingerprint):
    row = db.execute('SELECT fingerprint FROM files WHERE item_key=?', (key,)).fetchone()
    return bool(row and row[0] == fingerprint)


def _ledger_put(db, key, fingerprint):
    db.execute('INSERT INTO files(item_key,fingerprint) VALUES(?,?) ON CONFLICT(item_key) DO UPDATE SET fingerprint=excluded.fingerprint', (key, fingerprint))
    db.commit()


def _call(client, method, params=None, timeout=30):
    return client.call(method, params or {}, timeout=timeout)


def _rpc_body(value):
    if isinstance(value, str):
        value = json.loads(value)
    if isinstance(value, dict) and 'body' in value:
        value = value['body']
        if isinstance(value, str):
            value = json.loads(value)
    return value


def _router_health(client, host, remote, token):
    body = json.dumps({'jsonrpc':'2.0','id':3,'method':'call','params':[token,'system','info',{}]})
    response = _rpc_body(_call(client,'router_request',{'host':host,'body':body,'remote':remote},timeout=10))
    result = response.get('result') if isinstance(response,dict) else None
    if not isinstance(result,list) or len(result)<2 or result[0] != 0:
        raise RuntimeError('Phiên giám sát router hết hạn. Đăng nhập lại trước khi sao lưu.')
    info=result[1]; memory=info.get('memory') or {}; load=info.get('load') or []
    if not load or not memory.get('total'):
        raise RuntimeError('Không đọc được tải hoặc bộ nhớ router; đã dừng để bảo vệ NAS.')
    cpu=float(load[0])/65536; ram=100*float(memory.get('available') or 0)/float(memory['total'])
    if cpu >= 4 or ram < 15:
        raise RuntimeError(f'NAS đang quá tải (tải {cpu:.2f}, RAM trống {ram:.1f}%). Đã dừng sao lưu; thử lại sau.')


class BackupEngine:
    """Synchronous worker-side implementation; injectable for isolated tests."""
    def __init__(self, client, ledger_path=None):
        self.client = client
        self.ledger_path = Path(ledger_path or _db_path())

    def run(self, host, share, source, destination, threads=2, progress=lambda *_: None,
            cancelled=lambda: False, remote=False, health_check=None):
        if threads not in (1, 2, 4):
            raise ValueError('Chọn 1, 2 hoặc 4 luồng.')
        source_path = _validate_source_location(source)
        destination = _clean_rel(destination)
        if not source_path.is_dir():
            raise RuntimeError('Không tìm thấy thư mục nguồn. Kiểm tra ổ đĩa và quyền truy cập.')
        source = str(source_path.resolve())
        files = _walk_local(source, cancelled)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.ledger_path)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS files(item_key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)')
            # Ensure the selected target exists, including for an empty source folder.
            current = ''
            for part in destination.split('\\') if destination else []:
                parent, current = current, _clean_rel((current + '\\' if current else '') + part)
                children = _entry_list(_call(self.client, 'list', {'path': parent}))
                found = next((x for x in children if str(x.get('name', '')).casefold() == part.casefold()), None)
                if found and not found.get('directory'):
                    raise RuntimeError(f'Đích NAS đã có tệp cùng tên: {current}')
                if not found:
                    _call(self.client, 'mkdir', {'path': current})
            # Create missing destination directories explicitly, without changing the selected share.
            for rel_dir in sorted({str(PurePosixPath(r).parent) for r, _, _ in files if str(PurePosixPath(r).parent) != '.'}):
                current = destination
                for part in rel_dir.split('/'):
                    if cancelled():
                        raise InterruptedError('Đã hủy.')
                    parent = current
                    current = _clean_rel((current + '\\' if current else '') + part)
                    try:
                        children = _entry_list(_call(self.client, 'list', {'path': parent}))
                    except Exception as exc:
                        raise RuntimeError(f'Không thể kiểm tra thư mục NAS {parent or share}: {exc}') from None
                    found = next((x for x in children if str(x.get('name', '')).casefold() == part.casefold()), None)
                    if found:
                        if not found.get('directory'):
                            raise RuntimeError(f'Đích NAS đã có tệp cùng tên: {current}')
                    else:
                        _call(self.client, 'mkdir', {'path': current})
            remote_files = {}
            dirs = ['']
            for rel, _, _ in files:
                parent = str(PurePosixPath(rel).parent)
                while parent != '.' and parent not in dirs:
                    dirs.append(parent)
                    parent = str(PurePosixPath(parent).parent)
            for rel_dir in sorted(dirs, key=lambda x: (x.count('/'), x.casefold())):
                target_dir = _clean_rel((destination + '\\' if destination and rel_dir else '') + rel_dir.replace('/', '\\') or destination)
                rows = _entry_list(_call(self.client, 'list', {'path': target_dir}))
                for row in rows:
                    if not row.get('directory'):
                        remote_files[((target_dir + '\\' if target_dir else '') + str(row.get('name', ''))).casefold()] = int(row.get('size', 0) or 0)
            skipped, uploaded, conflicts = 0, 0, 0
            batch = _call(self.client, 'batch_begin', {}, timeout=15)
            if isinstance(batch, str):
                batch = json.loads(batch)
            batch_id = batch.get('id') if isinstance(batch, dict) else None
            try:
                candidates = []
                states = {}
                for rel, size, mtime_ns in files:
                    target = _clean_rel((destination + '\\' if destination else '') + rel.replace('/', '\\'))
                    lookup = target.casefold()
                    fingerprint = _local_fingerprint(source, rel, size, mtime_ns)
                    key = f'{host}|{share}|{destination}|{source}|{rel.casefold()}'
                    if lookup in remote_files:
                        if remote_files[lookup] == size and _ledger_has(db, key, fingerprint):
                            skipped += 1
                            states[rel] = 'unchanged'
                        else:
                            conflicts += 1
                            states[rel] = 'conflict'
                    else:
                        candidates.append((rel, size, mtime_ns, target, key, fingerprint))
                initial = 0
                for rel, _, _ in files:
                    if states.get(rel) in ('unchanged', 'conflict'):
                        initial += 1
                        progress(initial, len(files), rel, states[rel])

                def upload_one(item):
                    rel, size, mtime_ns, target, key, fingerprint = item
                    if cancelled():
                        raise InterruptedError('Đã hủy.')
                    file_path = Path(source) / Path(rel)
                    try:
                        before = file_path.stat()
                    except OSError as exc:
                        raise RuntimeError(f'Không đọc được tệp {file_path}: {exc}') from None
                    if before.st_size != size or before.st_mtime_ns != mtime_ns:
                        raise RuntimeError(f'Tệp nguồn đã thay đổi trong khi quét: {file_path}. Chạy sao lưu lại.')
                    if health_check:
                        health_check()
                    _call(self.client, 'upload', {'source': str(file_path), 'remote_path': target}, timeout=3600)
                    try:
                        after = file_path.stat()
                    except OSError as exc:
                        raise RuntimeError(f'Mất quyền đọc tệp sau khi tải lên {file_path}: {exc}') from None
                    if after.st_size != size or after.st_mtime_ns != mtime_ns:
                        raise RuntimeError(f'Tệp nguồn thay đổi trong lúc tải lên: {file_path}. Kiểm tra tệp NAS rồi chạy lại.')
                    return item

                completed_uploads = 0
                with ThreadPoolExecutor(max_workers=threads, thread_name_prefix='nas-backup') as pool:
                    futures = {pool.submit(upload_one, item): item for item in candidates}
                    for completed, future in enumerate(as_completed(futures), 1):
                        if cancelled():
                            for pending in futures: pending.cancel()
                            raise InterruptedError('Đã hủy.')
                        rel, size, mtime_ns, target, key, fingerprint = future.result()
                        _ledger_put(db, key, fingerprint)  # SQLite stays on this worker thread.
                        remote_files[target.casefold()] = size
                        uploaded += 1
                        states[rel] = 'uploaded'
                        completed_uploads += 1
                        progress(skipped + conflicts + completed_uploads, len(files), rel, 'uploaded')
            finally:
                if batch_id:
                    try:
                        _call(self.client, 'batch_end', {'id': batch_id}, timeout=15)
                    except Exception:
                        pass
            return {'total': len(files), 'uploaded': uploaded, 'unchanged': skipped, 'conflicts': conflicts}
        finally:
            db.close()


class _WorkSignals(QObject):
    progress = Signal(int, int, str, str)
    done = Signal(object, object)


class _BackupThread(QThread):
    def __init__(self, engine, args, parent=None):
        super().__init__(parent)
        self.engine, self.args = engine, args
        self.cancel_event = threading.Event()
        self.remote = False
        self.health_check = None
        self.result = self.error = None
        self.signals = _WorkSignals()

    def run(self):
        try:
            result = self.engine.run(*self.args, progress=lambda *v: self.signals.progress.emit(*v), cancelled=self.cancel_event.is_set, remote=self.remote, health_check=self.health_check)
            self.result = result
        except Exception as exc:
            self.error = exc
        self.signals.done.emit(self.result, self.error)


class BackupWidget(QWidget):
    """Compact in-window backup controls and on-demand router status."""
    background_changed = Signal(bool)
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        # MainWindow may bind this to the file browser's task guard. It must
        # report only whether backup can coexist with current NAS work.
        self.can_start_backup = lambda: True
        self.host, self.share, self.remote = '', '', False
        self.worker = None
        self._workers = set()
        self._router_threads = set()
        self._router_generation = 0
        self._connection_generation = 0
        self._persisting = False
        self._router_timer = QTimer(self)
        self._router_timer.setInterval(15000)
        self._router_timer.timeout.connect(self.refresh_router)
        self._backup_timer = QTimer(self)
        self._backup_timer.timeout.connect(self._run_scheduled)
        self._router_token = ''
        self._router_busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(7)
        form = QFormLayout()
        form.setVerticalSpacing(6)
        source_row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setPlaceholderText('Chọn thư mục Windows cần sao lưu')
        self.source.setAccessibleName('Thư mục nguồn Windows')
        self.source.textChanged.connect(lambda _text: self._schedule_changed(self.schedule_enabled.isChecked()))
        browse = QPushButton('Duyệt…')
        browse.clicked.connect(self.choose_source)
        source_row.addWidget(self.source, 1)
        source_row.addWidget(browse)
        form.addRow('Nguồn:', source_row)
        self.destination = QLineEdit()
        self.destination.setPlaceholderText('Thư mục đích bên trong chia sẻ đã chọn')
        self.destination.textChanged.connect(lambda _text: self._schedule_changed(self.schedule_enabled.isChecked()))
        form.addRow('Đích NAS:', self.destination)
        self.threads = QComboBox()
        self.threads.addItems(['1', '2', '4'])
        self.threads.setCurrentText('2')
        self.threads.setFixedWidth(76)
        self.threads.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        form.addRow('Luồng:', self.threads)
        layout.addLayout(form)
        controls = QHBoxLayout()
        self.start = QPushButton('Sao lưu')
        self.cancel = QPushButton('Hủy')
        self.cancel.setEnabled(False)
        controls.addWidget(self.start)
        controls.addWidget(self.cancel)
        self.schedule_enabled = QCheckBox('Lặp tự động')
        controls.addWidget(self.schedule_enabled)
        self.schedule = QComboBox()
        self.schedule.addItems(['5 phút', '15 phút', '30 phút'])
        self.schedule.setCurrentIndex(1)
        self.schedule.currentIndexChanged.connect(lambda _index: self._schedule_changed(self.schedule_enabled.isChecked()))
        self.schedule_enabled.toggled.connect(self._save_background_config)
        self.schedule.currentIndexChanged.connect(self._save_background_config)
        self.source.textChanged.connect(self._save_background_config)
        self.destination.textChanged.connect(self._save_background_config)
        self.threads.currentIndexChanged.connect(self._save_background_config)
        controls.addWidget(self.schedule)
        controls.addStretch()
        layout.addLayout(controls)
        self.start.clicked.connect(self.start_backup)
        self.cancel.clicked.connect(self.cancel_backup)
        self.schedule_enabled.toggled.connect(self._schedule_changed)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)
        self.status = QLabel('Chọn thư mục nguồn và đích trong chia sẻ đang mở.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.monitor_toggle = QToolButton()
        self.monitor_toggle.setText('Giám sát router (tùy chọn)')
        self.monitor_toggle.setCheckable(True)
        self.monitor_toggle.setChecked(False)
        self.monitor_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.monitor_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.monitor_panel = QWidget()
        monitor = QFormLayout()
        monitor.setContentsMargins(12, 4, 8, 4)
        monitor.setVerticalSpacing(6)
        self.router_user = QLineEdit('root')
        self.router_password = QLineEdit()
        self.router_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.router_password.setPlaceholderText('Mật khẩu router; chỉ dùng trong phiên này')
        row = QHBoxLayout()
        self.router_login = QPushButton('Đăng nhập và giám sát')
        self.router_status = QLabel('Giám sát router chưa kết nối')
        row.addWidget(self.router_login)
        row.addWidget(self.router_status, 1)
        monitor.addRow('Tài khoản:', self.router_user)
        monitor.addRow('Mật khẩu:', self.router_password)
        monitor.addRow('', row)
        self.monitor_panel.setLayout(monitor)
        self.monitor_panel.setVisible(False)
        layout.addWidget(self.monitor_toggle)
        layout.addWidget(self.monitor_panel)
        self.monitor_toggle.toggled.connect(self._toggle_monitor)
        self.router_login.clicked.connect(self.login_router)
        # Keep controls grouped at the top when the parent window is tall.
        layout.addStretch(1)

    def _toggle_monitor(self, expanded):
        self.monitor_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.monitor_panel.setVisible(expanded)

    def set_connection(self, host, share, remote):
        self._connection_generation += 1
        self._router_generation += 1
        self._router_busy = False
        self.host, self.share, self.remote = str(host or ''), str(share or ''), bool(remote)
        self._router_token = ''
        self._router_busy = False
        self._router_timer.stop()
        self.router_status.setText('Giám sát router chưa kết nối')
        config = self._load_background_config()
        selected = bool(config and config.get('enabled') and
                        config.get('host', '').casefold() == self.host.casefold() and
                        config.get('share', '').casefold() == self.share.casefold())
        self._persisting = True
        self.schedule_enabled.setChecked(selected)
        if selected:
            self.source.setText(config.get('source', ''))
            self.destination.setText(config.get('destination', ''))
            self.schedule.setCurrentIndex(config.get('interval', 15))
            self.threads.setCurrentText(str(config.get('threads', 2)))
        self._persisting = False
        self.router_login.setEnabled(not any(t.isRunning() for t in self._router_threads))
        self._schedule_changed(selected)
        self.background_changed.emit(selected)

    def disconnect_view(self):
        self._connection_generation += 1
        self._router_generation += 1
        self._router_busy = False
        if self.worker and self.worker.isRunning():
            self.cancel_backup()
        self.host = self.share = ''
        self._router_token = ''
        self._router_timer.stop()
        if self.schedule_enabled.isChecked():
            self._backup_timer.stop()
        self.status.setText('Đã ngắt kết nối.')
        self.router_status.setText('Giám sát router chưa kết nối')

    def has_active_jobs(self):
        return bool(any(thread.isRunning() for thread in self._workers) or
                    any(thread.isRunning() for thread in self._router_threads) or self._router_busy)

    def background_required(self):
        config = self._load_background_config()
        return bool(config and config.get('enabled'))

    def _load_background_config(self):
        try:
            value = json.loads((_data_dir() / 'backup-schedule.json').read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            return {}
        if not isinstance(value, dict) or value.get('enabled') is not True:
            return {}
        host, share, source = value.get('host'), value.get('share'), value.get('source')
        if not all(isinstance(v, str) and v.strip() for v in (host, share, source)):
            return {}
        try:
            destination = _clean_rel(value.get('destination', ''))
            interval = max(0, min(2, int(value.get('interval', 1))))
            threads = int(value.get('threads', 2))
        except (TypeError, ValueError):
            return {}
        if not Path(source).is_absolute():
            return {}
        if threads not in (1, 2, 4):
            threads = 2
        return {'enabled':True,'host':host,'share':share,'source':source,
                'destination':destination,'interval':interval,'threads':threads}

    def preferred_share(self, host):
        config = self._load_background_config()
        if config.get('enabled') and str(config.get('host', '')).casefold() == str(host or '').casefold():
            return config.get('share', '')
        return ''

    def _save_background_config(self, *_):
        if self._persisting:
            return
        enabled = bool(self.schedule_enabled.isChecked() and self.host and self.share and self.source.text().strip() and self.destination.text().strip())
        path = _data_dir() / 'backup-schedule.json'
        try:
            if enabled:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix('.tmp')
                tmp.write_text(json.dumps({'enabled':True,'host':self.host,'share':self.share,
                    'source':self.source.text().strip(),'destination':_clean_rel(self.destination.text()),
                    'interval':self.schedule.currentIndex(),'threads':int(self.threads.currentText())}), encoding='utf-8')
                os.replace(tmp, path)
            elif path.exists():
                data = self._load_background_config()
                if not self.host or (data.get('host') == self.host and data.get('share') == self.share):
                    path.unlink()
            self.background_changed.emit(enabled)
        except (OSError, ValueError):
            self.background_changed.emit(False)

    def choose_source(self):
        value = QFileDialog.getExistingDirectory(self, 'Chọn thư mục nguồn', self.source.text())
        if value:
            self.source.setText(os.path.normpath(value))

    def _schedule_changed(self, enabled):
        if enabled and self.host and self.share and self.source.text().strip() and self.destination.text().strip():
            self._backup_timer.setInterval((5, 15, 30)[self.schedule.currentIndex()] * 60_000)
            self._backup_timer.start()
            self.status.setText('Sao lưu tự động đã bật cho nguồn và đích đã chọn.')
            self._save_background_config()
        else:
            self._backup_timer.stop()
            self._save_background_config()

    def _run_scheduled(self):
        if not self.schedule_enabled.isChecked() or not self.host or not self.share:
            return
        source = self.source.text().strip()
        destination = self.destination.text().strip()
        try:
            if source and destination and not self.has_active_jobs() and self._other_file_tasks_clear():
                _validate_source_location(source)
                self._launch(source, _clean_rel(destination))
        except ValueError as exc:
            self.status.setText(str(exc))

    def start_backup(self):
        if not self.host or not self.share:
            QMessageBox.information(self, 'My Nas', 'Hãy kết nối và chọn chia sẻ NAS trước.')
            return
        if self.worker and self.worker.isRunning():
            return
        if not self._other_file_tasks_clear():
            QMessageBox.information(self, 'My Nas', 'Đang có tác vụ tệp NAS khác. Hãy chờ tác vụ đó hoàn tất rồi bắt đầu sao lưu.')
            return
        source = self.source.text().strip()
        if not source:
            QMessageBox.warning(self, 'My Nas', 'Chọn thư mục nguồn Windows.')
            return
        try:
            _validate_source_location(source)
            destination = _clean_rel(self.destination.text())
        except ValueError as exc:
            QMessageBox.warning(self, 'My Nas', str(exc))
            return
        if QMessageBox.question(self, 'Xác nhận sao lưu', f'Sao lưu {source} vào {self.share}\\{destination}? Tệp NAS đã tồn tại sẽ được bỏ qua nếu khác nguồn.') != QMessageBox.StandardButton.Yes:
            return
        self._launch(source, destination)

    def _launch(self, source, destination):
        if self.has_active_jobs() or not self.host or not self.share or not self._other_file_tasks_clear():
            return False
        self.source.setEnabled(False)
        self.destination.setEnabled(False)
        self.threads.setEnabled(False)
        self.worker = _BackupThread(BackupEngine(self.client), (self.host, self.share, source, destination, int(self.threads.currentText())), self)
        self.worker.remote = self.remote
        if self._router_token:
            token, host, remote = self._router_token, self.host, self.remote
            self.worker.health_check = lambda: _router_health(self.client, host, remote, token)
        self._workers.add(self.worker)
        self.worker.signals.progress.connect(self._progress)
        self.worker.signals.done.connect(self._done)
        self.worker.finished.connect(lambda w=self.worker: self._worker_finished(w))
        self.start.setEnabled(False)
        self.cancel.setEnabled(True)
        self.progress.setRange(0, 0)
        self.status.setText('Đang quét nguồn và đối chiếu thư mục NAS…')
        self.worker.start()
        return True

    def _other_file_tasks_clear(self):
        try:
            return bool(self.can_start_backup())
        except Exception:
            return False

    def _progress(self, current, total, name, state):
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(current)
        label = {'uploaded': 'Đã tải lên', 'unchanged': 'Không đổi', 'conflict': 'Đã có trên NAS'} .get(state, state)
        self.status.setText(f'{current}/{total} · {label}: {name}')

    def _done(self, result, error):
        self._pending_result = result
        self._pending_error = error

    def _worker_finished(self, worker):
        result, error = worker.result, worker.error
        self._workers.discard(worker)
        if self.worker is worker:
            self.worker = None
            self.start.setEnabled(True)
            self.cancel.setEnabled(False)
            self.source.setEnabled(True)
            self.destination.setEnabled(True)
            self.threads.setEnabled(True)
            self.progress.setRange(0, 100)
            if error:
                self.status.setText(str(error)[:300])
            else:
                self.progress.setValue(100)
                self.status.setText(f"Hoàn tất · {result['uploaded']} tải lên · {result['unchanged']} không đổi · {result['conflicts']} xung đột được bỏ qua")
        worker.deleteLater()

    def cancel_backup(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel_event.set()
            cancel_thread = _CancelThread(self.client, self)
            self._workers.add(cancel_thread)
            cancel_thread.finished.connect(lambda w=cancel_thread: self._worker_thread_finished(w))
            cancel_thread.start()
            self.status.setText('Đang hủy…')

    def login_router(self):
        if self._router_threads:
            return
        if not self.host:
            self.router_status.setText('Kết nối NAS trước.')
            return
        if not self.router_user.text().strip() or not self.router_password.text():
            self.router_status.setText('Nhập tài khoản và mật khẩu router.')
            return
        password = self.router_password.text()
        self.router_password.clear()
        self._router_busy = True
        self.router_login.setEnabled(False)
        generation = self._router_generation
        thread = _RouterThread(self.client, self.host, self.router_user.text().strip(), password, self.remote, parent=self)
        self._router_threads.add(thread)
        thread.finished.connect(lambda t=thread: self._router_thread_finished(t))
        thread.done.connect(lambda value,error,g=generation,h=self.host,s=self.share: self._router_login_done(value,error,g,h,s))
        thread.start()
        self.router_status.setText('Đang kết nối router qua NAS…')

    def _router_login_done(self, payload, error, generation=None, host=None, share=None):
        if generation != self._router_generation or host != self.host or share != self.share:
            return
        self._router_busy = False
        if error:
            self.router_status.setText('Không đăng nhập được router. Kiểm tra kết nối hoặc mật khẩu rồi thử lại.')
            return
        self._router_token = payload['token']
        self.router_status.setText(f"Tải router: {payload['load']:.2f} · RAM còn trống: {payload['ram']:.1f}%")
        if not self._router_threads:
            self._router_timer.setInterval(15_000)
            self._router_timer.start()

    def _worker_thread_finished(self, thread):
        self._workers.discard(thread)
        thread.deleteLater()

    def refresh_router(self):
        if not self._router_token or self._router_busy or not self.host:
            return
        self._router_busy = True
        thread = _RouterThread(self.client, self.host, '', '', self.remote, self._router_token, parent=self)
        self._router_threads.add(thread)
        thread.finished.connect(lambda t=thread: self._router_thread_finished(t))
        generation, host, share = self._router_generation, self.host, self.share
        thread.done.connect(lambda value,error,g=generation,h=host,s=share: self._router_status_done(value,error,g,h,s))
        thread.start()

    def _router_status_done(self, payload, error, generation=None, host=None, share=None):
        if generation != self._router_generation or host != self.host or share != self.share:
            return
        self._router_busy = False
        if error:
            self._router_token = ''
            self._router_timer.stop()
            self.router_status.setText('Phiên router hết hạn hoặc mất kết nối. Đăng nhập lại để tiếp tục.')
            return
        self.router_status.setText(f"Tải router: {payload['load']:.2f} · RAM còn trống: {payload['ram']:.1f}%")

    def _router_thread_finished(self, thread):
        self._router_threads.discard(thread)
        thread.deleteLater()
        active = any(t.isRunning() for t in self._router_threads)
        self.router_login.setEnabled(bool(self.host and not active))
        if not active and self._router_token and self.host:
            self._router_timer.setInterval(15_000)
            self._router_timer.start()


class _RouterThread(QThread):
    done = Signal(object, object)

    def __init__(self, client, host, user, password, remote, token='', parent=None):
        super().__init__(parent)
        self.client, self.host, self.user, self.remote, self.token = client, host, user, remote, token
        self.password = password

    def _request(self, payload):
        response = _call(self.client, 'router_request', {
            'host': self.host, 'body': json.dumps(payload), 'remote': self.remote,
        }, timeout=35)  # Native router HTTP request has a 30-second deadline.
        if isinstance(response, str):
            response = json.loads(response)
        response = _rpc_body(response)
        if not isinstance(response, dict) or response.get('error'):
            raise RuntimeError('router RPC error')
        return response

    def run(self):
        try:
            if not self.token:
                payload = {'jsonrpc':'2.0', 'id':1, 'method':'call', 'params':['0'*32, 'session', 'login', {'username':self.user, 'password':self.password, 'timeout':600}]}
                result = self._request(payload).get('result')
                if not isinstance(result, list) or not result or result[0] != 0 or not isinstance(result[1], dict):
                    raise RuntimeError('router login failed')
                token = result[1].get('ubus_rpc_session')
                if not token:
                    raise RuntimeError('router login failed')
            else:
                token = self.token
            self.password = ''
            response = self._request({'jsonrpc':'2.0', 'id':2, 'method':'call', 'params':[token, 'system', 'info', {}]})
            result = response.get('result')
            if not isinstance(result, list) or not result or result[0] != 0 or not isinstance(result[1], dict):
                raise RuntimeError('router session expired')
            info = result[1]
            memory = info.get('memory') or {}
            total, available = int(memory.get('total') or 0), int(memory.get('available') or 0)
            load = info.get('load') or []
            if not total or not load:
                raise RuntimeError('router metrics unavailable')
            self.done.emit({'token':token,'load':float(load[0])/65536,'ram':100.0*available/total}, None)
        except Exception:
            self.password = ''
            self.done.emit(None, RuntimeError('Không đọc được trạng thái router. Kiểm tra phiên đăng nhập và thử lại.'))


class _CancelThread(QThread):
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client

    def run(self):
        try:
            _call(self.client, 'cancel', {}, timeout=5)
        except Exception:
            pass

