"""Offscreen MainWindow and tray-reopen checks with an isolated fake engine."""
import os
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
    @classmethod
    def setUpClass(cls):
        cls.app = application(Path(__file__).parent / 'assets' / 'khoa-nas.ico')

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

    def test_construction_starts_fake_engine_and_applies_initial_state(self):
        self.wait_idle()
        self.assertTrue(self.client.started)
        self.assertTrue(self.window.engine_started)
        self.assertEqual(self.window.network_status.text(), 'Chưa đăng nhập Tailscale')
        self.assertEqual(self.window.tabs.currentIndex(), 2)
        self.assertTrue(self.window.login_button.isEnabled())
        self.assertFalse(self.window.discover_button.isEnabled())
        self.assertFalse(self.vault.calls)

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
