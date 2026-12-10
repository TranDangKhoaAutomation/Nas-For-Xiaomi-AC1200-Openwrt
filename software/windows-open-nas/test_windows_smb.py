import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

import windows_smb as smb

class NativeSMBTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='mynas-native-smb-test-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'share'
        self.root.mkdir()
        self.client=smb.WindowsSMB()
        self.client.host='192.168.1.1'
        self.client.shares=['data']
        self.client._root=lambda: self.root

    def test_native_path_rejects_absolute_traversal_and_devices(self):
        for path in ('../file','x/../file','/file','C:\\file','CON','x/NUL.txt','x.','x:stream'):
            with self.assertRaises(ValueError):
                smb.relative_parts(path)
        self.assertEqual(smb.relative_parts('a/b.txt'),['a','b.txt'])

    def test_mount_list_create_rename_and_non_recursive_remove(self):
        result=self.client.call('mount',{'share':'data'})
        self.assertEqual(result['entries'],[])
        self.client.call('mkdir',{'path':'dir'})
        (self.root/'dir'/'a.txt').write_text('fixture',encoding='utf-8')
        self.assertEqual(self.client.call('list',{'path':'dir'})['entries'][0]['name'],'a.txt')
        with self.assertRaises(OSError):
            self.client.call('remove',{'path':'dir'})
        self.client.call('rename',{'from':'dir/a.txt','to':'dir/b.txt'})
        self.assertEqual(self.client.call('media_info',{'path':'dir/b.txt'})['size'],7)
        self.assertEqual(self.client.call('media',{'remote_path':'dir/b.txt'})['local_file'],str(self.root/'dir'/'b.txt'))
        self.client.call('remove',{'path':'dir/b.txt'})
        self.client.call('remove',{'path':'dir'})
        self.assertEqual(self.client.call('list')['entries'],[])

    def test_transfer_no_overwrite_batch_progress_and_cleanup(self):
        self.client.call('mount',{'share':'data'})
        source=Path(self.temp.name)/'source.txt'
        source.write_bytes(b'abc'*4096)
        batch=self.client.call('batch_begin')
        self.client.call('upload',{'source':str(source),'remote_path':'uploaded.txt'})
        self.assertEqual((self.root/'uploaded.txt').read_bytes(),source.read_bytes())
        with self.assertRaises(FileExistsError):
            self.client.call('upload',{'source':str(source),'remote_path':'uploaded.txt'})
        downloaded=Path(self.temp.name)/'downloaded.txt'
        self.client.call('download',{'remote_path':'uploaded.txt','destination':str(downloaded)})
        self.assertEqual(downloaded.read_bytes(),source.read_bytes())
        self.assertGreaterEqual(self.client.call('transfer')['done'],len(source.read_bytes())*2)
        self.client.call('batch_end',batch)
        self.assertEqual(list(self.root.glob('.mynas-*.part')),[])
        self.client.call('disconnect')

    def test_cancellation_removes_only_owned_partial_file(self):
        self.client.call('mount',{'share':'data'})
        source=Path(self.temp.name)/'source.txt'
        source.write_bytes(b'abc')
        batch=self.client.call('batch_begin')
        self.client.call('cancel')
        with self.assertRaises(InterruptedError):
            self.client.call('upload',{'source':str(source),'remote_path':'cancelled.txt'})
        self.client.call('batch_end',batch)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_scope_guard_before_authentication_and_share_enumeration(self):
        self.client.disconnect()
        with patch.object(smb.vpn,'require_peer',side_effect=RuntimeError('scope mismatch')), patch.object(smb,'authenticate') as auth:
            with self.assertRaisesRegex(RuntimeError,'scope mismatch'):
                self.client.connect({'host':'100.114.53.95','system_scope':'bad','user':'fixture','password':'fixture'})
            auth.assert_not_called()
        with patch.object(smb.vpn,'require_peer'), patch.object(smb,'authenticate') as auth, patch.object(smb,'enumerate_shares',return_value=['BITLOCKER','DANGKHOA']), patch.object(smb.vpn,'enable_windows_alias',return_value=True) as alias, patch.object(smb.vpn,'windows_alias_ready',return_value=True):
            result=self.client.connect({'host':'mynas','system_scope':'scope','user':'fixture','password':'fixture','share_hint':'BITLOCKER'})
            self.assertEqual(result['route'],'windows-smb')
            self.assertEqual(result['shares'],['BITLOCKER','DANGKHOA'])
            self.assertTrue(result['alias_ready'])
            alias.assert_called_once_with('scope')
            self.assertEqual(auth.call_count,2)
            self.assertEqual(auth.call_args_list[0].args[0],r'\\100.114.53.95\IPC$')
            self.assertEqual(auth.call_args_list[1].args[0],r'\\mynas\IPC$')

    def test_alias_error_preserves_primary_nas_connection(self):
        with patch.object(smb.vpn,'require_peer'), patch.object(smb,'authenticate') as auth, patch.object(smb,'enumerate_shares',return_value=['BITLOCKER','DANGKHOA']), patch.object(smb.vpn,'enable_windows_alias',side_effect=RuntimeError('alias conflict')):
            result=self.client.connect({'host':'100.114.53.95','system_scope':'scope','user':'fixture','password':'fixture','share_hint':'BITLOCKER'})
            self.assertFalse(result['alias_ready'])
            self.assertEqual(result['shares'],['BITLOCKER','DANGKHOA'])
            auth.assert_called_once()

    def test_enumeration_denied_falls_back_to_hint_with_warning(self):
        with patch.object(smb,'authenticate'), patch.object(smb,'enumerate_shares',side_effect=smb.EngineError('denied')), patch.object(smb.os,'scandir',return_value=os.scandir(self.root)):
            result=self.client.connect({'host':'192.168.1.1','user':'fixture','password':'fixture','share_hint':'data'})
            self.assertEqual(result['shares'],['data'])
            self.assertTrue(result['share_warning'])

    def test_alias_recovery_does_not_touch_ip_sessions(self):
        alias=r'\\mynas\IPC$'
        ip=r'\\100.114.53.95\IPC$'
        with patch.object(smb,'list_network_uses',return_value=[('',alias,2,0),('',ip,2,0)]), patch.object(smb,'cancel_unused_connection',return_value=0) as cancel:
            self.assertEqual(smb.recover_stale_sessions('mynas'),[alias])
            cancel.assert_called_once_with(alias)

    def test_recovery_only_unused_disconnected_same_host(self):
        base=chr(92)*2+'100.114.53.95'+chr(92)
        stale=base+'IPC$'
        rows=[('',stale,2,0),('Z:',base+'mapped',2,0),
              ('',base+'open',2,1),('',base+'live',0,0),
              ('',base+'duplicate',2,0),('',base+'duplicate',0,0),
              ('',chr(92)*2+'192.168.1.2'+chr(92)+'other',2,0)]
        with patch.object(smb,'list_network_uses',return_value=rows), patch.object(smb,'cancel_unused_connection',return_value=0) as cancel:
            self.assertEqual(smb.recover_stale_sessions('100.114.53.95'),[stale])
            cancel.assert_called_once_with(stale)

    def test_scope_change_blocks_file_access(self):
        self.client.share='data'
        self.client.scope='scope'
        self.client.host='100.114.53.95'
        self.client._route_time=0
        with patch.object(smb.vpn,'require_peer',side_effect=RuntimeError('scope changed')):
            with self.assertRaisesRegex(RuntimeError,'scope changed'):
                self.client.call('list')

    def test_routed_client_does_not_send_windows_authentication_to_go(self):
        native=Mock()
        native.connect.return_value={'shares':['data'],'route':'windows-smb'}
        embedded=Mock()
        embedded._process=None
        routed=smb.RoutedClient(embedded=embedded,native=native)
        routed.call('connect',{'host':'100.114.53.95','remote':False,'system_scope':'scope'})
        self.assertTrue(routed.native_active)
        embedded.call.assert_not_called()
        routed.call('list',{'path':''})
        native.call.assert_called_with('list',{'path':''},timeout=30)
        routed.call('disconnect')
        self.assertFalse(routed.native_active)
        routed.call('connect',{'remote':True,'system_scope':'scope','share_hint':'data'})
        embedded.call.assert_called_with('connect',{'remote':True},timeout=30)

