"""MyNas control center: native drives and safe scheduled folder sync."""
from datetime import datetime
import ntpath
import os
from pathlib import Path
import queue
import shutil
import string
import threading
import time
import uuid

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QProgressBar, QStackedWidget)

from desktop_client import CredentialVault
from folder_sync import DEFAULT_EXCLUDES, load_json, save_json, sync_pair
from network_drives import connect_drive, disconnect_drive, open_pushd, unc_path, mapped_target, replace_drive_mapping
from open_nas import valid_host, display_host
from modern_theme import label, surface, button, icon, ThroughputChart
import system_network as vpn

def stamp():
    return datetime.now().strftime('%H:%M:%S %d/%m/%Y')

def human(n):
    n = float(n)
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if n < 1024 or unit == 'TiB':
            return f'{n:.1f} {unit}'
        n /= 1024

def heading(layout, title, subtitle, action=None):
    row = QHBoxLayout()
    title_box = QVBoxLayout()
    title_box.setSpacing(3)
    title_box.addWidget(label(title, 'pageTitle'))
    title_box.addWidget(label(subtitle, wrap=True))
    row.addLayout(title_box, 1)
    if action:
        row.addWidget(button(action[0], action[1], 'primary'))
    layout.addLayout(row)

def page_layout():
    page = QWidget()
    page.setObjectName('centerPage')
    box = QVBoxLayout(page)
    box.setContentsMargins(20, 18, 20, 18)
    box.setSpacing(12)
    return page, box

def empty_state(kind, title, message, action):
    frame = QWidget()
    box = QVBoxLayout(frame)
    box.setContentsMargins(16, 12, 16, 12)
    box.setSpacing(8)
    box.addStretch()
    symbol = QLabel()
    symbol.setPixmap(icon(kind, '#168f88', 44).pixmap(44, 44))
    symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(symbol)
    name = label(title, 'emptyTitle')
    name.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(name)
    text = label(message, wrap=True)
    text.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(text)
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(button(action[0], action[1], 'primary'))
    row.addStretch()
    box.addLayout(row)
    box.addStretch()
    return frame

def metric_card(title, hint, kind):
    frame, box = surface('metric')
    top = QHBoxLayout()
    top.addWidget(label(title, 'metricLabel', True), 1)
    sym = QLabel()
    sym.setPixmap(icon(kind, '#168f88', 22).pixmap(22, 22))
    top.addWidget(sym)
    box.addLayout(top)
    value = label('—', 'metricValue')
    value.setWordWrap(True)
    box.addWidget(value)
    box.addWidget(label(hint, 'metricHint', True))
    return frame, value

