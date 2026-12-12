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
from PySide6.QtMultimedia import QMediaPlayer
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

    def test_native_image_preview_cache_reuses_bytes_but_rechecks_file_version(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'photo.jpg'
            source.write_bytes(b'first image bytes')
            client.on_call = lambda method, _params: {'local_file': str(source)} if method == 'media' else None
            entry = {'name': 'photo.jpg', 'size': source.stat().st_size, 'modified': source.stat().st_mtime}
            preview = _Preview(client, 'photo.jpg', entry, widget)
            self.wait_jobs(widget)
            payload = preview._fetch_image_preview(source, '')
            preview._show_image(payload)
            self.assertEqual(payload[0], b'first image bytes')
            self.assertEqual(widget._preview_cache.byte_count, len(payload[0]))
            reused = preview._fetch_image_preview(source, '')
            self.assertEqual(reused[0], b'first image bytes')
            self.assertEqual(widget._preview_cache.hits, 1)
            source.write_bytes(b'changed bytes with a new version')
            changed = preview._fetch_image_preview(source, '')
            self.assertEqual(changed[0], b'changed bytes with a new version')
            self.assertEqual(widget._preview_cache.misses, 2)
            preview.reject()
            self.wait_jobs(widget)
        widget.close()

    def test_image_cache_is_cleared_on_disconnect_and_new_connection(self):
        widget = FilesWidget(FakeClient())
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        old_epoch = widget._connection_epoch
        key = widget._preview_cache_key('a.jpg', {'size': 1, 'modified': 1})
        self.assertTrue(widget._preview_cache.put(key, b'x'))
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        self.assertNotEqual(old_epoch, widget._connection_epoch)
        self.assertIsNone(widget._preview_cache.get(key))
        widget.disconnect_view()
        self.assertEqual(widget._preview_cache.byte_count, 0)
        widget.close()

    def test_image_changed_while_reading_is_not_cached(self):
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'photo.jpg'
            source.write_bytes(b'before')
            client.on_call = lambda method, _params: {'local_file': str(source)} if method == 'media' else None
            preview = _Preview(client, 'photo.jpg', {'name': 'photo.jpg', 'size': 6, 'modified': 1}, widget)
            self.wait_jobs(widget)
            def mutate_during_read(path, cap, cancelled=None):
                path.write_bytes(b'after changed')
                return b'mixed bytes'
            with patch.object(_Preview, '_fetch_local', side_effect=mutate_during_read):
                data, key = preview._fetch_image_preview(source, '')
            self.assertEqual(data, b'mixed bytes')
            self.assertIsNone(key)
            preview.reject()
            self.wait_jobs(widget)
        widget.close()

    def test_adjacent_image_prefetch_uses_one_replaceable_worker(self):
        from files_ui import _ImagePrefetchWorker
        worker = _ImagePrefetchWorker(FakeClient(), files_ui.PreviewCache())
        first_started, release_first, second_started = threading.Event(), threading.Event(), threading.Event()
        first_cancel = []
        def work(remote_path, _entry, _epoch, _share, _session, cancel):
            if remote_path == 'one.jpg':
                first_cancel.append(cancel)
                first_started.set()
                release_first.wait(2)
            elif remote_path == 'two.jpg':
                second_started.set()
        worker._prefetch = work
        session = threading.Event(); session.set()
        entry = {'name': 'one.jpg', 'size': 10}
        worker.submit('one.jpg', entry, 'epoch', 'Photos', session)
        self.assertTrue(first_started.wait(1))
        worker.submit('two.jpg', {'name': 'two.jpg', 'size': 10}, 'epoch', 'Photos', session)
        self.assertTrue(first_cancel[0].is_set())
        release_first.set()
        self.assertTrue(second_started.wait(1))
        self.assertTrue(worker.close(timeout=2))
        self.assertFalse(worker._thread.is_alive())

    def test_foreground_image_waits_for_cancelled_prefetch_reader_slot(self):
        from files_ui import _ImagePrefetchWorker
        client = FakeClient()
        client.on_call = lambda method, _params: {'url': 'http://127.0.0.1:1234/token/file'} if method == 'media' else None
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        worker = _ImagePrefetchWorker(client, widget._preview_cache)
        widget._image_prefetch_worker = worker
        started, release, read_started, finished = (threading.Event() for _ in range(4))
        def blocked_prefetch(_path, _entry, _epoch, _share, _session, _cancel):
            started.set()
            release.wait(2)
        worker._prefetch = blocked_prefetch
        worker.submit('next.jpg', {'name': 'next.jpg', 'size': 20},
                      widget._connection_epoch, widget.share, widget._cache_session)
        self.assertTrue(started.wait(1))
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'photo.jpg'
            source.write_bytes(b'foreground image')
            preview = _Preview(client, 'photo.jpg', {'name': 'photo.unknown', 'size': 20, 'modified': 1}, widget)
            self.wait_jobs(widget)
            result = []
            def read_foreground():
                try:
                    with patch.object(_Preview, '_fetch_local', side_effect=lambda *_args, **_kw: (read_started.set(), b'current image')[1]):
                        result.append(preview._fetch_image_preview(source, ''))
                finally:
                    finished.set()
            thread = threading.Thread(target=read_foreground)
            thread.start()
            time.sleep(.05)
            self.assertFalse(read_started.is_set(), 'foreground must wait while CancelIoEx cleanup owns the reader slot')
            release.set()
            self.assertTrue(finished.wait(2))
            thread.join(1)
            self.assertTrue(read_started.is_set())
            self.assertEqual(result[0][0], b'current image')
            preview.reject()
            self.wait_jobs(widget)
        self.assertTrue(worker.close(timeout=2))
        widget.close()

    def test_adjacent_prefetch_schedules_only_one_next_image(self):
        from windows_smb import RoutedClient
        class RecordingWorker:
            def __init__(self): self.tasks, self._stopping, self._thread = [], False, None
            def submit(self, *args): self.tasks.append(args)
            def close(self, timeout=3.0): return True
        client = object.__new__(RoutedClient)
        client.native_active = True
        widget = FilesWidget(FakeClient())
        widget.host, widget.share, widget.path = 'nas', 'Photos', 'Album'
        widget._connection_epoch = 'test-epoch'
        widget._cache_session.set()
        widget.entries = [
            {'name': 'current.jpg', 'directory': False, 'size': 50},
            {'name': 'notes.txt', 'directory': False, 'size': 20},
            {'name': 'next.png', 'directory': False, 'size': 100},
            {'name': 'later.gif', 'directory': False, 'size': 100},
        ]
        widget.client = client
        worker = RecordingWorker()
        widget._image_prefetch_worker = worker
        widget._schedule_adjacent_image_prefetch('Album\\current.jpg')
        self.assertEqual(len(worker.tasks), 1)
        self.assertEqual(worker.tasks[0][0], 'Album\\next.png')
        widget.close()

    def test_preview_shutdown_revokes_session_before_worker_can_cache(self):
        from files_ui import _ImagePrefetchWorker
        client = FakeClient()
        widget = FilesWidget(client)
        widget.set_connection('nas', ['Photos'])
        self.wait_jobs(widget)
        worker = _ImagePrefetchWorker(client, widget._preview_cache)
        widget._image_prefetch_worker = worker
        started, release = threading.Event(), threading.Event()
        key = (widget._connection_epoch, widget.share, 'next.jpg', 4, (4, 1, 1, 1))
        cache = widget._preview_cache
        def delayed_work(_path, _entry, _epoch, _share, session, _cancel):
            started.set()
            release.wait(2)
            if session.is_set():
                cache.put(key, b'data')
        worker._prefetch = delayed_work
        worker.submit('next.jpg', {'name': 'next.jpg', 'size': 4},
                      widget._connection_epoch, widget.share, widget._cache_session)
        self.assertTrue(started.wait(1))
        self.assertFalse(widget.shutdown_previews(timeout=.02))
        self.assertFalse(widget._cache_session.is_set())
        self.assertEqual(widget._connection_epoch, '')
        release.set()
        self.assertTrue(worker.wait_idle(1))
        self.assertEqual(widget._preview_cache.byte_count, 0)
        self.assertTrue(widget.shutdown_previews(timeout=1))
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

    def test_media_no_error_event_clears_stale_failure_banner(self):
        client = FakeClient()
        widget = FilesWidget(client)
        preview = _Preview(client, 'clip.mp4', {'name': 'clip.mp4'}, widget)
        self.wait_jobs(widget)
        class Player:
            def error(self): return QMediaPlayer.Error.NoError
        preview._player = Player()
        preview.status.setText('Không đọc được tệp để phát.')
        preview.status.show()
        preview._media_error('backend error text can be stale')
        self.assertFalse(preview.status.isVisible())
        self.assertEqual(preview.status.text(), '')
        preview.reject()
        self.wait_jobs(widget)
        widget.close()

    def test_real_media_error_still_shows_specific_message(self):
        client = FakeClient()
        widget = FilesWidget(client)
        preview = _Preview(client, 'clip.mp4', {'name': 'clip.mp4'}, widget)
        self.wait_jobs(widget)
        class Player:
            def error(self): return QMediaPlayer.Error.NetworkError
        preview._player = Player()
        preview._media_error('network issue')
        self.assertFalse(preview.status.isHidden())
        self.assertIn('Kết nối xem trước đã gián đoạn', preview.status.text())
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
