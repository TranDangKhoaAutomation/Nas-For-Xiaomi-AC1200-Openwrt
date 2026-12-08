import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter, QPdfWriter, QPixmap
from PySide6.QtWidgets import QApplication, QInputDialog

import files_ui
from files_ui import FilesWidget, _Preview, _child, _object, _safe_name


class FakeClient:
    def __init__(self):
        self.calls = []
        self.on_call = None

    def call(self, method, params=None, timeout=30):
        self.calls.append((method, params or {}, timeout))
        if self.on_call:
            return self.on_call(method, params or {})
        if method == 'mount':
            return {'entries': [{'name': 'folder', 'directory': True, 'size': 0, 'modified': 1},
                                {'name': 'notes.txt', 'directory': False, 'size': 12, 'modified': 2}],
                    'total': 1000, 'available': 400}
        if method == 'list':
            return {'entries': []}
        if method == 'batch_begin':
            return {'id': 'fake-batch'}
        if method in ('batch_end', 'cancel', 'stop_media'):
            return None
        if method == 'transfer':
            return {'done': 0, 'total': 0, 'active': False, 'speed': 0}
        return None


class RemotePathTests(unittest.TestCase):
    def test_child_join_and_rejects_traversal_or_separators(self):
        self.assertEqual(_child('', 'Photos'), 'Photos')
        self.assertEqual(_child('Photos\\2024', 'June'), 'Photos\\2024\\June')
        for value in ('..', '.', 'a/b', 'a\\b', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _child('Photos', value)
        with self.assertRaises(ValueError):
            _safe_name('bad:name')

    def test_decodes_legacy_json_and_native_payload(self):
        self.assertEqual(_object('{"entries":[]}'), {'entries': []})
        self.assertEqual(_object({'entries': []}), {'entries': []})
        self.assertEqual(_object(None), {})

    def test_rejects_windows_invalid_names_and_keeps_valid_spacing(self):
        self.assertEqual(_safe_name(' annual report.txt'), ' annual report.txt')
        for value in ('bad:name', 'bad?.txt', 'name.', 'name '):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _safe_name(value)

    def test_preview_rejects_redirected_origin_without_following_it(self):
        class Redirect:
            closed = False
            def geturl(self): return 'https://example.org/file'
            def close(self): self.closed = True
        response = Redirect()
        with patch.object(files_ui._PREVIEW_OPENER, 'open', return_value=response):
            with self.assertRaises(ValueError):
                files_ui._preview_request('http://127.0.0.1:1234/token/item', timeout=1)
        self.assertTrue(response.closed)
        self.assertTrue(any(isinstance(handler, files_ui.ProxyHandler) and handler.proxies == {}
                            for handler in files_ui._PREVIEW_OPENER.handlers))
        redirect = files_ui._NoRedirect()
        self.assertIsNone(redirect.redirect_request(None, None, 302, 'Found', {}, 'https://example.org/'))


class FilesWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_jobs(self, widget):
        limit = time.monotonic() + 3
        while widget._jobs and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(.005)
        self.app.processEvents()
        self.assertFalse(widget._jobs, 'RPC worker did not finish')

    def test_mount_loads_share_root_and_exposes_metadata(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('192.168.1.2', ['Photos'])
        self.wait_jobs(widget)
        self.assertEqual(widget.share, 'Photos')
        self.assertEqual(widget.path, '')
        self.assertEqual(widget.items.count(), 2)
        self.assertIn('400 B trống', widget.space.text())
        self.assertEqual(client.calls[0][0:2], ('mount', {'share': 'Photos'}))
        widget.close()

    def test_fresh_connection_remounts_same_share_in_new_session(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        self.assertEqual(sum(method == 'mount' for method, _, _ in client.calls), 2)
        widget.close()

    def test_preferred_share_is_selected_and_mounted_once(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos', 'Videos'], 'Videos')
        self.wait_jobs(widget)
        self.assertEqual(widget.share, 'Videos')
        self.assertEqual(widget.share_box.currentText(), 'Videos')
        mounts = [params for method, params, _ in client.calls if method == 'mount']
        self.assertEqual(mounts, [{'share': 'Videos'}])
        widget.close()

    def test_navigation_uses_share_relative_paths(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        first = widget.items.item(0)
        widget._activate(first)
        self.wait_jobs(widget)
        self.assertEqual(widget.path, 'folder')
        self.assertIn(('list', {'path': 'folder'}, 30), client.calls)
        widget.go_up()
        self.wait_jobs(widget)
        self.assertEqual(widget.path, '')
        widget.close()

    def test_disconnect_clears_rows_and_pending_visual_state(self):
        widget = FilesWidget(FakeClient())
        widget.set_connection('nas', ['Data'])
        self.wait_jobs(widget)
        widget.disconnect_view()
        self.assertEqual(widget.items.count(), 0)
        self.assertFalse(widget.has_active_jobs())
        self.assertEqual(widget.status.text(), 'Chưa kết nối')
        widget.close()

    def test_share_change_guard_preserves_active_mount(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos', 'Videos'])
        self.wait_jobs(widget)
        widget.set_busy_guard(lambda: False)
        widget.open_share('Videos')
        self.assertEqual(widget.share, 'Photos')
        self.assertEqual([call for call in client.calls if call[0] == 'mount'], [('mount', {'share': 'Photos'}, 45)])
        widget.close()

    def test_success_emits_active_share_name(self):
        client = FakeClient()
        widget = FilesWidget(client)
        seen = []
        widget.share_changed.connect(seen.append)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        widget.refresh()
        self.wait_jobs(widget)
        self.assertEqual(seen, ['Photos'])
        widget.close()

    def test_same_share_is_not_remounted_while_backup_guard_is_busy(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        widget.set_busy_guard(lambda: False)
        widget.open_share('Photos')
        self.wait_jobs(widget)
        self.assertEqual(sum(method == 'mount' for method, _, _ in client.calls), 1)
        self.assertEqual(sum(method == 'list' for method, _, _ in client.calls), 1)
        widget.close()

    def test_preview_counts_as_active_job_until_dialog_closes(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        preview = widget._new_preview('notes.unknown', {'name': 'notes.unknown'})
        self.assertTrue(widget.has_active_jobs())
        preview.reject()
        self.wait_jobs(widget)
        self.assertFalse(widget.has_active_jobs())
        widget.close()

    def test_backup_guards_block_global_mutations_and_transfers_before_dialogs(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        before = len(client.calls)
        widget.set_operation_guards(can_start_transfer=lambda: False, can_mutate=lambda: False)
        with patch('files_ui.QFileDialog.getOpenFileNames') as upload_dialog, \
                patch.object(QInputDialog, 'getText') as folder_dialog:
            widget.upload()
            widget.create_folder()
            widget.rename_selected()
            widget.delete_selected()
            widget._prepare_transfers([('upload', 'local.bin', 'remote.bin', None)])
        upload_dialog.assert_not_called()
        folder_dialog.assert_not_called()
        self.assertEqual(len(client.calls), before)
        self.assertFalse(widget.upload_button.isEnabled())
        self.assertFalse(widget.new_action.isEnabled())
        self.assertIn('Sao lưu đang chạy', widget.status.text())
        widget.close()

    def test_preferred_share_is_not_reset_by_list_refresh(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos', 'Videos'], 'Videos')
        self.wait_jobs(widget)
        widget.refresh()
        self.wait_jobs(widget)
        self.assertEqual(widget.share, 'Videos')
        self.assertEqual(widget.share_box.currentText(), 'Videos')
        self.assertEqual(sum(method == 'mount' for method, _, _ in client.calls), 1)
        widget.close()

    def test_transfer_polling_has_defined_initial_state(self):
        widget = FilesWidget(FakeClient())
        self.assertFalse(widget._polling)
        widget.close()

    def test_download_uses_requested_final_name_and_cleans_staging_file(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'notes.txt'
            def handle(method, params):
                if method == 'batch_begin': return {'id': 'batch-1'}
                if method == 'download':
                    Path(params['destination']).write_bytes(b'fixture-data')
                    return None
                if method == 'batch_end': return None
                if method == 'transfer': return {'done': 12, 'total': 12, 'active': False, 'speed': 0}
                if method == 'list': return {'entries': []}
                return None
            client.on_call = handle
            widget._prepare_transfers([('download', 'notes.txt', str(target), None)])
            self.wait_jobs(widget)
            self.assertFalse(widget.has_active_jobs())
            self.assertEqual(target.read_bytes(), b'fixture-data')
            self.assertEqual([p.name for p in Path(folder).iterdir()], ['notes.txt'])
        widget.close()

    def test_download_never_overwrites_file_created_during_transfer(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'notes.txt'
            def handle(method, params):
                if method == 'batch_begin': return {'id': 'batch-race'}
                if method == 'download':
                    Path(params['destination']).write_bytes(b'nas-file')
                    target.write_bytes(b'new-local-file')
                    return None
                if method == 'batch_end': return None
                if method == 'list': return {'entries': []}
                return None
            client.on_call = handle
            widget._prepare_transfers([('download', 'notes.txt', str(target), None)])
            self.wait_jobs(widget)
            self.assertEqual(target.read_bytes(), b'new-local-file')
            self.assertEqual([path.name for path in Path(folder).iterdir()], ['notes.txt'])
            self.assertIn('Truyền tệp chưa hoàn tất', widget.status.text())
        widget.close()

    def test_failed_transfer_finishes_batch_and_releases_controls(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        def handle(method, _params):
            if method == 'batch_begin': return {'id': 'batch-2'}
            if method == 'upload': raise RuntimeError('fixture transfer failed')
            if method == 'batch_end': return None
            return None
        client.on_call = handle
        widget._prepare_transfers([('upload', 'local.bin', 'remote.bin', None)])
        self.wait_jobs(widget)
        self.assertFalse(widget.has_active_jobs())
        self.assertIn('batch_end', [method for method, _, _ in client.calls])
        self.assertTrue(widget.refresh_button.isEnabled())
        self.assertIn('Truyền tệp chưa hoàn tất', widget.status.text())
        widget.close()

    def test_batch_begin_failure_releases_busy_state_without_transfer(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        def handle(method, _params):
            if method == 'batch_begin': raise RuntimeError('batch unavailable')
            return None
        client.on_call = handle
        widget._prepare_transfers([('upload', 'local.bin', 'remote.bin', None)])
        self.wait_jobs(widget)
        self.assertFalse(widget.has_active_jobs())
        self.assertNotIn('upload', [method for method, _, _ in client.calls])
        self.assertTrue(widget.refresh_button.isEnabled())
        widget.close()

    def test_cancelled_download_removes_staging_file_and_closes_batch(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        started, cancelled = threading.Event(), threading.Event()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'notes.txt'
            def handle(method, params):
                if method == 'batch_begin': return {'id': 'batch-cancel'}
                if method == 'download':
                    staged = Path(params['destination'])
                    staged.write_bytes(b'partial')
                    started.set()
                    cancelled.wait(2)
                    raise RuntimeError('cancelled')
                if method == 'cancel':
                    cancelled.set()
                    return None
                if method == 'batch_end': return None
                if method == 'list': return {'entries': []}
                return None
            client.on_call = handle
            widget._prepare_transfers([('download', 'notes.txt', str(target), None)])
            deadline = time.monotonic() + 2
            while not started.is_set() and time.monotonic() < deadline:
                self.app.processEvents(); time.sleep(.005)
            self.assertTrue(started.is_set())
            widget.cancel_transfer()
            self.wait_jobs(widget)
            self.assertFalse(widget.has_active_jobs())
            self.assertFalse(target.exists())
            self.assertEqual([path.name for path in Path(folder).iterdir()], [])
            self.assertIn('batch_end', [method for method, _, _ in client.calls])
        widget.close()

    def test_preview_reject_stops_media_even_without_close_event(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        client.calls.clear()
        client.on_call = lambda method, _params: {'url': 'http://127.0.0.1:1234/token/item'} if method == 'media' else None
        preview = _Preview(client, 'notes.txt', {'name': 'notes.unknown'}, widget)
        self.wait_jobs(widget)
        preview.reject()
        self.wait_jobs(widget)
        self.assertIn('stop_media', [method for method, _, _ in client.calls])
        widget.close()

    def test_pdf_preview_releases_windows_file_handle_before_app_exit(self):
        client = FakeClient()
        widget = FilesWidget(client)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'preview.pdf'
            writer = QPdfWriter(str(path))
            painter = QPainter(writer)
            painter.drawText(100, 100, 'PDF handle lifecycle')
            painter.end()
            del writer

            preview = _Preview(client, 'document.pdf', {'name': 'document.pdf'}, widget)
            self.wait_jobs(widget)
            preview._show_pdf(str(path))
            self.assertIsNotNone(preview.pdf_document)
            self.assertIsNotNone(preview.pdf_view)
            preview._cleanup()
            self.assertFalse(path.exists(), 'PDF temp must be removable while the app remains open')
            self.assertIsNone(preview.pdf_document)
            self.assertIsNone(preview.pdf_view)
            self.assertFalse(preview._delete_scheduled)
            preview._mark_exec_returned()
            self.assertTrue(preview._delete_scheduled)
        self.wait_jobs(widget)
        widget.close()

    def test_file_info_formats_go_unix_milliseconds_as_local_time(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        widget.items.item(0).setSelected(True)
        captured = []
        def handle(method, params):
            if method == 'media_info':
                captured.append((params, {'size': 2048, 'modified': 1704067200000}))
                return captured[-1][1]
            if method == 'list': return {'entries': []}
            return None
        client.on_call = handle
        with patch('files_ui.QMessageBox.information', side_effect=lambda *args: captured.append(args)):
            widget.file_info()
            self.wait_jobs(widget)
        self.assertIn(('media_info', {'path': 'folder'}, 15), client.calls)
        self.assertTrue(any('2024-01-01' in str(item) for item in captured))
        widget.close()

    def test_closing_preview_during_media_rpc_revokes_returned_capability(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        started, release = threading.Event(), threading.Event()
        def handle(method, _params):
            if method == 'media':
                started.set()
                release.wait(2)
                return {'url': 'http://127.0.0.1:1234/token/item'}
            return None
        client.on_call = handle
        preview = _Preview(client, 'notes.unknown', {'name': 'notes.unknown'}, widget)
        deadline = time.monotonic() + 2
        while not started.is_set() and time.monotonic() < deadline:
            self.app.processEvents(); time.sleep(.005)
        self.assertTrue(started.is_set())
        preview.reject()
        release.set()
        self.wait_jobs(widget)
        self.assertGreaterEqual(sum(method == 'stop_media' for method, _, _ in client.calls), 2)
        widget.close()

    def test_image_preview_scales_to_view_area_not_status_label(self):
        client = FakeClient()
        widget = FilesWidget(client)
        preview = _Preview(client, 'photo.png', {'name': 'photo.unknown'}, widget)
        preview.resize(760, 540)
        preview.show()
        self.app.processEvents()
        source = QPixmap(1200, 800)
        source.fill()
        encoded = QBuffer()
        encoded.open(QIODevice.OpenModeFlag.WriteOnly)
        source.save(encoded, 'PNG')
        preview._set_image(bytes(encoded.data()))
        shown = preview.image.pixmap()
        self.assertGreater(shown.width(), 200)
        self.assertGreater(shown.height(), 100)
        preview.reject()
        self.wait_jobs(widget)
        widget.close()

    def test_rpc_runs_off_gui_thread_and_exception_is_reported(self):
        client = FakeClient()
        worker_threads = []
        def handler(method, _params):
            if method == 'mount':
                import threading
                worker_threads.append(threading.current_thread())
                raise RuntimeError('NAS unavailable')
            return {'entries': []}
        client.on_call = handler
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Data'])
        self.wait_jobs(widget)
        self.assertTrue(worker_threads)
        self.assertNotEqual(worker_threads[0], __import__('threading').current_thread())
        self.assertIn('NAS unavailable', widget.status.text())
        widget.close()


if __name__ == '__main__':
    unittest.main()