def make_table(headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setDefaultSectionSize(39)
    table.setShowGrid(False)
    return table

def fill(table, rows):
    rows = [tuple(str(value) for value in row) for row in rows]
    old = [tuple(table.item(i,j).text() if table.item(i,j) else '' for j in range(table.columnCount())) for i in range(table.rowCount())]
    if old == rows:
        return
    selected = table.currentRow()
    table.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if str(value).startswith(('Đã kết nối', 'Hoàn tất', 'Bật', 'Đang truy cập')):
                item.setForeground(QColor('#087e79'))
            elif str(value).startswith(('Lỗi', 'Cần xem lại', 'Mất kết nối')):
                item.setForeground(QColor('#b45338'))
            table.setItem(i, j, item)
    if 0 <= selected < len(rows):
        table.selectRow(selected)

def action_row(layout, actions):
    row = QHBoxLayout()
    row.setSpacing(6)
    controls = []
    for title, callback in actions:
        control = button(title, callback, 'danger' if title.startswith('Xóa') else 'secondary')
        row.addWidget(control)
        controls.append(control)
    row.addStretch()
    layout.addLayout(row)
    return controls

def windows_inventory():
    """Read existing mapped drives only; never create or modify mappings."""
    if os.name != 'nt':
        return []
    import ctypes
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    rows = []
    for char in string.ascii_uppercase:
        letter = char + ':'
        if not mask & (1 << (ord(char)-65)):
            continue
        target = mapped_target(letter)
        if not target:
            continue
        try:
            usage = shutil.disk_usage(letter + '\\')
            rows.append((letter, target, usage.total, usage.used))
        except OSError:
            rows.append((letter, target, None, None))
    return rows

class ControlCenter(QObject):
    sync_progress = Signal(object)

    def __init__(self, window, directory):
        super().__init__(window)
        self.window = window
        self.directory = Path(directory)
        self.config = self.directory / 'control-center.json'
        self.sync_runs_path = self.directory / 'sync-runs.json'
        self.vault = CredentialVault('windows-drive')
        try:
            config = load_json(self.config, {})
            self.drives = config.get('drives', [])
            self.tasks = config.get('tasks', [])
            if not isinstance(self.drives, list) or not isinstance(self.tasks, list):
                raise ValueError('Invalid configuration')
        except (OSError, ValueError, AttributeError):
            self.drives, self.tasks = [], []
            window.notify('Không đọc được cấu hình Control Center; chưa chạy tác vụ tự động.')
        self.busy = False
        self.sync_cancel_event = None
        self.sync_task_id = ''
        self._sync_last_saved = 0.0
        self.sync_progress.connect(self._apply_sync_progress)
        self._editing = False
        self.stopped = False
        self.last_due = {}
        self.status = {}
        self.results = {}
        self.events = []
        self.samples = []
        self.inventory = []
        self.inventory_queue = queue.SimpleQueue()
        self.inventory_pending = False
        self.inventory_last = -1e9
        self.drive_page = self.make_drives()
        self.sync_page = self.make_sync()
        self.dashboard = self.make_dashboard()
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self._restore_sync_status()
        self.refresh()
        if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
            QTimer.singleShot(100, self.refresh_inventory)

    def background_required(self):
        return any(d.get('auto') for d in self.drives) or any(t.get('auto') for t in self.tasks)

    def shutdown(self):
        self.stopped = True
        self.timer.stop()
        if self.sync_cancel_event is not None:
            self.sync_cancel_event.set()

    def _sync_state_path(self, task_id):
        return self.directory / 'sync-state' / (task_id + '.json')

    def _restore_sync_status(self):
        try:
            runs = load_json(self.sync_runs_path, {}).get('runs', {})
        except (OSError, ValueError, AttributeError):
            runs = {}
        if not isinstance(runs, dict):
            runs = {}
        for task in self.tasks:
            record = runs.get(task['id'], {})
            if not isinstance(record, dict):
                continue
            state = record.get('status')
            if state == 'running':
                self.status[task['id']] = 'Bị gián đoạn · ' + str(record.get('phase', 'đang chạy'))
            elif state in ('error', 'cancelled'):
                self.status[task['id']] = ('Lỗi lần trước' if state == 'error' else 'Đã hủy') + ' · ' + str(record.get('phase', ''))
            elif state == 'complete':
                warnings = int(record.get('conflicts', 0)) + int(record.get('errors', 0))
                label = 'Cần xem lại lần trước' if warnings else 'Hoàn tất lần trước'
                self.status[task['id']] = f"{label} · {record.get('files', 0)} tệp · {record.get('bytes', 0)} byte · {record.get('finished', '')}"

    def _save_sync_run(self, task, status, phase, details=None, error=''):
        try:
            state = load_json(self.sync_runs_path, {})
        except (OSError, ValueError):
            state = {}
        runs = state.get('runs', {}) if isinstance(state, dict) else {}
        if not isinstance(runs, dict):
            runs = {}
        previous = runs.get(task['id'], {})
        record = dict(previous) if isinstance(previous, dict) else {}
        now = datetime.now().isoformat(timespec='seconds')
        record.update({'status': status, 'phase': phase, 'updated': now})
        if status == 'running' and phase == 'preflight':
            record['started'] = now
        elif status == 'complete':
            record['finished'] = now
        if details:
            record.update({key: details[key] for key in ('files', 'bytes') if key in details})
            for key in ('conflicts', 'errors'):
                if key in details:
                    record[key] = int(details[key])
        if error:
            record['error'] = str(error)[:300]
        elif status in ('running', 'complete', 'cancelled'):
            record.pop('error', None)
        runs[task['id']] = record
        if len(runs) > 50:
            keep = sorted(runs, key=lambda key: str(runs[key].get('updated', '')), reverse=True)[:50]
            runs = {key: runs[key] for key in keep}
        state = {'runs': runs}
        try:
            save_json(self.sync_runs_path, state)
        except OSError:
            pass
        return record

    def _apply_sync_progress(self, update):
        if update.get('task_id') != self.sync_task_id:
            return
        task = next((row for row in self.tasks if row.get('id') == self.sync_task_id), None)
        if task is None:
            return
        phase = update.get('phase', 'sync')
        count = int(update.get('files', 0))
        size = human(int(update.get('bytes', 0)))
        self.status[self.sync_task_id] = f"Đang chạy · {phase} · {count} tệp · {size}"
        self.refresh()
        now = time.monotonic()
        if now - self._sync_last_saved >= 5:
            self._save_sync_run(task, 'running', phase, update)
            self._sync_last_saved = now

    def cancel_sync(self):
        if self.busy and self.sync_cancel_event is not None:
            self.sync_cancel_event.set()
            if self.sync_task_id:
                self.status[self.sync_task_id] = 'Đang hủy an toàn…'
                self.refresh()

    def save(self):
        save_json(self.config, {'drives': self.drives, 'tasks': self.tasks})
        self.window.background_changed.emit()

    def log(self, message):
        self.events.append(stamp() + ' | ' + message)
        self.events = self.events[-100:]
        self.refresh()

    def make_dashboard(self):
        page, layout = page_layout()
        heading(layout, 'Tổng quan NAS', 'Một nơi để quản lý lưu trữ, kết nối và dữ liệu của bạn.')
        grid = QGridLayout()
        grid.setSpacing(10)
        self.metrics = {}
        for index, (key, title, desc, kind) in enumerate([
            ('server', 'Kết nối MyNas', 'Phiên kết nối ứng dụng', 'server'),
            ('drives', 'Ổ mạng Windows', 'Ổ phát hiện trong This PC', 'drive'),
            ('tasks', 'Đồng bộ tự động', 'Tác vụ đang bật lịch', 'sync'),
            ('speed', 'Tốc độ đồng bộ', 'Trung bình lần chạy mới nhất', 'speed')]):
            frame, value = metric_card(title, desc, kind)
            self.metrics[key] = value
            grid.addWidget(frame, 0, index)
            grid.setColumnStretch(index, 1)
        layout.addLayout(grid)
        middle = QHBoxLayout()
        middle.setSpacing(12)
        storage, storage_box = surface()
        storage_head = QHBoxLayout()
        storage_head.addWidget(label('Dung lượng lưu trữ', 'sectionTitle'), 1)
        storage_head.addWidget(button('Xem ổ mạng', lambda: self.window.tabs.setCurrentWidget(self.drive_page)))
        storage_box.addLayout(storage_head)
        self.storage_summary = label('Đang kiểm tra ổ mạng Windows…', wrap=True)
        storage_box.addWidget(self.storage_summary)
        self.storage_rows = QVBoxLayout()
        self.storage_rows.setSpacing(9)
        storage_box.addLayout(self.storage_rows)
        storage_box.addStretch()
        middle.addWidget(storage, 1)
        chart, chart_box = surface()
        chart_box.addWidget(label('Hiệu suất đồng bộ', 'sectionTitle'))
        chart_box.addWidget(label('Tốc độ đo được của các lần đồng bộ hoàn tất', wrap=True))
        self.throughput = ThroughputChart()
        chart_box.addWidget(self.throughput, 1)
        middle.addWidget(chart, 1)
        layout.addLayout(middle, 2)
        recent, recent_box = surface()
        recent_head = QHBoxLayout()
        recent_head.addWidget(label('Hoạt động gần đây', 'sectionTitle'), 1)
        recent_head.addWidget(button('Quản lý đồng bộ', lambda: self.window.tabs.setCurrentWidget(self.sync_page)))
        recent_box.addLayout(recent_head)
        self.activity = QTextEdit()
        self.activity.setReadOnly(True)
        self.activity.setMinimumHeight(68)
        recent_box.addWidget(self.activity, 1)
        layout.addWidget(recent, 1)
        return page

    def make_drives(self):
        page, layout = page_layout()
        heading(layout, 'Ổ mạng', 'Kết nối chia sẻ SMB, truy cập dữ liệu trong Windows Explorer.', ('+ Thêm ổ mạng', self.add_drive))
        detected, detected_box = surface()
        row = QHBoxLayout()
        row.addWidget(label('Ổ mạng trên Windows', 'sectionTitle'), 1)
        row.addWidget(button('Làm mới', self.refresh_inventory))
        detected_box.addLayout(row)
        self.inventory_note = label('Đang kiểm tra các ổ mạng đang được Windows sử dụng…', wrap=True)
        detected_box.addWidget(self.inventory_note)
        self.inventory_table = make_table(['Ổ', 'Đường dẫn chia sẻ', 'Đã dùng / Tổng', 'Trạng thái'])
        self.inventory_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.inventory_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.inventory_table.setMinimumHeight(82)
        self.inventory_table.setMaximumHeight(160)
        self.inventory_table.hide()
        detected_box.addWidget(self.inventory_table)
        layout.addWidget(detected)
        managed, managed_box = surface()
        row = QHBoxLayout()
        row.addWidget(label('Ổ mạng do MyNas quản lý', 'sectionTitle'), 1)
        self.drive_count = label('0 ổ')
        row.addWidget(self.drive_count)
        managed_box.addLayout(row)
        self.drive_table = make_table(['Tên', 'Ổ', 'Đường dẫn SMB', 'Tự kết nối', 'Trạng thái', 'Thao tác'])
        self.drive_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.drive_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.drive_table.setColumnWidth(5, 146)
        self.drive_table.verticalHeader().setDefaultSectionSize(46)
        self.drive_stack = QStackedWidget()
        self.drive_stack.addWidget(empty_state('drive', 'Chưa cấu hình ổ mạng', 'Thêm ổ NAS để chọn ký tự ổ, lưu kết nối và tự kết nối lại.', ('+ Thêm ổ', self.add_drive)))
        self.drive_stack.addWidget(self.drive_table)
        managed_box.addWidget(self.drive_stack, 1)
        self.drive_actions = QWidget()
        actions = QVBoxLayout(self.drive_actions)
        actions.setContentsMargins(0,0,0,0)
        actions.setSpacing(6)
        self.drive_toggle, _, _ = action_row(actions, [('Kết nối', self.toggle_selected_drive), ('Mở ổ', self.open_selected), ('Pushd', self.pushd_selected)])
        self.drive_auto, = action_row(actions, [('Bật tự kết nối', self.toggle_drive)])
        self.drive_table.itemSelectionChanged.connect(self.refresh_drive_actions)
        managed_box.addWidget(self.drive_actions)
        layout.addWidget(managed, 1)
        layout.addWidget(label('Windows cần truy cập được NAS qua LAN hoặc Tailscale hệ thống. Ổ mạng phát hiện sẵn được hiển thị chỉ đọc; thêm ổ trong MyNas để quản lý tự động.', 'tip', True))
        return page

    def make_sync(self):
        page, layout = page_layout()
        heading(layout, 'Đồng bộ thư mục', 'Giữ dữ liệu trên máy tính và NAS nhất quán, bảo vệ tệp khi xung đột.', ('+ Thêm tác vụ', self.add_task))
        grid = QHBoxLayout()
        self.sync_metrics = {}
        for key, title, desc, kind in [
            ('count', 'Tổng tác vụ', 'Đã tạo', 'folder'),
            ('active', 'Tự động', 'Đã bật lịch', 'sync'),
            ('warnings', 'Cần kiểm tra', 'Tác vụ có lỗi / xung đột', 'activity')]:
            frame, value = metric_card(title, desc, kind)
            self.sync_metrics[key] = value
            grid.addWidget(frame,1)
        layout.addLayout(grid)
        managed, managed_box = surface()
        managed_box.addWidget(label('Danh sách đồng bộ', 'sectionTitle'))
        self.sync_table = make_table(['Tên tác vụ', 'Thư mục máy', 'Thư mục NAS', 'Chế độ / lịch', 'Trạng thái', 'Thao tác'])
        self.sync_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.sync_table.setColumnWidth(5, 146)
        self.sync_table.verticalHeader().setDefaultSectionSize(46)
        self.sync_stack = QStackedWidget()
        self.sync_stack.addWidget(empty_state('sync', 'Chưa có tác vụ đồng bộ', 'Chọn một thư mục trên máy và thư mục NAS, ví dụ D:\\IOT và thư mục IOT trên máy chủ.', ('+ Tạo tác vụ đầu tiên', self.add_task)))
        self.sync_stack.addWidget(self.sync_table)
        managed_box.addWidget(self.sync_stack, 1)
        self.sync_actions = QWidget()
        actions = QVBoxLayout(self.sync_actions)
        actions.setContentsMargins(0,0,0,0)
        self.sync_now, self.sync_auto = action_row(actions, [('Đồng bộ ngay', self.run_selected), ('Bật lịch', self.toggle_task)])
        self.sync_cancel = button('Dừng đồng bộ', self.cancel_sync, 'danger')
        self.sync_cancel.setEnabled(False)
        actions.addWidget(self.sync_cancel)
        self.sync_table.itemSelectionChanged.connect(self.refresh_sync_actions)
        self.sync_detail = QTextEdit()
        self.sync_detail.setReadOnly(True)
        self.sync_detail.setMaximumHeight(108)
        actions.addWidget(self.sync_detail)
        managed_box.addWidget(self.sync_actions)
        self.sync_table.itemSelectionChanged.connect(self.show_detail)
        layout.addWidget(managed,1)
        layout.addWidget(label('Chế độ an toàn: không truyền thao tác xóa, không ghi đè khi cả hai bản thay đổi. Tệp đã xóa một phía có thể được phục hồi từ phía còn lại.', 'tip', True))
        return page

    def refresh_inventory(self):
        if self.stopped or self.inventory_pending:
            return
        self.inventory_pending = True
        self.inventory_last = time.monotonic()
        out = self.inventory_queue
        def collect():
            try:
                out.put((True, windows_inventory()))
            except Exception:
                out.put((False, []))
        threading.Thread(target=collect, daemon=True, name='mynas-drive-inventory').start()

    def render_inventory(self):
        self.inventory_note.setText(f'Phát hiện {len(self.inventory)} ổ mạng. Danh sách chỉ đọc.' if self.inventory else 'Chưa phát hiện ổ mạng Windows.')
        self.inventory_table.setVisible(bool(self.inventory))
        fill(self.inventory_table, [(letter, target, human(used) + ' / ' + human(total) if total else '—', 'Đang truy cập' if total else 'Chưa truy cập được') for letter,target,total,used in self.inventory])
        self.storage_summary.setText('Dung lượng theo các ổ Windows đang kết nối.' if self.inventory else 'Chưa có ổ mạng Windows để đo dung lượng. Thêm ổ hoặc kết nối NAS trước.')
        while self.storage_rows.count():
            item = self.storage_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for letter,target,total,used in self.inventory[:3]:
            row = QWidget()
            box = QVBoxLayout(row)
            box.setContentsMargins(0,0,0,0)
            box.setSpacing(3)
            bar_title = QHBoxLayout()
            text = label(letter + '  ' + target, 'metricLabel')
            text.setToolTip(target)
            text.setWordWrap(True)
            bar_title.addWidget(text,1)
            bar_title.addWidget(label(human(used) + ' / ' + human(total) if total else '—'))
            box.addLayout(bar_title)
            if total:
                bar = QProgressBar()
                bar.setRange(0,100)
                bar.setValue(int(100*used/total))
                bar.setTextVisible(False)
                bar.setToolTip(f'Còn trống: {human(total-used)}')
                box.addWidget(bar)
            self.storage_rows.addWidget(row)
        if len(self.inventory)>3:
            self.storage_rows.addWidget(label(f'Và {len(self.inventory)-3} ổ khác trong trang Ổ mạng.'))

    def row_action(self, table, records, item_id, callback):
        # Resolve by stable ID, not current selection or stale row number.
        for index, item in enumerate(records):
            if item['id'] == item_id:
                table.selectRow(index)
                callback()
                return
        self.window.notify('Cấu hình này không còn tồn tại.')

    def update_config_actions(self):
        for table, items, edit, remove in (
                (self.drive_table, self.drives, self.edit_drive, self.remove_drive),
                (self.sync_table, self.tasks, self.edit_task, self.remove_task)):
            for index, item in enumerate(items):
                if index >= table.rowCount():
                    continue
                cell = table.cellWidget(index, 5)
                if cell is None or cell.property('recordId') != item['id']:
                    cell = QWidget()
                    cell.setProperty('recordId', item['id'])
                    row = QHBoxLayout(cell)
                    row.setContentsMargins(4, 3, 4, 3)
                    row.setSpacing(4)
                    for name, action, variant in (('Sửa', edit, 'secondary'), ('Xóa', remove, 'danger')):
                        control = button(name, lambda _checked=False, t=table, rs=items, key=item['id'], fn=action: self.row_action(t,rs,key,fn), variant)
                        control.setToolTip(('Chỉnh sửa ' if name == 'Sửa' else 'Xóa cấu hình ') + item['name'])
                        control.setMinimumWidth(60)
                        row.addWidget(control)
                    table.setCellWidget(index, 5, cell)
                cell.setEnabled(not self.busy and not self._editing)

    def selected_drive_is_mapped(self, item):
        for letter,target,total,_ in self.inventory:
            if letter == item.get('letter') and target.casefold() == item['path'].casefold():
                return True
        return self.status.get(item['id'],'').startswith(('Đã kết nối','Đang truy cập'))

    def refresh_drive_actions(self):
        if not hasattr(self,'drive_toggle'):
            return
        row = self.drive_table.currentRow()
        item = self.drives[row] if 0 <= row < len(self.drives) else None
        self.drive_toggle.setText('Ngắt ổ' if item and self.selected_drive_is_mapped(item) else 'Kết nối')
        self.drive_auto.setText('Tắt tự kết nối' if item and item.get('auto') else 'Bật tự kết nối')
        for control in (self.drive_toggle,self.drive_auto):
            control.setEnabled(bool(item) and not self.busy and not self._editing)

    def refresh_sync_actions(self):
        if not hasattr(self,'sync_auto'):
            return
        row = self.sync_table.currentRow()
        item = self.tasks[row] if 0 <= row < len(self.tasks) else None
        self.sync_auto.setText('Tắt lịch' if item and item.get('auto') else 'Bật lịch')
        self.sync_now.setEnabled(bool(item) and not self.busy and not self._editing)
        self.sync_auto.setEnabled(bool(item) and not self._editing)
        can_cancel = bool(self.busy and self.sync_cancel_event is not None)
        self.sync_cancel.setVisible(can_cancel)
        self.sync_cancel.setEnabled(can_cancel)

    def toggle_selected_drive(self):
        if self.drive_toggle.text() == 'Ngắt ổ':
            self.unmap_selected()
        else:
            self.map_selected()

    def drive_status(self, item):
        latest = self.status.get(item['id'], 'Chưa kiểm tra')
        if latest.startswith(('Đang chạy','Lỗi')):
            return latest
        # The OS mapping can remain accessible after the in-app NAS session is
        # manually disconnected. Report the read-only inventory truthfully.
        letter = item.get('letter','')
        for actual, target, total, _ in self.inventory:
            if actual == letter and target.casefold() == item['path'].casefold():
                if total is not None:
                    return 'Đang truy cập · ' + letter + ' (Windows)'
                return 'Mất kết nối · ' + letter
        return latest

    def refresh(self):
        fill(self.drive_table, [(d['name'], d.get('letter', 'Auto'), d['path'],
            'Bật' if d.get('auto') else 'Tắt', self.drive_status(d), '') for d in self.drives])
        modes = {'both':'Hai chiều', 'upload':'Máy → NAS', 'download':'NAS → Máy'}
        fill(self.sync_table, [(t['name'], t['local'], t['remote'],
            modes.get(t['mode'], '?') + (' · ' + str(t['minutes']) + ' phút' if t.get('auto') else ' · Thủ công'),
            self.status.get(t['id'], 'Chưa chạy'), '') for t in self.tasks])
        self.drive_stack.setCurrentIndex(int(bool(self.drives)))
        self.drive_actions.setVisible(bool(self.drives))
        self.drive_count.setText(f'{len(self.drives)} ổ')
        self.sync_stack.setCurrentIndex(int(bool(self.tasks)))
        self.sync_actions.setVisible(bool(self.tasks))
        self.update_config_actions()
        self.refresh_drive_actions()
        self.refresh_sync_actions()
        auto = sum(bool(t.get('auto')) for t in self.tasks)
        online = self.window.connected and not self.window._system_route_lost
        self.metrics['server'].setText('Online' if online else 'Offline')
        self.metrics['server'].setToolTip(self.window.active_host or 'Chưa kết nối phiên MyNas')
        badge = self.window.summary
        if badge.property('online') != online:
            badge.setProperty('online', online)
            badge.style().unpolish(badge)
            badge.style().polish(badge)
        self.metrics['drives'].setText(str(len(self.inventory)))
        self.metrics['tasks'].setText(f"{auto} / {len(self.tasks)}")
        self.sync_metrics['count'].setText(str(len(self.tasks)))
        self.sync_metrics['active'].setText(str(auto))
        self.sync_metrics['warnings'].setText(str(sum(self.status.get(t['id'], '').startswith(('Lỗi','Cần xem lại')) for t in self.tasks)))
        if self.results:
            last = list(self.results.values())[-1]
            self.metrics['speed'].setText(human(last['bytes'] / last['seconds']) + '/s')
        self.throughput.set_samples(self.samples)
        activity = '\n'.join(reversed(self.events)) or 'Chưa có hoạt động. Tạo tác vụ hoặc kết nối ổ mạng để bắt đầu.'
        if self.activity.toPlainText() != activity:
            self.activity.setPlainText(activity)
        self.show_detail()

    def show_detail(self):
        idx = self.sync_table.currentRow()
        if not 0 <= idx < len(self.tasks):
            self.sync_detail.setPlainText('Chọn tác vụ để xem kết quả.')
            return
        task = self.tasks[idx]
        result = self.results.get(task['id'])
        if not result:
            detail = self.status.get(task['id'], 'Chưa chạy.')
            try:
                record = load_json(self.sync_runs_path, {}).get('runs', {}).get(task['id'], {})
            except (OSError, ValueError, AttributeError):
                record = {}
            if isinstance(record, dict) and record.get('error'):
                detail += '\nGiai đoạn: ' + str(record.get('phase', '')) + '\n' + str(record['error'])
            if self.sync_detail.toPlainText() != detail:
                self.sync_detail.setPlainText(detail)
            return
        lines = [f"Đã quét {result['scanned']} tệp · Sao chép {result['files']} · {human(result['bytes'])}",
                 f"Tải lên {human(result['upload'])} · Tải xuống {human(result['download'])} · {result['seconds']:.1f}s",
                 f"Xung đột: {len(result['conflicts'])} · Lỗi: {len(result['errors'])}"]
        lines += ['Xung đột: ' + x for x in result['conflicts'][:20]]
        lines += result['errors'][:20]
        self.sync_detail.setPlainText('\n'.join(lines))

    def choose(self, table, records):
        i = table.currentRow()
        if not 0 <= i < len(records):
            self.window.notify('Chọn một mục trước.')
            return None
        return records[i]

    def can_edit(self):
        if self.busy or self._editing:
            self.window.notify('Chờ tác vụ hiện tại hoàn tất.')
            return False
        return True

    def dialog(self, title):
        d = QDialog(self.window)
        d.setWindowTitle(title)
        d.setMinimumWidth(500)
        form = QFormLayout(d)
        return d, form

    def buttons(self, d, form):
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(d.accept)
        buttons.rejected.connect(d.reject)
        form.addRow(buttons)
        self._editing = True
        self.update_config_actions()
        try:
            return d.exec() == QDialog.DialogCode.Accepted
        finally:
            self._editing = False
            self.update_config_actions()

    def can_reuse_nas_session(self, path, scope):
        try:
            host = unc_path(path, share_only=True)[2:].split(chr(92),1)[0]
        except ValueError:
            return False
        return (self.window.connected and not self.window.active_remote and
                self.window.active_host == host and
                self.window._active_system_scope == scope and
                bool(scope) == vpn.is_tailnet_ip(host))

    def nas_connected(self):
        pending = False
        for item in self.drives:
            if item.get('use_nas_session') and item.get('auto') and self.can_reuse_nas_session(item['path'], item.get('vpn_scope','')):
                self.last_due.pop(item['id'], None)
                pending = True
        if pending and not self.stopped:
            QTimer.singleShot(0, self.tick)

    def add_drive(self):
        self.configure_drive()

    def edit_drive(self):
        item = self.choose(self.drive_table, self.drives)
        if item:
            self.configure_drive(item)

    def configure_drive(self, existing=None):
        if not self.can_edit():
            return
        old = dict(existing or {})
        d, form = self.dialog('Chỉnh sửa ổ mạng' if existing is not None else 'Thêm ổ mạng')
        name = QLineEdit(old.get('name','NAS'))
        path = QLineEdit('\\\\' + display_host(self.window.active_host or self.window.host.currentText().strip()) + '\\DANGKHOA')
        letter = QComboBox()
        letter.addItems(['Auto', 'Random'] + [chr(i) + ':' for i in range(68, 91)])
        if existing is not None:
            path.setText(old['path'])
            letter.setCurrentText(old.get('letter','Auto'))
        user = QLineEdit(old.get('user',self.window.user.text()))
        password = QLineEdit()
        if existing is not None and old.get('remember'):
            password.setPlaceholderText('Để trống để giữ mật khẩu đã lưu nếu tài khoản không đổi')
        password.setEchoMode(QLineEdit.EchoMode.Password)
        use_current = QCheckBox('Dùng phiên SMB MyNas đang kết nối (khuyên dùng)')
        remember = QCheckBox('Lưu mật khẩu vào Windows Credential Manager')
        auto = QCheckBox('Tự kết nối lại (khi MyNas đang chạy)')
        def available():
            try:
                target = unc_path(path.text(), share_only=True)
                scope = vpn.unc_scope(target, self.window._system_state)
                return self.can_reuse_nas_session(target, scope)
            except (ValueError, OSError):
                return False
        def mode_changed(checked):
            user.setEnabled(not checked)
            password.setEnabled(not checked)
            remember.setEnabled(not checked)
            if checked:
                password.clear()
                remember.setChecked(False)
        def path_changed(_):
            password.clear()
            enabled = available()
            use_current.setEnabled(enabled)
            use_current.setChecked(enabled)
            mode_changed(enabled)
        use_current.toggled.connect(mode_changed)
        path.textChanged.connect(path_changed)
        user.textChanged.connect(password.clear)
        path_changed(path.text())
        if existing is not None:
            use_current.setEnabled(available() or bool(old.get('use_nas_session')))
            use_current.setChecked(bool(old.get('use_nas_session')))
            mode_changed(use_current.isChecked())
            remember.setChecked(bool(old.get('remember')) and not use_current.isChecked())
            auto.setChecked(bool(old.get('auto')))
        form.addRow('Tên hiển thị', name); form.addRow('Chia sẻ SMB', path)
        form.addRow('Ký tự ổ', letter); form.addRow('Tài khoản (hoặc để trống)', user)
        form.addRow('Mật khẩu', password); form.addRow(use_current); form.addRow(remember); form.addRow(auto)
        if not self.buttons(d, form):
            return
        try:
            target = unc_path(path.text(), share_only=True)
            if any(item is not existing and item['path'].casefold() == target.casefold() for item in self.drives):
                raise ValueError('Chia sẻ này đã có cấu hình.')
            new_letter = letter.currentText()
            if new_letter.endswith(':') and any(item is not existing and item.get('letter','').upper() == new_letter for item in self.drives):
                raise ValueError('Ký tự ổ đã được dùng bởi cấu hình khác.')
            same_target = bool(old) and old['path'].casefold() == target.casefold()
            scope = old.get('vpn_scope','') if same_target else vpn.unc_scope(target, self.window._system_state)
            item = {'id': old.get('id') or uuid.uuid4().hex, 'name': name.text().strip() or 'NAS',
                    'path': target, 'letter': letter.currentText(), 'user': user.text().strip(),
                    'auto': auto.isChecked(), 'remember': remember.isChecked(),
                    'vpn_scope': scope,
                    'use_nas_session': use_current.isChecked()}
            if item['use_nas_session']:
                if not self.can_reuse_nas_session(target,scope) and not (same_target and old.get('use_nas_session')):
                    raise ValueError('Kết nối NAS trước khi chọn dùng phiên SMB hiện tại.')
                item['user'] = old.get('user','') if same_target else ''
                item['remember'] = bool(old.get('remember')) if same_target else False
            same_credential = same_target and old.get('user','') == item['user']
            if not item['use_nas_session'] and item['remember'] and not password.text() and not (same_credential and old.get('remember')):
                raise ValueError('Nhập mật khẩu để lưu tài khoản mới.')
            if existing is not None:
                changed_login = (bool(old.get('use_nas_session')) != item['use_nas_session'] or
                    (not item['use_nas_session'] and (not same_credential or bool(password.text()))))
                if not same_target or old['letter'] != item['letter'] or changed_login:
                    self.apply_drive_edit(existing,item,password.text())
                    return
                existing.update(item)
                self.last_due.pop(item['id'], None)
                self.status[item['id']] = 'Đã lưu cấu hình'
                self.save()
                self.refresh()
                self.window.notify('Đã cập nhật ổ mạng, không cần ngắt kết nối.')
                return
            if not item['use_nas_session'] and item['remember'] and password.text():
                self.vault.save(item['path'], item['user'], password.text())
            self.drives.append(item)
            self.save()
            self.refresh()
            self.map_drive(item, password.text())
        except Exception as e:
            self.window.notify(str(e))

    def apply_drive_edit(self, existing, updated, password):
        # Prepare credentials and validate both routes before disconnecting.
        # No passwords are serialized in the configuration or passed to a shell.
        old = dict(existing)
        new = dict(updated)
        def credentials(item, explicit=''):
            if item.get('use_nas_session'):
                return '', ''
            secret = explicit or (self.vault.load(item['path'], item['user']) if item.get('remember') else '')
            return item['user'], secret
        def work():
            old_letter = old.get('letter','')
            mapped = mapped_target(old_letter) if old_letter.endswith(':') else ''
            if mapped and mapped.casefold() != old['path'].casefold():
                raise ValueError('Ổ cũ đã trỏ đến đường dẫn khác. Không thay đổi cấu hình.')
            if mapped:
                old_path = vpn.check_unc(old['path'],old.get('vpn_scope',''))
                new_path = vpn.check_unc(new['path'],new.get('vpn_scope',''))
                if new.get('use_nas_session') and not os.path.isdir(new_path):
                    raise OSError('Phiên NAS không truy cập được chia sẻ mới; giữ nguyên ổ cũ.')
            else:
                old_path,new_path = old['path'],new['path']
            old_user,old_password = credentials(old) if mapped else ('','')
            new_user,new_password = credentials(new,password) if mapped else ('','')
            def connection(item,path,user,secret):
                return {'path':path,'letter':item['letter'],'user':user,'password':secret,
                        'persistent':bool(item.get('auto') and not item.get('vpn_scope') and not item.get('use_nas_session'))}
            def commit(letter):
                record = dict(new,letter=letter)
                secret_changed = bool(not record.get('use_nas_session') and record.get('remember') and password)
                prior = self.vault.load(record['path'],record['user']) if secret_changed else ''
                try:
                    if secret_changed:
                        self.vault.save(record['path'],record['user'],password)
                    save_json(self.config,{'drives':[record if d['id']==old['id'] else dict(d) for d in self.drives],
                                           'tasks':[dict(t) for t in self.tasks]})
                except Exception:
                    if secret_changed:
                        if prior:
                            self.vault.save(record['path'],record['user'],prior)
                        else:
                            self.vault.forget(record['path'],record['user'])
                    raise
            return replace_drive_mapping(connection(old,old_path,old_user,old_password),
                connection(new,new_path,new_user,new_password),commit)
        def done(result):
            existing.update(new,letter=result['letter'])
            self.inventory = [r for r in self.inventory if r[0] not in (old['letter'],existing['letter'])]
            self.last_due[existing['id']] = time.monotonic()
            self.status[existing['id']] = ('Đã kết nối · '+result['letter'] if result['reconnected'] else 'Đã lưu cấu hình')
            self.window.background_changed.emit()
            self.render_inventory()
            self.log(existing['name']+' — '+self.status[existing['id']])
            self.window.notify('Đã cập nhật và kết nối lại ổ mạng.' if result['reconnected'] else 'Đã lưu cấu hình; ổ vẫn đang ngắt.')
            if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
                self.refresh_inventory()
        self.last_due[existing['id']] = time.monotonic()
        self.work(existing,work,done)

    def work(self, item, callback, success, failure=None):
        if self.busy or self.stopped or self._editing:
            return
        self.busy = True
        self.status[item['id']] = 'Đang chạy…'
        self.refresh()
        def done(result):
            self.busy = False
            success(result)
        def fail(message):
            self.busy = False
            if failure is not None:
                failure(message)
                return
            self.status[item['id']] = 'Lỗi: ' + message
            self.log(item['name'] + ' — ' + message)
        if self.window.run_job(callback, done, fail) is None:
            self.busy = False

    def map_drive(self, item, password=None):
        if self.busy:
            return
        self.last_due[item['id']] = time.monotonic()
        use_session = bool(item.get('use_nas_session'))
        if use_session and not self.can_reuse_nas_session(item['path'],item.get('vpn_scope','')):
            self.status[item['id']] = 'Chờ kết nối NAS đúng phiên'
            self.refresh()
            return
        user = '' if use_session else item['user']
        try:
            if use_session:
                password = ''
            elif password is None:
                password = self.vault.load(item['path'], item['user']) if item.get('remember') else ''
        except Exception as e:
            self.window.notify(str(e))
            return
        def success(letter):
            item['letter'] = letter
            self.status[item['id']] = 'Đã kết nối · ' + letter
            self.save()
            self.log(item['name'] + ' — đã kết nối ' + letter)
            if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
                self.refresh_inventory()
        def connect():
            target = vpn.check_unc(item['path'], item.get('vpn_scope',''))
            # A null user/password reuses the verified Windows SMB session.
            # Never retry with another account unless the user selects reuse.
            if use_session and not os.path.isdir(target):
                raise OSError('Phiên SMB MyNas không còn truy cập được chia sẻ. Kết nối lại NAS.')
            return connect_drive(target, item['letter'], user, password,
                persistent=item.get('auto', False) and not item.get('vpn_scope') and not use_session)
        self.work(item, connect, success)

    def map_selected(self):
        item = self.choose(self.drive_table, self.drives)
        if item and self.can_edit():
            if (not item.get('use_nas_session') and
                    self.can_reuse_nas_session(item['path'],item.get('vpn_scope','')) and
                    ('1219' in self.status.get(item['id'],'') or
                     item.get('user','').casefold() != self.window.profile.get('user','').casefold())):
                if QMessageBox.question(self.window, 'Dùng phiên NAS đang kết nối',
                        'Windows không cho dùng hai tài khoản SMB với cùng máy chủ. Dùng phiên SMB MyNas hiện tại cho ổ này? Tài khoản đã lưu cũ được giữ nguyên nhưng không sử dụng.') != QMessageBox.StandardButton.Yes:
                    return
                item['use_nas_session'] = True
                self.save()
            if item.get('use_nas_session') and not self.can_reuse_nas_session(item['path'],item.get('vpn_scope','')):
                if self.drive_status(item).startswith('Đang truy cập'):
                    self.window.notify('Ổ Windows đang truy cập được. Phiên duyệt tệp MyNas hiện chưa kết nối.')
                else:
                    self.window.notify('Kết nối NAS đúng hồ sơ trước để dùng phiên SMB cho ổ này.')
                self.refresh()
                return
            self.map_drive(item)

    def open_selected(self):
        item = self.choose(self.drive_table, self.drives)
        if item:
            def checked_open():
                path = vpn.check_unc(item['path'], item.get('vpn_scope',''))
                letter = item['letter']
                # A drive letter may have been reassigned by another program.
                if letter.endswith(':') and mapped_target(letter).casefold() == path.casefold():
                    return letter + chr(92)
                return path
            self.window.run_job(checked_open, lambda path: os.startfile(path))

    def pushd_selected(self):
        item = self.choose(self.drive_table, self.drives)
        if item:
            self.window.run_job(lambda: vpn.check_unc(item['path'], item.get('vpn_scope','')), open_pushd)

    def unmap_selected(self):
        item = self.choose(self.drive_table, self.drives)
        if item and self.can_edit():
            def success(_):
                item['auto'] = False
                self.status[item['id']] = 'Đã ngắt'
                self.inventory = [r for r in self.inventory if not (r[0] == item['letter'] and r[1].casefold() == item['path'].casefold())]
                self.render_inventory()
                self.save()
                self.log(item['name'] + ' — đã ngắt ổ')
                if os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
                    self.refresh_inventory()
            self.work(item, lambda: disconnect_drive(item['letter'], item['path']), success)

    def toggle_drive(self):
        item = self.choose(self.drive_table, self.drives)
        if item and self.can_edit():
            item['auto'] = not item.get('auto')
            self.last_due.pop(item['id'], None)
            self.save(); self.refresh()

    def confirm_remove(self, title, message):
        self._editing = True
        self.update_config_actions()
        try:
            return QMessageBox.question(self.window, title, message) == QMessageBox.StandardButton.Yes
        finally:
            self._editing = False
            self.update_config_actions()

    def remove_drive(self):
        item = self.choose(self.drive_table, self.drives)
        if item and self.can_edit() and self.confirm_remove('Xóa cấu hình',
                'Chỉ bỏ cấu hình trong MyNas, không ngắt ổ Windows hay xóa dữ liệu. Tiếp tục?'):
            self.drives.remove(item)
            if item.get('remember'):
                try:
                    self.vault.forget(item['path'], item['user'])
                except Exception as e:
                    self.window.notify(str(e))
            self.save(); self.refresh()

    def add_task(self):
        self.configure_task()

    def edit_task(self):
        item = self.choose(self.sync_table, self.tasks)
        if item:
            self.configure_task(item)

    def configure_task(self, existing=None):
        if not self.can_edit():
            return
        old = dict(existing or {})
        d, form = self.dialog('Chỉnh sửa tác vụ đồng bộ' if existing is not None else 'Thêm tác vụ đồng bộ')
        name = QLineEdit(old.get('name','IOT'))
        local = QLineEdit(old.get('local',''))
        browse = QPushButton('Chọn thư mục…')
        def pick():
            value = QFileDialog.getExistingDirectory(d, 'Thư mục trên máy', local.text())
            if value:
                local.setText(ntpath.normpath(value))
        browse.clicked.connect(pick)
        row = QHBoxLayout(); row.addWidget(local); row.addWidget(browse)
        remote = QLineEdit('\\\\' + display_host(self.window.active_host or self.window.host.currentText().strip()) + '\\DANGKHOA\\HDD\\IOT')
        mode = QComboBox(); mode.addItems(['Hai chiều', 'Máy → NAS', 'NAS → Máy'])
        minutes = QSpinBox(); minutes.setRange(1, 1440); minutes.setValue(5); minutes.setSuffix(' phút')
        excludes = QLineEdit(DEFAULT_EXCLUDES)
        auto = QCheckBox('Tự động theo lịch khi MyNas chạy nền')
        if existing is not None:
            remote.setText(old['remote'])
            mode.setCurrentIndex(['both','upload','download'].index(old['mode']))
            minutes.setValue(old['minutes'])
            excludes.setText(old.get('excludes',DEFAULT_EXCLUDES))
            auto.setChecked(bool(old.get('auto')))
        form.addRow('Tên', name); form.addRow('Thư mục máy', row); form.addRow('Thư mục NAS', remote)
        form.addRow('Chế độ', mode); form.addRow('Chu kỳ', minutes); form.addRow('Loại trừ (;)', excludes)
        form.addRow(auto)
        if not self.buttons(d, form):
            return
        try:
            a = ntpath.normpath(local.text().strip())
            b = unc_path(remote.text())
            drive, tail = ntpath.splitdrive(a)
            if len(drive) != 2 or not tail.startswith('\\') or tail == '\\' or not Path(a).is_dir():
                raise ValueError('Chọn thư mục cục bộ đã tồn tại, không chọn cả ổ đĩa.')
            # Prevent overlapping jobs from modifying the same subtree.
            def overlaps(x, y):
                x, y = ntpath.normcase(x), ntpath.normcase(y)
                return x == y or x.startswith(y.rstrip('\\')+'\\') or y.startswith(x.rstrip('\\')+'\\')
            if any(t is not existing and (overlaps(a, t['local']) or overlaps(b, t['remote'])) for t in self.tasks):
                raise ValueError('Đường dẫn trùng hoặc lồng với tác vụ hiện có.')
            same_remote = bool(old) and ntpath.normcase(b) == ntpath.normcase(old['remote'])
            scope = old.get('vpn_scope','') if same_remote else vpn.unc_scope(b, self.window._system_state)
            same_pair = same_remote and ntpath.normcase(a) == ntpath.normcase(old['local'])
            item = {'id': old['id'] if same_pair else uuid.uuid4().hex, 'name': name.text().strip() or 'Đồng bộ',
                'local': a, 'remote': b, 'mode': ['both','upload','download'][mode.currentIndex()],
                'minutes': minutes.value(), 'excludes': excludes.text(), 'auto': auto.isChecked(),
                'vpn_scope': scope}
            if existing is None:
                self.tasks.append(item)
            else:
                # Changed endpoints need a fresh baseline. Keep old data and pause auto sync.
                if not same_pair:
                    item['auto'] = False
                existing.update(item)
                self.last_due.pop(old['id'], None)
                self.results.pop(old['id'], None)
                self.status.pop(old['id'], None)
                self.last_due[item['id']] = time.monotonic()
                self.status[item['id']] = 'Đã lưu cấu hình' if same_pair else 'Đã đổi thư mục · kiểm tra rồi bật lịch'
            self.save(); self.refresh()
            if existing is not None and not same_pair:
                self.window.notify('Đã đổi thư mục đồng bộ. Lịch tự động đã tạm tắt để bạn kiểm tra; dữ liệu cũ được giữ nguyên.')
        except (OSError, ValueError) as e:
            self.window.notify(str(e))

    def run_selected(self):
        item = self.choose(self.sync_table, self.tasks)
        if item:
            self.run_sync(item)

    def run_sync(self, item):
        if self.busy or self.stopped or self._editing:
            return
        self.last_due[item['id']] = time.monotonic()
        state = self._sync_state_path(item['id'])
        cancel = threading.Event()
        self.sync_cancel_event = cancel
        self.sync_task_id = item['id']
        self._sync_last_saved = 0.0
        self._save_sync_run(item, 'running', 'preflight', {'files': 0, 'bytes': 0})
        phase_state = {'phase': 'preflight', 'files': 0, 'bytes': 0}
        progress_emit = {'phase': '', 'at': 0.0}
        def progress(update):
            update = dict(update)
            phase_state.update({key: update[key] for key in ('phase', 'files', 'bytes') if key in update})
            now = time.monotonic()
            if update.get('phase') != progress_emit['phase'] or now - progress_emit['at'] >= 0.5:
                progress_emit.update({'phase': update.get('phase', ''), 'at': now})
            else:
                return
            update['task_id'] = item['id']
            self.sync_progress.emit(update)
        def run():
            progress({'phase': 'preflight', 'files': 0, 'bytes': 0})
            remote = vpn.check_unc(unc_path(item['remote']), item.get('vpn_scope',''))
            return sync_pair(item['local'], remote, state, item['mode'], item['excludes'], progress, cancel)
        def success(result):
            self._save_sync_run(item, 'complete', 'finished', {'files': result['scanned'], 'bytes': result['bytes'], 'conflicts': len(result['conflicts']), 'errors': len(result['errors'])})
            self.results.pop(item['id'], None)
            self.results[item['id']] = result
            self.samples = (self.samples + [result['bytes'] / result['seconds']])[-12:]
            warnings = len(result['conflicts']) + len(result['errors'])
            self.status[item['id']] = ('Cần xem lại' if warnings else 'Hoàn tất') + ' · ' + stamp()
            self.log(f"{item['name']} — {result['files']} tệp, {human(result['bytes'])}, {warnings} cảnh báo")
            self.sync_cancel_event = None
            self.sync_task_id = ''
            self.refresh_sync_actions()
        def failed(message):
            cancelled = cancel.is_set()
            status = 'cancelled' if cancelled else 'error'
            self._save_sync_run(item, status, phase_state['phase'], phase_state, error=message)
            self.status[item['id']] = ('Đã hủy đồng bộ' if cancelled else 'Lỗi: ' + message)
            self.log(item['name'] + (' — đã hủy đồng bộ an toàn' if cancelled else ' — lỗi: ' + message))
            self.sync_cancel_event = None
            self.sync_task_id = ''
            self.refresh_sync_actions()
        self.work(item, run, success, failed)

    def toggle_task(self):
        item = self.choose(self.sync_table, self.tasks)
        if item and not self._editing:
            item['auto'] = not item.get('auto')
            self.last_due.pop(item['id'], None)
            self.save(); self.refresh()

    def remove_task(self):
        item = self.choose(self.sync_table, self.tasks)
        if item and self.can_edit() and self.confirm_remove('Xóa tác vụ',
                'Bỏ lịch đồng bộ, không xóa tệp máy tính hoặc NAS. Tiếp tục?'):
            self.tasks.remove(item)
            self.save()
            state = self.directory / 'sync-state' / (item['id'] + '.json')
            state.unlink(missing_ok=True)
            self.refresh()

    def tick(self):
        if self.stopped:
            return
        try:
            ok, rows = self.inventory_queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.inventory_pending = False
            if ok:
                self.inventory = rows
                self.render_inventory()
            else:
                self.inventory_note.setText('Chưa đọc được danh sách ổ mạng Windows.')
                self.storage_summary.setText('Chưa cập nhật được dung lượng.')
        now = time.monotonic()
        if os.environ.get('QT_QPA_PLATFORM') != 'offscreen' and now - self.inventory_last >= 45:
            self.refresh_inventory()
        self.refresh()
        if self.busy or self._editing:
            return
        for item in self.drives:
            if item.get('auto') and now - self.last_due.get(item['id'], -1e9) >= 60:
                self.map_drive(item)
                return
        for item in self.tasks:
            if item.get('auto') and now - self.last_due.get(item['id'], -1e9) >= item['minutes'] * 60:
                self.run_sync(item)
                return