def verify_live_share(host,share):
    """Opt-in integration test using an already authenticated Windows SMB session.
    Only newly created, uniquely named test folders may be modified.
    """
    import system_network as vpn
    state=vpn.status()
    vpn.require_peer(host,state['scope'])
    client=smb.WindowsSMB()
    client.host,client.scope,client.shares=host,state['scope'],[smb.component(share)]
    client.call('mount',{'share':share})
    remote_name='mynas-live-check-'+__import__('uuid').uuid4().hex
    owned=client.path(remote_name,missing=True)
    with tempfile.TemporaryDirectory(prefix='mynas-live-check-') as folder:
        local=Path(folder)
        source=local/'fixture.txt'
        source.write_bytes(b'MyNas Windows SMB verification\n'*64)
        client.call('mkdir',{'path':remote_name})
        try:
            batch=client.call('batch_begin')
            try:
                client.call('upload',{'source':str(source),'remote_path':remote_name+'/fixture.txt'})
                client.call('download',{'remote_path':remote_name+'/fixture.txt','destination':str(local/'download.txt')})
            finally:
                client.call('batch_end',batch)
            assert source.read_bytes()==(local/'download.txt').read_bytes()
            client.call('rename',{'from':remote_name+'/fixture.txt','to':remote_name+'/verified.txt'})
            assert client.call('media_info',{'path':remote_name+'/verified.txt'})['size']==source.stat().st_size
            client.call('remove',{'path':remote_name+'/verified.txt'})
            client.call('remove',{'path':remote_name})
            print('Live Windows SMB: mount, mkdir, upload, download, rename, stat and remove passed.')
        finally:
            if owned.exists():
                # The uniquely created test folder contains only our fixtures.
                import shutil
                shutil.rmtree(owned)
            assert not owned.exists()
            client.disconnect()
    assert not local.exists()
    print('Owned local and NAS test folders removed.')

if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--live-share':
        verify_live_share(sys.argv[2],sys.argv[3])
    elif len(sys.argv)==3 and sys.argv[1]=='--repair-stale':
        host=smb.valid_host(sys.argv[2])
        state=smb.vpn.status()
        smb.vpn.require_peer(host,state['scope'])
        print('Stale sessions removed:',len(smb.recover_stale_sessions(host)))
        print('Remaining sessions for exact NAS IP:',[(local or '(no drive)', status, refs)
              for local,remote,status,refs in smb.list_network_uses()
              if remote.casefold().startswith(chr(92)*2+host.casefold()+chr(92))])
    else:
        unittest.main()
