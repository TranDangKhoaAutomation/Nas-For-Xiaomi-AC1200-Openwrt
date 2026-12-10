"""Isolated backup checks using a fake NAS and temporary local files."""
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from backup_ui import BackupEngine, BackupWidget, _clean_rel, _walk_local
from backup_ui import _validate_source_location


class FakeClient:
    def __init__(self):
        self.files = {}  # share-relative path -> size
        self.directories = {''}
        self.uploads = []
        self.calls = []
        self.lock = threading.Lock()

    def call(self, method, params=None, timeout=30):
        params = params or {}
        self.calls.append((method, params))
        path = str(params.get('path', '')).replace('/', '\\').strip('\\')
        if method == 'list':
            if path not in self.directories:
                raise FileNotFoundError(path)
            prefix = path + '\\' if path else ''
            rows = []
            seen = set()
            for folder in self.directories:
                if folder and folder.startswith(prefix):
                    rest = folder[len(prefix):]
                    if rest and '\\' not in rest and rest not in seen:
                        rows.append({'name': rest, 'directory': True})
                        seen.add(rest)
            for file, size in self.files.items():
                if file.startswith(prefix):
                    rest = file[len(prefix):]
                    if rest and '\\' not in rest and rest not in seen:
                        rows.append({'name': rest, 'directory': False, 'size': size})
                        seen.add(rest)
            return {'entries': rows}
        if method == 'mkdir':
            self.directories.add(path)
            return {}
        if method == 'batch_begin':
            return {'id': 'test-batch'}
        if method == 'batch_end':
            return {}
        if method == 'upload':
            source = Path(params['source'])
            remote = params['remote_path'].replace('/', '\\')
            with self.lock:
                self.files[remote] = source.stat().st_size
                self.uploads.append(remote)
            return {}
        if method == 'cancel':
            return {}
        raise AssertionError(f'unexpected method {method}')


class BackupWidgetEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._profile_temp = tempfile.TemporaryDirectory(prefix='mynas-backup-unit-profile-')
        self.addCleanup(self._profile_temp.cleanup)
        self._profile_root = Path(self._profile_temp.name)
        self._profile_dir = self._profile_root / 'KhoaNAS-Open'
        self._profile_dir.mkdir()
        env = patch.dict(os.environ, {
            'LOCALAPPDATA': str(self._profile_root),
            'APPDATA': str(self._profile_root),
        })
        env.start()
        self.addCleanup(env.stop)
        install_dir = patch('open_nas.install_dir', return_value=self._profile_dir)
        install_dir.start()
        self.addCleanup(install_dir.stop)

    def test_default_widget_storage_stays_inside_this_test_profile(self):
        from backup_ui import _data_dir, _db_path

        self.assertEqual(_data_dir(), self._profile_dir)
        self.assertEqual(_db_path(), self._profile_dir / 'backup-ledger.sqlite3')
        source = self._profile_root / 'source'
        source.mkdir()
        widget = BackupWidget(FakeClient())
        widget.set_connection('host', 'share', False)
        widget.source.setText(str(source))
        widget.destination.setText('dest')
        widget.schedule_enabled.setChecked(True)
        schedule = self._profile_dir / 'backup-schedule.json'
        self.assertTrue(schedule.is_file())
        self.assertTrue(schedule.resolve().is_relative_to(self._profile_root.resolve()))
        widget._backup_timer.stop()
        widget.close()

    def test_upload_incremental_skip_conflict_and_scoped_ledger(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / 'source'
            (source / 'nested').mkdir(parents=True)
            (source / 'nested' / 'first.txt').write_text('first', encoding='utf-8')
            (source / 'second.txt').write_text('two', encoding='utf-8')
            client = FakeClient()
            engine = BackupEngine(client, base / 'ledger.sqlite3')
            first = engine.run('100.64.0.1', 'Docs', str(source), 'Laptop', threads=2)
            self.assertEqual(first, {'total': 2, 'uploaded': 2, 'unchanged': 0, 'conflicts': 0})
            self.assertEqual(set(client.uploads), {'Laptop\\nested\\first.txt', 'Laptop\\second.txt'})
            second = engine.run('100.64.0.1', 'Docs', str(source), 'Laptop', threads=2)
            self.assertEqual(second['unchanged'], 2)
            self.assertEqual(second['uploaded'], 0)
            (source / 'second.txt').write_text('new', encoding='utf-8')
            third = engine.run('100.64.0.1', 'Docs', str(source), 'Laptop', threads=1)
            self.assertEqual(third['conflicts'], 1)
            self.assertEqual(third['uploaded'], 0)
            self.assertEqual(len(client.uploads), 2)

    def test_unc_and_remote_drive_sources_are_rejected_before_nas_calls(self):
        drive_queries=[]
        def remote_drive(root):
            drive_queries.append(root)
            return 4  # DRIVE_REMOTE
        with self.assertRaisesRegex(ValueError, 'ổ đĩa Windows cục bộ'):
            _validate_source_location(r'\\nas\share\backup', remote_drive)
        self.assertEqual(drive_queries, [])  # Reject UNC before any drive probe.
        client=FakeClient()
        with tempfile.TemporaryDirectory() as temp:
            with patch('backup_ui._get_drive_type', return_value=4) as drive_type:
                with self.assertRaisesRegex(ValueError, 'ổ đĩa Windows cục bộ'):
                    BackupEngine(client,Path(temp)/'ledger').run('host','share',r'Z:\backup','dest')
                drive_type.assert_called_once_with('Z:\\')
        self.assertEqual(client.calls, [])

    def test_concurrency_is_bounded_and_missing_remote_file_reuploads(self):
        class Slow(FakeClient):
            def __init__(self):
                super().__init__()
                self.active = self.maximum = 0
            def call(self, method, params=None, timeout=30):
                if method == 'upload':
                    with self.lock:
                        self.active += 1
                        self.maximum = max(self.maximum, self.active)
                    import time
                    time.sleep(.04)
                    try:
                        return super().call(method, params, timeout)
                    finally:
                        with self.lock: self.active -= 1
                return super().call(method, params, timeout)
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);source=base/'src';source.mkdir()
            for i in range(8): (source/f'{i}.dat').write_bytes(bytes([i]))
            client=Slow();engine=BackupEngine(client,base/'ledger')
            engine.run('h','s',str(source),'dst',threads=4)
            self.assertGreater(client.maximum,1);self.assertLessEqual(client.maximum,4)
            client.files.pop('dst\\0.dat')
            result=engine.run('h','s',str(source),'dst',threads=2)
            self.assertEqual(result['uploaded'],1)

    def test_widget_launch_runs_engine_asynchronously(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp);(source/'a').write_text('x')
            client=FakeClient()
            widget=BackupWidget(client)
            widget.set_connection('100.64.0.1','Docs',False)
            widget._launch(str(source),'out')
            worker=widget.worker
            self.assertTrue(worker.wait(5000))
            self.app.processEvents()
            self.assertEqual(client.uploads,['out\\a'])
            self.assertIn('Hoàn tất',widget.status.text())
            self.assertIsNone(widget.worker)

    def test_router_monitor_is_collapsed_and_threads_control_stays_compact(self):
        widget=BackupWidget(FakeClient())
        self.assertTrue(widget.monitor_panel.isHidden())
        widget.monitor_toggle.click()
        self.assertFalse(widget.monitor_panel.isHidden())
        self.assertLessEqual(widget.threads.width(), 100)

    def test_manual_backup_waits_for_other_file_tasks_and_scheduled_attempt_skips(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp);(source/'a').write_text('x')
            widget=BackupWidget(FakeClient());widget.set_connection('host','share',False)
            widget.source.setText(str(source));widget.destination.setText('dest')
            widget.can_start_backup=lambda:False
            with patch('backup_ui.QMessageBox.information') as info, patch('backup_ui.QMessageBox.question') as question:
                widget.start_backup()
                info.assert_called_once()
                question.assert_not_called()
                self.assertIsNone(widget.worker)
                widget.schedule_enabled.setChecked(True)
                widget._run_scheduled()
                self.assertIsNone(widget.worker)
                question.assert_not_called()

    def test_direct_launch_observes_file_task_guard(self):
        widget=BackupWidget(FakeClient());widget.set_connection('host','share',False)
        widget.can_start_backup=lambda:False
        widget._launch('unused','destination')
        self.assertIsNone(widget.worker)

    def test_router_request_body_is_unwrapped_and_login_returns_token(self):
        from backup_ui import _RouterThread
        class Router(FakeClient):
            def call(self,method,params=None,timeout=30):
                if method=='router_request':
                    # Keep the UI worker alive until the native HTTP deadline.
                    if timeout <= 30:
                        raise TimeoutError('client deadline precedes router request deadline')
                    import json
                    payload=json.loads(params['body'])
                    if payload['params'][1:3]==['session','login']:
                        body={'result':[0,{'ubus_rpc_session':'secret-token'}]}
                    else:
                        body={'result':[0,{'load':[65536,0,0],'memory':{'available':75,'total':100}}]}
                    return {'body':body}
                return super().call(method,params,timeout)
        thread=_RouterThread(Router(),'100.64.0.2','root','pw',False)
        results=[]
        thread.done.connect(lambda value,error:results.append((value,error)))
        thread.start();self.assertTrue(thread.wait(5000));self.app.processEvents()
        self.assertEqual(results,[({'token':'secret-token','load':1.0,'ram':75.0},None)])

    def test_background_schedule_is_opt_in_and_scoped_to_selected_share(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'LOCALAPPDATA':temp}):
            source=Path(temp)/'source';source.mkdir()
            widget=BackupWidget(FakeClient())
            events=[];widget.background_changed.connect(events.append)
            widget.set_connection('100.64.0.1','Docs',False)
            widget.source.setText(str(source));widget.destination.setText('scheduled')
            self.assertFalse(widget.background_required())
            widget.schedule_enabled.setChecked(True)
            self.assertTrue(widget.background_required())
            widget.set_connection('100.64.0.1','Photos',False)
            self.assertFalse(widget.schedule_enabled.isChecked())
            self.assertTrue(widget.background_required())  # Existing schedule remains scoped to Docs.
            self.assertIn(True,events)

    def test_cancel_rpc_runs_off_gui_thread_and_active_fields_restore(self):
        started, release=threading.Event(), threading.Event()
        class Blocking(FakeClient):
            def call(self,method,params=None,timeout=30):
                if method=='upload':
                    started.set();release.wait(2)
                return super().call(method,params,timeout)
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp);(source/'a').write_text('x')
            client=Blocking();widget=BackupWidget(client);widget.set_connection('host','share',False)
            widget._launch(str(source),'out');self.assertTrue(started.wait(2))
            widget.cancel_backup()
            self.assertTrue(widget.source.isEnabled() is False)
            cancel_thread=next(t for t in widget._workers if t is not widget.worker)
            self.assertTrue(cancel_thread.isRunning())
            release.set();self.assertTrue(widget.worker.wait(5000))
            for thread in list(widget._workers):
                if thread is not widget.worker: thread.wait(1000)
            self.app.processEvents()
            self.assertTrue(widget.source.isEnabled())
            self.assertFalse(widget._workers)

    def test_disconnected_router_thread_stays_active_until_finished_then_cleans_up(self):
        entered, release=threading.Event(), threading.Event()
        class SlowRouter(FakeClient):
            def call(self,method,params=None,timeout=30):
                if method=='router_request':
                    entered.set();release.wait(2)
                    return {'result':[0,{'ubus_rpc_session':'token'}]}
                return super().call(method,params,timeout)
        widget=BackupWidget(SlowRouter());widget.set_connection('host','share',False)
        widget.router_password.setText('temporary')
        widget.login_router();self.assertTrue(entered.wait(2))
        thread=next(iter(widget._router_threads))
        widget.disconnect_view()
        self.assertTrue(widget.has_active_jobs())
        release.set();self.assertTrue(thread.wait(5000));self.app.processEvents()
        self.assertFalse(widget.has_active_jobs())
        self.assertFalse(widget._router_threads)
        self.assertIsNone(widget.worker)

    def test_schedule_config_is_validated_clamped_and_exposes_preferred_share(self):
        root = self._profile_dir
        (root/'backup-schedule.json').write_text('{"enabled":true,"host":"Nas","share":"Docs","source":"C:\\\\source","destination":"dst","interval":900,"threads":3}',encoding='utf-8')
        widget=BackupWidget(FakeClient())
        self.assertEqual(widget.preferred_share('NAS'),'Docs')
        widget.set_connection('nas','Docs',False)
        self.assertEqual(widget.schedule.currentIndex(),2)
        self.assertEqual(widget.threads.currentText(),'2')
        (root/'backup-schedule.json').write_text('[]',encoding='utf-8')
        self.assertEqual(widget.preferred_share('nas'),'')
        widget._backup_timer.stop()
        widget.close()

    def test_source_walk_ignores_symlinks_and_rejects_invalid_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'root'
            root.mkdir()
            (root / 'ok.txt').write_text('ok', encoding='utf-8')
            try:
                (root / 'link').symlink_to(Path(temp), target_is_directory=True)
            except (OSError, NotImplementedError):
                pass
            rows = _walk_local(root)
            self.assertEqual([row[0] for row in rows], ['ok.txt'])
        for value in ('..\\outside', 'a\\..\\b', 'C:\\temp', '\\\\nas\\share', 'a?b', 'name.'):
            with self.assertRaises(ValueError):
                _clean_rel(value)
        self.assertEqual(_clean_rel('folder/subfolder'), 'folder\\subfolder')


if __name__ == '__main__':
    unittest.main()
