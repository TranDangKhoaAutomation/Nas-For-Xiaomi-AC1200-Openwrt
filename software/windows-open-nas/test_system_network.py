"""Tests for the official system VPN bootstrap, without changing the Windows network."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import system_network as vpn

HOST = '100.114.53.95'
def sample():
    return {'BackendState':'Running','Self':{'ID':'node-test','UserID':42},
        'CurrentTailnet':{'Name':'test.example','MagicDNSSuffix':'test.ts.net'},
        'TailscaleIPs':['100.100.1.2','fd7a:115c:a1e0::1'],
        'Peer':{'peer':{'HostName':'nas','TailscaleIPs':[HOST,'8.8.8.8'],'Online':True}}}

class SystemNetworkTests(unittest.TestCase):
    def test_alias_hosts_append_safe_and_idempotent(self):
        existing = b'# comment\r\n127.0.0.1 localhost\r\n'
        addition = vpn.alias_hosts_append(existing)
        self.assertIn(b'100.114.53.95 mynas', addition)
        self.assertEqual(vpn.alias_hosts_append(existing + addition), b'')
        self.assertEqual(vpn.alias_hosts_append(b'100.114.53.95 MYNAS # manual'), b'')
        for raw in (b'192.168.1.7 MYNAS', b'::1 mynas.', b'100.114.53.95 mynas\n192.168.0.1 mynas', b'a\x00b'):
            with self.assertRaises(ValueError):
                vpn.alias_hosts_append(raw)

    def test_alias_enable_requires_correct_vpn_and_resolution(self):
        with patch.object(vpn, 'require_peer', side_effect=RuntimeError('wrong scope')), \
             patch.object(vpn.net, 'elevated_windows_alias') as elevated:
            with self.assertRaises(RuntimeError):
                vpn.enable_windows_alias('invalid')
            elevated.assert_not_called()
        with patch.object(vpn, 'require_peer') as guard, patch.object(vpn, '_check_alias_conflict'), \
             patch.object(vpn, 'windows_alias_ready', side_effect=[False, True]), \
             patch.object(vpn.net, 'elevated_windows_alias') as elevated:
            self.assertTrue(vpn.enable_windows_alias('valid'))
            elevated.assert_called_once_with()
            self.assertEqual(guard.call_count, 2)

    def test_status_and_identity(self):
        state = vpn.parse_status(sample())
        self.assertEqual(state['state'], 'Running')
        self.assertEqual(len(state['scope']), 64)
        self.assertEqual(state['ips'], ['100.100.1.2'])
        self.assertEqual([p['ip'] for p in state['peers']], [HOST])
        new = sample(); new['Self']['UserID'] = 43
        self.assertNotEqual(state['scope'], vpn.parse_status(new)['scope'])
        self.assertEqual(vpn.parse_status({'BackendState':'Stopped','TailscaleIPs':None})['scope'], '')
    def test_auth_urls(self):
        self.assertEqual(vpn.login_url('https://login.tailscale.com/a/test'), 'https://login.tailscale.com/a/test')
        for bad in ('http://login.tailscale.com/a','https://login.tailscale.com.evil.example/a','https://x@login.tailscale.com/a','https://login.tailscale.com:99/a'):
            self.assertEqual(vpn.login_url(bad), '')
    def test_missing_install_and_stopped_status(self):
        with patch.object(vpn,'dependency_ready',return_value=False):
            self.assertEqual(vpn.status()['state'],'Missing')
        with patch.object(vpn,'dependency_ready',return_value=True), patch.object(vpn.net,'legacy_active',return_value=False), patch.object(vpn.net,'service_state',return_value=4), patch.object(vpn,'_cli',return_value=subprocess.CompletedProcess([],0,'{"BackendState":"Stopped"}','')):
            self.assertEqual(vpn.status()['state'],'Stopped')
    def test_existing_install_not_replaced(self):
        with patch.object(vpn.net,'dependency_ready',return_value=True), patch.object(vpn,'status',return_value={'state':'Stopped'}), patch.object(vpn.net,'elevated_action') as elevate:
            self.assertEqual(vpn.install()['state'],'Stopped')
            elevate.assert_not_called()
    def test_dependency_checks_own_service_not_legacy(self):
        with patch.object(vpn.net,'service_state',return_value=None) as state:
            self.assertFalse(vpn.net.dependency_ready())
            state.assert_called_once_with('MyNasNetwork')
    def test_legacy_conflict_never_falls_back_to_legacy_cli(self):
        with patch.object(vpn,'dependency_ready',return_value=True), patch.object(vpn.net,'legacy_active',return_value=True), patch.object(vpn,'_cli') as cli, patch.object(vpn,'_elevated_action') as elevation:
            self.assertEqual(vpn.status()['state'],'Conflict')
            with self.assertRaisesRegex(RuntimeError,'Tailscale cũ'):
                vpn.connect()
            cli.assert_not_called()
            elevation.assert_not_called()
    def test_installer_dialog_automatically_installs_missing_dependency(self):
        from setup_ui import application, ensure_network_component
        import open_nas
        app=application(open_nas.asset('mynas.ico'))
        def install(progress):
            progress('Testing')
            return {'state':'Stopped','restart_required':False}
        with patch.object(vpn,'dependency_ready',return_value=False), patch.object(vpn,'install',side_effect=install) as mock_install:
            ensure_network_component()
            mock_install.assert_called_once()
    def test_installer_dialog_skips_existing_dependency(self):
        from setup_ui import ensure_network_component
        with patch.object(vpn,'dependency_ready',return_value=True), patch.object(vpn,'install') as mock_install:
            ensure_network_component()
            mock_install.assert_not_called()
    def test_verified_embedded_installer(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            target=root/'MyNasNetworkSetup.exe'
            payload=b'test installer'
            target.write_bytes(payload)
            manifest={'service':'MyNasNetwork','socket':vpn.net.PIPE,'installer':{'sha256':hashlib.sha256(payload).hexdigest(),'bytes':len(payload)}}
            (root/'bundle.json').write_text(json.dumps(manifest),encoding='utf-8')
            self.assertEqual(vpn.verify_bundle(root),target)
            target.write_bytes(b'bad installer!')
            with self.assertRaises(RuntimeError):
                vpn.verify_bundle(root)
    def test_bundle_wrong_service_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'bundle.json').write_text(json.dumps({'service':'Tailscale','socket':vpn.net.PIPE}),encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'danh tính'):
                vpn.verify_bundle(root)
    def test_install_path_missing_elevates_own_installer(self):
        with patch.object(vpn.net,'dependency_ready',side_effect=[False,True]), patch.object(vpn.net,'verify_bundle') as verify, patch.object(vpn.net,'elevated_action') as elevate, patch.object(vpn,'status',return_value={'state':'Stopped'}):
            self.assertEqual(vpn.install()['state'],'Stopped')
            verify.assert_called_once()
            elevate.assert_called_once_with('install')
    def test_route_and_scope_validation(self):
        state=vpn.parse_status(sample())
        mock_socket=MagicMock()
        mock_socket.__enter__.return_value.getsockname.return_value=('100.100.1.2',12345)
        with patch.object(vpn,'status',return_value=state), patch.object(vpn.socket,'socket',return_value=mock_socket):
            self.assertEqual(vpn.require_peer(HOST,state['scope'])['state'],'Running')
            with self.assertRaises(RuntimeError):
                vpn.require_peer(HOST,'x'*64)
            with self.assertRaises(RuntimeError):
                vpn.require_peer('100.100.1.8',state['scope'])
            mock_socket.__enter__.return_value.getsockname.return_value=('192.168.1.5',12345)
            with self.assertRaises(RuntimeError):
                vpn.require_peer(HOST,state['scope'])
    def test_unc_scope(self):
        state=vpn.parse_status(sample())
        remote=chr(92)*2+HOST+chr(92)+'share'
        lan=chr(92)*2+'192.168.1.1'+chr(92)+'share'
        self.assertEqual(vpn.unc_scope(remote,state),state['scope'])
        self.assertEqual(vpn.unc_scope(lan,state),'')
        self.assertEqual(vpn.check_unc(lan,''),lan)
        with self.assertRaises(RuntimeError):
            vpn.check_unc(remote,'')
        with self.assertRaises(ValueError):
            vpn.unc_scope(remote,{'state':'Stopped'})
    def test_connect_uses_own_service_and_validated_login(self):
        state=vpn.empty('NeedsLogin')
        with patch.object(vpn.net,'service_state',return_value=4), patch.object(vpn.net,'legacy_active',return_value=False), patch.object(vpn,'_cli',return_value=subprocess.CompletedProcess([],1,'https://login.tailscale.com/a/test','')) as cli, patch.object(vpn,'status',side_effect=[dict(state),dict(state)]):
            self.assertEqual(vpn.connect()['url'],'https://login.tailscale.com/a/test')
            args=cli.call_args.args[0]
            self.assertIn('--unattended=true',args)
            self.assertIn('--accept-dns=false',args)
            self.assertIn('--accept-routes=false',args)
            self.assertIn('--shields-up=true',args)
            self.assertTrue(any(a.startswith('--hostname=mynas-') for a in args))

    def test_timeout_preserves_valid_login_url_without_reset(self):
        state=vpn.empty('NeedsLogin')
        error=subprocess.TimeoutExpired(['MyNasNetCtl','up'],25,output=b'https://login.tailscale.com/a/test')
        with patch.object(vpn.net,'service_state',return_value=4), patch.object(vpn.net,'legacy_active',return_value=False), patch.object(vpn,'_cli',side_effect=error), patch.object(vpn,'status',side_effect=[dict(state),dict(state)]):
            self.assertEqual(vpn.connect()['url'],'https://login.tailscale.com/a/test')

    def test_cutover_only_after_explicit_consent(self):
        state=vpn.empty('NeedsLogin')
        with patch.object(vpn,'status',side_effect=[vpn.empty('Conflict'),dict(state),dict(state)]), patch.object(vpn.net,'service_state',return_value=1), patch.object(vpn.net,'legacy_active',return_value=True), patch.object(vpn,'_elevated_action') as elevated, patch.object(vpn,'_cli',return_value=subprocess.CompletedProcess([],0,'','')):
            self.assertEqual(vpn.connect(allow_switch=True)['state'],'NeedsLogin')
            elevated.assert_called_once_with('activate')

if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--verify-installer':
        print('Embedded installer verified:',vpn.verify_bundle(Path(sys.argv[2])).name)
    elif len(sys.argv) == 3 and sys.argv[1] == '--engine-direct-check':
        # Check the packaged helper accepts LAN-mode RPC without starting tsnet.
        # Empty username is intentionally rejected before opening any SMB socket.
        from PyInstaller.archive.readers import CArchiveReader
        from desktop_client import DesktopClient, EngineError
        archive = CArchiveReader(sys.argv[2])
        names = [name for name in archive.toc if name.replace(chr(92), '/') == 'native/mynas-network.exe']
        assert len(names) == 1
        with tempfile.TemporaryDirectory(prefix='mynas-direct-engine-check-') as directory:
            root = Path(directory)
            binary = root/'mynas-network.exe'
            binary.write_bytes(archive.extract(names[0]))
            client = DesktopClient(executable=binary,state_dir=root/'tailnet')
            try:
                try:
                    client.call('connect', {'host':'192.168.1.1','user':'','password':'','domain':'','remote':False}, timeout=8)
                    raise AssertionError('Unexpected successful authentication with empty username')
                except EngineError as error:
                    assert 'tài khoản SMB' in str(error), str(error)
                    print('Direct SMB RPC recognized without private Tailscale startup.',flush=True)
            finally:
                client.close()
        assert not root.exists()
        print('Native test workspace removed.',flush=True)
    elif len(sys.argv) == 3 and sys.argv[1] == '--live-vpn':
        import socket
        host=sys.argv[2]
        state=vpn.connect()
        assert state['state']=='Running', state['state']
        vpn.require_peer(host,state['scope'])
        print('Live Windows VPN activation and peer route passed.',flush=True)
        with socket.create_connection((host,445),timeout=8):
            print('NAS TCP 445 reachable via VPN.',flush=True)
        from network_drives import connect_drive, disconnect_drive, mapped_target, free_letter
        from test_control_center import verify_live_share
        unc=chr(92)*2+host+chr(92)+'DANGKHOA'
        # Use Windows' existing credentials only. No password extraction or
        # guessing; one attempted mapping, only a free letter, no persistence.
        letter=free_letter()
        try:
            actual=connect_drive(unc,letter,persistent=False)
            assert actual==letter
            print('Temporary SMB mapping established:',letter,flush=True)
            verify_live_share(letter+chr(92))
        finally:
            if mapped_target(letter).casefold()==unc.casefold():
                disconnect_drive(letter,unc)
                print('Temporary mapping removed.',flush=True)
    elif sys.argv[1:] == ['--status-check']:
        result=vpn.status()
        print(json.dumps({'state':result['state'],'scope_present':bool(result['scope']),
            'ip_count':len(result['ips']),'peer_count':len(result['peers'])}))
    else:
        unittest.main()
