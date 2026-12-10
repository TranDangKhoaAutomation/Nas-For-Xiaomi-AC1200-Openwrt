"""Exercise real private pipes; no NAS, VPN service or account credentials."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

from desktop_client import CredentialVault, DesktopClient, EngineError, friendly_engine_error, load_profile, save_profile


ENGINE = r'''
import json, sys, threading, time
sys.stdout.reconfigure(encoding='utf-8')
sys.stdin.reconfigure(encoding='utf-8')
lock = threading.Lock()
threads = []
progress = 0
cancelled = threading.Event()
def respond(request):
    global progress
    method = request['method']
    if method == 'delay': time.sleep(request['params']['seconds'])
    if method == 'exit': return
    response = {'id': request['id'], 'result': request['params']}
    if method == 'upload':
        cancelled.clear();progress = 0
        end = time.monotonic() + request['params'].get('seconds', .3)
        while time.monotonic() < end and not cancelled.wait(.02):
            if request['params'].get('progress', True): progress += 1
        if cancelled.is_set(): response = {'id':request['id'], 'error':'Đã hủy truyền mẫu'}
    elif method == 'transfer': response['result'] = {'done':progress,'active':True}
    elif method == 'cancel': cancelled.set()
    if method == 'failure': response = {'id':request['id'], 'error':'Mật khẩu SMB chưa đúng.'}
    with lock:
        print(json.dumps(response, ensure_ascii=False), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    if request['method'] == 'exit': break
    thread = threading.Thread(target=respond, args=(request,))
    threads.append(thread);thread.start()
    if request['method'] == 'stop': break
for thread in threads: thread.join()
'''


class ClientTests(unittest.TestCase):
    def client(self, directory):
        def launch(argv, **kwargs):
            self.argv = argv
            return subprocess.Popen([sys.executable, '-B', '-c', ENGINE], **kwargs)
        value = DesktopClient(sys.executable, Path(directory) / 'state', launch)
        self.addCleanup(value.close)
        return value

    def test_private_pipe_correlates_concurrent_replies_and_keeps_password_off_argv(self):
        with tempfile.TemporaryDirectory(prefix='mynas-pipe-') as directory:
            client = self.client(directory)
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                slow = pool.submit(client.call, 'delay', {'seconds': 0.15, 'password': 'fixture-only'})
                fast = pool.submit(client.call, 'echo', {'name': 'Ảnh mẫu'})
                self.assertEqual(fast.result()['name'], 'Ảnh mẫu')
                self.assertEqual(slow.result()['password'], 'fixture-only')
            self.assertEqual(self.argv, [sys.executable])
            client.close()
            self.assertEqual(client._process.poll(), 0)

    def test_error_timeout_and_engine_exit_are_actionable(self):
        with tempfile.TemporaryDirectory(prefix='mynas-pipe-') as directory:
            client = self.client(directory)
            with self.assertRaisesRegex(EngineError, 'SMB'):
                client.call('failure')
            with self.assertRaisesRegex(EngineError, 'phản hồi quá lâu'):
                client.call('delay', {'seconds': 0.2}, timeout=0.01)
            self.assertEqual(client.call('echo', {'after': True}), {'after': True})
            with self.assertRaisesRegex(EngineError, 'đã dừng'):
                client.call('exit', timeout=2)
            client.close()

    def test_missing_packaged_engine_explains_reinstall(self):
        with tempfile.TemporaryDirectory(prefix='mynas-pipe-') as directory:
            client = DesktopClient(Path(directory) / 'missing.exe', directory)
            with self.assertRaisesRegex(EngineError, 'Bản cài thiếu'):
                client.call('state')
            client.close()

    def test_large_transfer_is_not_abandoned_at_an_overall_deadline_while_progressing(self):
        with tempfile.TemporaryDirectory(prefix='mynas-pipe-') as directory:
            client = self.client(directory)
            client.transfer_idle_timeout = 0.12
            client.call('echo')
            self.assertEqual(client.call('upload', {'seconds':0.3,'progress':True},timeout=0.01)['seconds'],0.3)
            client.close()

    def test_stalled_transfer_is_cancelled_before_reporting_failure(self):
        with tempfile.TemporaryDirectory(prefix='mynas-pipe-') as directory:
            client = self.client(directory)
            client.transfer_idle_timeout = 0.12
            client.call('echo')
            with self.assertRaisesRegex(EngineError,'Đã dừng truyền'):
                client.call('upload',{'seconds':1,'progress':False},timeout=0.01)
            self.assertEqual(client.call('echo',{'alive':True}),{'alive':True})
            client.close()

    def test_profile_allowlist_never_serializes_password_or_auth_url(self):
        with tempfile.TemporaryDirectory(prefix='mynas-profile-') as directory:
            profile = {'host': '192.168.1.1', 'user': 'nas', 'remember': True,
                       'password': 'must-not-be-written', 'auth_url': 'secret-link'}
            save_profile(directory, profile)
            text = (Path(directory) / 'desktop-profile.json').read_text(encoding='utf-8')
            self.assertNotIn('must-not', text)
            self.assertNotIn('secret-link', text)
            self.assertEqual(load_profile(directory), {'host': '192.168.1.1', 'user': 'nas', 'remember': True})

    def test_vault_targets_distinguish_tailnet_accounts_with_the_same_ip(self):
        self.assertNotEqual(CredentialVault.target('100.64.1.2', 'nas', 'account-a'),
                            CredentialVault.target('100.64.1.2', 'nas', 'account-b'))
        self.assertNotEqual(CredentialVault.target('100.64.1.2', 'nas', 'lan'),
                            CredentialVault.target('100.64.1.2', 'nas', 'account-a'))

    def test_backend_errors_give_actions_without_private_url_capabilities(self):
        self.assertIn('quyền', friendly_engine_error('STATUS_ACCESS_DENIED'))
        self.assertIn('chỉ đọc', friendly_engine_error('read-only file system'))
        self.assertIn('ứng dụng', friendly_engine_error('STATUS_SHARING_VIOLATION'))
        self.assertIn('vẫn còn dữ liệu', friendly_engine_error('directory not empty'))
        self.assertNotIn('secret-token', friendly_engine_error('Không mở được http://127.0.0.1:1234/secret-token'))
        self.assertIn('đăng nhập SMB', friendly_engine_error('STATUS_LOGON_FAILURE'))
        self.assertIn('chữ ký SMB', friendly_engine_error('invalid signature'))
        self.assertIn('không hỗ trợ', friendly_engine_error('STATUS_NOT_SUPPORTED'))
        self.assertIn('STATUS_CUSTOM_FAILURE', friendly_engine_error('response error: STATUS_CUSTOM_FAILURE'))
        self.assertNotIn('secret-credential', friendly_engine_error('response error: secret-credential'))

    @unittest.skipUnless(os.name == 'nt', 'Windows Credential Manager')
    def test_real_windows_vault_roundtrip_only_owns_disposable_target(self):
        vault = CredentialVault()
        host = 'fixture-' + uuid.uuid4().hex
        user, password = 'mynas-test', 'Mật-khẩu-fixture-123'
        try:
            vault.save(host, user, password)
            self.assertEqual(vault.load(host, user), password)
        finally:
            vault.forget(host, user)
        self.assertEqual(vault.load(host, user), '')


if __name__ == '__main__':
    unittest.main()
