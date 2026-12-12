"""Offscreen MainWindow and tray-reopen checks with an isolated fake engine."""
import os
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QTextBrowser

import main_window as main_module
import open_nas as backend
from main_window import MainWindow
from setup_ui import application


class FakeVault:
    def __init__(self):
        self.values = {}
        self.calls = []
        self.scope = ''

    def load(self, host, user):
        self.calls.append(('load', self.scope, host, user))
        return self.values.get((self.scope, host, user), '')

    def save(self, host, user, password):
        self.calls.append(('save', self.scope, host, user))
        self.values[(self.scope, host, user)] = password

    def forget(self, host, user):
        self.calls.append(('forget', self.scope, host, user))
        self.values.pop((self.scope, host, user), None)


class FakeClient:
    """Complete fake for the private bridge contract; never starts Tailscale."""
    def __init__(self):
        self.calls = []
        self.started = False
        self.closed = False
        self.scope = 'a' * 64
        self.state = {'state': 'NeedsLogin', 'scope': self.scope}
        self.discovery = {'devices': [
            {'ip': '192.168.1.23', 'name': 'nas-lan', 'online': True},
            {'ip': '8.8.8.8', 'name': 'public', 'online': True},
            {'ip': '100.65.2.3', 'name': 'offline', 'online': False},
        ]}
        self.login_url = 'https://login.tailscale.com/test-only'

    def start(self):
        self.started = True
        return self.state

    def call(self, method, params=None, timeout=30):
        params = params or {}
        self.calls.append((method, dict(params), timeout))
        if method == 'state':
            return dict(self.state)
        if method == 'login':
            self.state = {'state': 'Running', 'scope': self.scope}
            return {'url': self.login_url}
        if method == 'discover':
            return self.discovery
        if method == 'connect':
            return {'shares': ['Data', 'Photos'], 'route': 'lan'}
        if method == 'mount':
            return {'share': params.get('share'), 'entries': [
                {'name': 'readme.txt', 'directory': False, 'size': 8, 'modified': 1}],
                'total': 2048, 'available': 1024}
        if method == 'list':
            return {'entries': []}
        return None

    def close(self):
        self.closed = True


class MainWindowTests(unittest.TestCase):
    def test_shutdown_revokes_preview_reads_before_closing_client(self):
        self.wait_idle()
        order = []
        original_close = self.client.close
        def close_client():
            order.append('client')
            original_close()
        with patch.object(self.window.files, 'shutdown_previews',
                          side_effect=lambda: order.append('previews') or True), \
                patch.object(self.client, 'close', side_effect=close_client):
            self.window.shutdown()
        self.assertEqual(order, ['previews', 'client'])

    @classmethod
    def setUpClass(cls):
        cls.app = application(Path(__file__).parent / 'assets' / 'mynas.ico')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mynas-main-window-')
        self.addCleanup(self.temp.cleanup)
        self.local_patch = patch.dict(os.environ, LOCALAPPDATA=self.temp.name, APPDATA=self.temp.name)
        self.local_patch.start()
        self.addCleanup(self.local_patch.stop)
        self.install_patch = patch.object(backend, 'install_dir', return_value=Path(self.temp.name))
        self.install_patch.start()
        self.addCleanup(self.install_patch.stop)
        self.startup_patch = patch.object(backend, 'startup_enabled', return_value=False)
        self.startup_patch.start()
        self.addCleanup(self.startup_patch.stop)
        self.hosts_patch = patch.object(backend, 'load_hosts', return_value=[])
        self.hosts_patch.start()
        self.addCleanup(self.hosts_patch.stop)
        self.client = FakeClient()
        self.vault = FakeVault()
        self.window = MainWindow(client=self.client)
        # The constructor queues start_engine on the GUI loop. Install the fake
        # vault before that callback runs so no Windows Credential Manager call
        # can occur during these tests.
        self.window.vault = self.vault
        self.addCleanup(self.close_window)

    def close_window(self):
        if not self.window:
            return
        self.window.poll.stop()
        if self.window.isVisible():
            self.window.close()
        if not self.client.closed:
            self.window.shutdown()
        self.app.processEvents()

    def wait_idle(self, window=None, seconds=4):
        window = window or self.window
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.app.processEvents()
            if not window.jobs and not window.files.has_active_jobs() and not window.backup.has_active_jobs():
                self.app.processEvents()
                return
            time.sleep(0.005)
        self.fail('MainWindow or child worker did not become idle')

    def test_auto_sync_timer_propagates_new_file_without_manual_run(self):
        local = Path(self.temp.name) / 'sync-local'
        remote = Path(self.temp.name) / 'sync-remote'
        local.mkdir(); remote.mkdir()
        (local / 'new.txt').write_text('created while app was running', encoding='utf-8')
        cc = self.window.control_center
        task = {'id':'timer-test', 'name':'Timer test', 'local':str(local),
            'remote':r'\\100.114.53.95\DANGKHOA\HDD\IOT', 'mode':'upload',
            'minutes':1, 'excludes':'', 'auto':True, 'vpn_scope':''}
        cc.tasks = [task]
        cc.last_due[task['id']] = time.monotonic() - 120
        cc.timer.setInterval(10)
        with patch('control_center.vpn.check_unc', return_value=str(remote)):
            cc.timer.start()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and (not (remote/'new.txt').exists() or cc.busy):
                self.app.processEvents()
                time.sleep(.005)
            cc.timer.stop()
        self.assertTrue((remote/'new.txt').is_file(), 'QTimer-driven auto task should copy a newly created file')
        self.assertEqual((remote/'new.txt').read_text(encoding='utf-8'), 'created while app was running')
        state = json.loads((Path(self.temp.name)/'sync-runs.json').read_text(encoding='utf-8'))
        self.assertEqual(state['runs']['timer-test']['status'], 'complete')

    def test_sync_cancel_button_cooperatively_stops_worker_and_persists_phase(self):
        import threading
        cc = self.window.control_center
        task = {'id':'cancel-test', 'name':'Cancel test', 'local':str(Path(self.temp.name)),
            'remote':r'\\100.114.53.95\DANGKHOA\HDD\IOT', 'mode':'upload',
            'minutes':1, 'excludes':'', 'auto':False, 'vpn_scope':''}
        cc.tasks = [task]
        entered = threading.Event()
        def wait_for_cancel(_local, _remote, _state, _mode, _excludes, progress, cancel):
            progress({'phase':'scan-local','files':12,'bytes':4096})
            entered.set()
            while not cancel.wait(.01):
                pass
            from folder_sync import SyncCancelled
            raise SyncCancelled('cancelled by test')
        with patch('control_center.vpn.check_unc', return_value=str(Path(self.temp.name))), \
             patch('control_center.sync_pair', side_effect=wait_for_cancel):
            cc.run_sync(task)
            self.assertTrue(entered.wait(2))
            self.app.processEvents()
            self.assertTrue(cc.busy)
            self.assertTrue(cc.sync_cancel.isEnabled())
            cc.sync_cancel.click()
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and cc.busy:
                self.app.processEvents()
                time.sleep(.005)
        self.assertFalse(cc.busy)
        state = json.loads((Path(self.temp.name)/'sync-runs.json').read_text(encoding='utf-8'))
        self.assertEqual(state['runs']['cancel-test']['status'], 'cancelled')
        self.assertEqual(state['runs']['cancel-test']['phase'], 'scan-local')

    def test_construction_starts_fake_engine_and_applies_initial_state(self):
        self.wait_idle()
        self.assertTrue(self.client.started)
        self.assertTrue(self.window.engine_started)
        self.assertEqual(self.window.network_status.text(), 'Chưa đăng nhập Tailscale')
        self.assertEqual(self.window.tabs.currentIndex(), 2)
        self.assertTrue(self.window.login_button.isEnabled())
        self.assertFalse(self.window.discover_button.isEnabled())
        self.assertFalse(self.vault.calls)

    def test_system_vpn_connect_uses_windows_route_and_separate_scope(self):
        self.wait_idle()
        state = {'state':'Running','scope':'c'*64,'ips':['100.100.1.2'],
                 'peers':[{'name':'NAS','ip':'100.114.53.95','online':True}],'url':''}
        with patch.object(main_module.vpn, 'status', return_value=state):
            self.window.mode.setCurrentIndex(2)
            self.window.refresh_system()
            self.wait_idle()
            self.assertEqual(self.window._system_scope, state['scope'])
            self.assertEqual(self.window.system_peers.count(), 2)
            self.window.select_system_peer(1)
            self.assertEqual(self.window.host.currentText(), 'mynas')
            self.assertEqual(self.window.current_profile()['host'], '100.114.53.95')
            self.window.user.setText('nas')
            self.window.password.setText('test-system-secret')
            with patch.object(main_module.vpn,'require_peer',return_value=state) as guard:
                self.window.connect_nas()
                self.wait_idle()
            self.assertTrue(self.window.connected)
            self.assertFalse(self.window.active_remote)
            self.assertEqual(self.window.profile['connection_mode'],'system')
            self.assertEqual(self.window.profile['network_scope'],state['scope'])
            guard.assert_called_once_with('100.114.53.95',state['scope'])
            rpc = [params for method,params,_ in self.client.calls if method=='connect'][-1]
            self.assertFalse(rpc['remote'])
        self.window.disconnect_nas()
        self.wait_idle()

    def test_system_vpn_missing_exposes_repair_and_combined_connect(self):
        self.wait_idle()
        self.window.apply_system_state({'state':'Missing','scope':'','ips':[],'peers':[]})
        self.assertTrue(self.window.system_install.isEnabled())
        self.assertTrue(self.window.system_connect.isEnabled())
        self.assertEqual(self.window.system_connect.text(),'Bật / đăng nhập VPN')
        self.assertFalse(hasattr(self.window,'system_disconnect'))

    def test_modern_dashboard_and_empty_states_render(self):
        self.wait_idle()
        window = self.window
        center = window.control_center
        window.show()
        window.resize(1220, 780)
        for row in range(7):
            window.navigation.setCurrentRow(row)
            self.app.processEvents()
            self.assertEqual(window.tabs.currentIndex(), window._nav_order[row])
            self.assertFalse(window.grab().isNull())
        window.navigation.setCurrentRow(0)
        self.app.processEvents()
        self.assertEqual(window.workspace_title.text(), 'Tổng quan')
        self.assertEqual(center.drive_stack.currentIndex(), 0)
        self.assertEqual(center.sync_stack.currentIndex(), 0)
        center.inventory = [('X:', r'\\server\\share', 1000000, 600000)]
        center.render_inventory()
        center.refresh()
        self.assertEqual(center.inventory_table.rowCount(), 1)
        self.assertEqual(center.metrics['drives'].text(), '1')
        self.assertEqual(center.storage_rows.count(), 1)
        center.throughput.set_samples([1024, 2048, 3072])
        self.app.processEvents()
        self.assertFalse(center.throughput.grab().isNull())
        self.assertEqual(window.navigation.count(), 7)

    def test_settings_license_action_opens_native_read_only_license_viewer(self):
        self.wait_idle()
        button = next(button for button in self.window.findChildren(main_module.QPushButton)
                      if button.text() == 'Thư viện và giấy phép')
        with patch.object(main_module.os, 'startfile', create=True) as startfile:
            button.click()
            self.app.processEvents()
            startfile.assert_not_called()

        viewer = self.window._license_dialog
        self.assertTrue(viewer.isVisible())
        self.assertEqual([viewer.tabs.tabText(i) for i in range(viewer.tabs.count())],
                         ['Thông tin', 'Go và Tailscale', 'Qt LGPL 3.0', 'Qt GPL 3.0'])
        self.assertEqual(viewer.findChild(main_module.QDialogButtonBox).button(
            main_module.QDialogButtonBox.StandardButton.Close).text(), 'Đóng')
        pages = [viewer.tabs.widget(i).findChild(QTextBrowser)
                 for i in range(viewer.tabs.count())]
        self.assertTrue(all(page is not None and page.isReadOnly() for page in pages))
        self.assertIn('Third-party notices', pages[0].toPlainText())
        self.assertIn('được tạo khi đóng gói', pages[1].toPlainText())
        self.assertIn('GNU LESSER GENERAL PUBLIC LICENSE', pages[2].toPlainText())
        self.assertIn('GNU GENERAL PUBLIC LICENSE', pages[3].toPlainText())
        viewer.close()

    def test_login_uses_fake_engine_and_opens_only_validated_auth_flow(self):
        self.wait_idle()
        with patch.object(main_module.webbrowser, 'open') as open_browser:
            self.window.login()
            self.wait_idle()
        self.assertIn('login', [name for name, _, _ in self.client.calls])
        self.assertEqual(open_browser.call_count, 1)
        self.assertIn('state', [name for name, _, _ in self.client.calls])

    def test_running_state_auto_discovers_once_per_transition(self):
        self.wait_idle()
        before = sum(method == 'discover' for method, _, _ in self.client.calls)
        self.window.apply_state({'state': 'Running', 'scope': self.client.scope})
        self.wait_idle()
        self.window.apply_state({'state': 'Running', 'scope': self.client.scope})
        self.wait_idle()
        during_running = sum(method == 'discover' for method, _, _ in self.client.calls)
        self.window.apply_state({'state': 'NeedsLogin', 'scope': self.client.scope})
        self.window.apply_state({'state': 'Running', 'scope': self.client.scope})
        self.wait_idle()
        after_next_transition = sum(method == 'discover' for method, _, _ in self.client.calls)
        self.assertEqual(during_running, before + 1)
        self.assertEqual(after_next_transition, during_running + 1)

    def test_remote_password_and_autoconnect_require_same_network_scope(self):
        self.wait_idle()
        old_scope, new_scope = 'a' * 64, 'b' * 64
        host = '100.64.12.34'
        self.window.profile = {'host': host, 'user': 'nas', 'remote': True,
                               'remember': True, 'auto_connect': True,
                               'network_scope': old_scope}
        self.window.host.setEditText(host)
        self.window.user.setText('nas')
        self.window.remember.setChecked(True)
        old_secret = 'old-scope-secret-never-printed'
        self.vault.values[(old_scope, host, 'nas')] = old_secret
        self.window.apply_state({'state': 'NeedsLogin', 'scope': old_scope})
        self.window.restore_password()
        self.assertEqual(self.window.password.text(), old_secret)
        previous_load_count = sum(call[0] == 'load' for call in self.vault.calls)

        self.window.apply_state({'state': 'NeedsLogin', 'scope': new_scope})
        self.assertEqual(self.window.password.text(), '')
        self.assertEqual(sum(call[0] == 'load' for call in self.vault.calls), previous_load_count)
        self.window.maybe_auto_connect()
        self.assertNotIn('connect', [name for name, _, _ in self.client.calls])

    def test_discovery_keeps_only_online_private_hosts(self):
        self.wait_idle()
        self.window.host.setEditText('192.168.1.9')
        self.window.discover()
        self.wait_idle()
        values = [self.window.host.itemText(i) for i in range(self.window.host.count())]
        self.assertEqual(values, ['192.168.1.23'])
        self.assertEqual(self.window.host.currentText(), '192.168.1.9')

    def test_connect_and_disconnect_update_integrated_tabs(self):
        self.wait_idle()
        self.window.host.setEditText('192.168.1.10')
        self.window.user.setText('nas')
        self.window.password.setText('test-password-is-never-printed')
        self.window.mode.setCurrentIndex(1)
        self.window.connect_nas()
        self.wait_idle()
        self.assertTrue(self.window.connected)
        self.assertEqual(self.window.active_host, '192.168.1.10')
        self.assertEqual(self.window.files.share, 'Data')
        self.assertEqual([self.window.files.share_box.itemText(i) for i in range(self.window.files.share_box.count())], ['Data','Photos'])
        self.assertEqual(self.window.files.items.count(), 1)
        self.assertEqual(self.window.backup.share, 'Data')
        self.assertEqual(self.window.password.text(), '')
        self.assertIn('connect', [name for name, _, _ in self.client.calls])
        profile_path = Path(self.temp.name) / 'desktop-profile.json'
        self.assertTrue(profile_path.is_file())
        self.assertNotIn('test-password-is-never-printed', profile_path.read_text(encoding='utf-8'))

        self.window.disconnect_nas()
        self.wait_idle()
        self.assertFalse(self.window.connected)
        self.assertEqual(self.window.files.items.count(), 0)
        self.assertEqual(self.window.backup.share, '')
        self.assertIn('disconnect', [name for name, _, _ in self.client.calls])

    def test_connection_failure_and_validation_preserve_current_page(self):
        self.wait_idle()
        w = self.window
        w.navigation.setCurrentRow(2)
        w.mode.setCurrentIndex(1)
        w.host.setEditText('invalid-host')
        w.connect_nas()
        self.assertEqual(w.navigation.currentRow(), 2)
        w.host.setEditText('192.168.1.10')
        w.user.setText('nas')
        w.password.setText('fixture-only')
        original = self.client.call
        def failed_connect(method, params=None, timeout=30):
            if method == 'connect':
                raise RuntimeError('fixture connection failure')
            return original(method, params, timeout)
        with patch.object(self.client, 'call', side_effect=failed_connect):
            w.connect_nas()
            self.wait_idle()
        self.assertFalse(w.connected)
        self.assertEqual(w.navigation.currentRow(), 2)
        self.assertIn('fixture connection failure', w.notice.text())

    def test_failed_link_and_manual_retry_do_not_steal_navigation(self):
        self.wait_idle()
        w=self.window
        w.mode.setCurrentIndex(1)
        w.host.setEditText('192.168.1.10')
        w.user.setText('nas')
        w.password.setText('fixture-only')
        w._pending_link=('192.168.1.10','Photos')
        original=self.client.call
        def failed(method,params=None,timeout=30):
            if method=='connect':
                raise RuntimeError('fixture failed link')
            return original(method,params,timeout)
        with patch.object(self.client,'call',side_effect=failed):
            w.connect_nas()
            self.wait_idle()
        self.assertIsNone(w._pending_link)
        w.navigation.setCurrentRow(2)
        w.connect_button.click()
        self.wait_idle()
        self.assertTrue(w.connected)
        self.assertEqual(w.navigation.currentRow(),2)

    def test_vpn_poll_does_not_rebuild_unchanged_peer_list(self):
        self.wait_idle()
        w=self.window
        state={'state':'Running','scope':'scope','ips':[],
               'peers':[{'ip':'100.114.53.95','name':'NAS','online':True}]}
        w._system_state=state
        w.render_system_status()
        w.system_peers.setCurrentIndex(1)
        model=w.system_peers.model()
        from PySide6.QtTest import QSignalSpy
        removed=QSignalSpy(model.rowsRemoved)
        w.render_system_status()
        self.assertEqual(removed.count(),0)
        self.assertEqual(w.system_peers.currentData(),'100.114.53.95')

    def test_external_vpn_stop_closes_only_the_app_session(self):
        self.wait_idle()
        w=self.window
        host='100.114.53.95'
        scope='c'*64
        running={'state':'Running','scope':scope,'ips':['100.100.1.2'],
                 'peers':[{'ip':host,'name':'NAS','online':True}]}
        with patch.object(main_module.vpn,'status',return_value=running):
            w.mode.setCurrentIndex(2)
            self.wait_idle()
        w.host.setEditText(host)
        w.user.setText('nas')
        w.password.setText('fixture-only')
        w.remember.setChecked(False)
        with patch.object(main_module.vpn,'require_peer',return_value=running):
            w.connect_nas()
            self.wait_idle()
        self.assertTrue(w.connected)
        w.navigation.setCurrentRow(2)
        with patch.object(main_module.vpn,'connect') as restart, patch.object(main_module.vpn,'disconnect') as stop:
            w.apply_system_state(main_module.vpn.empty('Stopped'))
            self.wait_idle()
            restart.assert_not_called()
            stop.assert_not_called()
        self.assertFalse(w.connected)
        self.assertEqual(w.navigation.currentRow(),2)
        self.assertTrue(w._manual_nas_cancelled)
        self.assertEqual(w.connect_button.text(),'Kết nối NAS')

    def test_closed_window_reopens_as_same_runtime_settings_window(self):
        from desktop_runtime import DesktopRuntime

        runtime = DesktopRuntime(self.app)
        with patch.object(main_module, 'DesktopClient', return_value=self.client), \
                patch.object(QSystemTrayIcon, 'isSystemTrayAvailable', return_value=False), \
                patch.object(self.app, 'quit', lambda: None):
            # Runtime imports MainWindow by module attribute inside settings().
            runtime.settings()
            original = runtime.window
            original.vault = self.vault
            self.wait_idle(original)
            original.close()
            self.app.processEvents()
            self.assertFalse(original.isVisible())
            runtime.settings()
            self.assertIs(runtime.window, original)
            self.assertTrue(original.isVisible())
            original.shutdown()
            self.assertTrue(self.client.closed)
            original.deleteLater()
            self.app.processEvents()

    def test_manual_disconnect_does_not_reconnect_on_the_next_state_poll(self):
        self.wait_idle()
        self.window.host.setEditText('192.168.1.10')
        self.window.mode.setCurrentIndex(1)
        self.window.user.setText('nas')
        self.window.password.setText('fixture-only')
        self.window.remember.setChecked(True)
        self.window.connect_nas()
        self.wait_idle()
        self.window.disconnect_nas()
        self.wait_idle()
        before = sum(method == 'connect' for method, _, _ in self.client.calls)
        self.window.apply_state({'state': 'Running', 'scope': 'a' * 64})
        self.wait_idle()
        after = sum(method == 'connect' for method, _, _ in self.client.calls)
        self.assertEqual(before, after)
        self.assertFalse(self.window.connected)

    def test_connect_without_remember_forgets_both_known_tailnet_scopes(self):
        self.wait_idle()
        host = '100.64.1.20'
        self.window.profile = {'host': host, 'user': 'nas', 'remember': True,
                               'remote': True, 'network_scope': 'a' * 64}
        self.window._network_scope = 'b' * 64
        self.window.host.setEditText(host)
        self.window.user.setText('nas')
        self.window.mode.setCurrentIndex(0)
        self.window.remember.setChecked(False)
        self.window.password.setText('fixture-only')
        scopes = []
        self.vault.forget = lambda _host, _user: scopes.append(self.vault.scope)
        self.window.connect_nas()
        self.wait_idle()
        self.assertEqual(set(scopes), {'a' * 64, 'b' * 64})
        self.assertFalse(self.window.profile['remember'])
        self.assertEqual(self.window.profile['network_scope'], 'b' * 64)


if __name__ == '__main__':
    unittest.main()
