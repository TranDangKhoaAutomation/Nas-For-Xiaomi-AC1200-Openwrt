"""Control center behavior, isolated from the real NAS and user's folders."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from folder_sync import sync_pair
from network_drives import unc_path, free_letter, connect_drive, disconnect_drive

class FolderSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mynas-sync-test-')
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.a, self.b, self.state = root/'local', root/'remote', root/'state.json'
        self.a.mkdir(); self.b.mkdir()

    def run_sync(self, mode='both'):
        return sync_pair(self.a, self.b, self.state, mode)

    def test_initial_both_and_incremental_changes(self):
        (self.a/'a.txt').write_text('a')
        (self.b/'b.txt').write_text('b')
        result = self.run_sync()
        self.assertEqual(result['files'], 2)
        self.assertEqual((self.a/'b.txt').read_text(), 'b')
        self.assertEqual((self.b/'a.txt').read_text(), 'a')
        self.assertEqual(self.run_sync()['files'], 0)
        (self.a/'a.txt').write_text('a2')
        (self.b/'b.txt').write_text('b2')
        self.assertEqual(self.run_sync()['files'], 2)
        self.assertEqual((self.b/'a.txt').read_text(), 'a2')
        self.assertEqual((self.a/'b.txt').read_text(), 'b2')

    def test_conflicts_preserve_both(self):
        (self.a/'a.txt').write_text('local')
        (self.b/'a.txt').write_text('remote')
        self.assertEqual(self.run_sync()['conflicts'], ['a.txt'])
        self.assertEqual((self.a/'a.txt').read_text(), 'local')
        self.assertEqual((self.b/'a.txt').read_text(), 'remote')
        (self.b/'a.txt').write_text('local')
        self.run_sync()
        (self.a/'a.txt').write_text('local2')
        (self.b/'a.txt').write_text('remote2')
        self.assertEqual(self.run_sync()['conflicts'], ['a.txt'])
        self.assertEqual((self.b/'a.txt').read_text(), 'remote2')

    def test_delete_never_propagates_and_offline_fails(self):
        (self.a/'a.txt').write_text('a')
        self.run_sync()
        (self.a/'a.txt').unlink()
        self.run_sync()
        self.assertEqual((self.a/'a.txt').read_text(), 'a')
        self.b.rename(self.b.with_name('offline'))
        with self.assertRaises(OSError):
            self.run_sync()
        self.assertTrue((self.a/'a.txt').exists())

    def test_excludes_and_one_way(self):
        (self.a/'nested').mkdir()
        (self.a/'nested'/'keep.txt').write_text('yes')
        (self.a/'ignore.tmp').write_text('no')
        (self.b/'remote.txt').write_text('remote only')
        self.run_sync('upload')
        self.assertTrue((self.b/'nested'/'keep.txt').exists())
        self.assertFalse((self.b/'ignore.tmp').exists())
        self.assertFalse((self.a/'remote.txt').exists())
        (self.b/'nested'/'keep.txt').write_text('remote change')
        result = self.run_sync('upload')
        self.assertEqual(len(result['conflicts']), 1)
        self.assertEqual((self.b/'nested'/'keep.txt').read_text(), 'remote change')

    def test_reject_overlap(self):
        with self.assertRaises(ValueError):
            sync_pair(self.a, self.a, self.state)
        (self.a/'nested').mkdir()
        with self.assertRaises(ValueError):
            sync_pair(self.a, self.a/'nested', self.state)

class DriveTests(unittest.TestCase):
    def test_unc_private_only(self):
        self.assertEqual(unc_path(r'\\192.168.1.1\DANGKHOA'), r'\\192.168.1.1\DANGKHOA')
        for path in (r'\\8.8.8.8\data', r'\\192.168.1.1\data\..', r'\\192.168.1.1\data&cmd'):
            with self.assertRaises(ValueError):
                unc_path(path)
        with self.assertRaises(ValueError):
            unc_path(r'\\192.168.1.1\share\child', share_only=True)

    def test_mynas_unc_canonicalization(self):
        self.assertEqual(unc_path(r'\\mynas\DANGKHOA\HDD'), r'\\100.114.53.95\DANGKHOA\HDD')
        self.assertEqual(unc_path(r'\\MYNAS\DANGKHOA', share_only=True), r'\\100.114.53.95\DANGKHOA')
        with self.assertRaises(ValueError):
            unc_path(r'\\mynas\DANGKHOA\..')

    def test_auto_and_random_use_only_free_letters(self):
        with patch('network_drives.occupied', side_effect=lambda letter: letter not in ('Y:', 'X:')):
            self.assertEqual(free_letter(), 'Y:')
            self.assertIn(free_letter(True), ('Y:', 'X:'))

    def test_disconnect_retries_busy_without_force(self):
        target = r'\\192.168.1.1\data'
        with patch('network_drives.mapped_target', return_value=target), patch('network_drives._api') as api, patch('network_drives.time.sleep') as sleep:
            cancel = api.return_value.WNetCancelConnection2W
            cancel.side_effect = [2401,2404,0]
            disconnect_drive('Z:',target)
            self.assertEqual(cancel.call_count,3)
            self.assertEqual(sleep.call_count,2)
            self.assertTrue(all(args.args[2] is False for args in cancel.call_args_list))
            cancel.side_effect = None
            cancel.return_value = 2401
            cancel.reset_mock()
            with self.assertRaisesRegex(OSError,'Đóng tệp'):
                disconnect_drive('Z:',target)
            self.assertEqual(cancel.call_count,4)

    def test_disconnect_rechecks_mapping_after_retry(self):
        target = r'\\192.168.1.1\data'
        with patch('network_drives.mapped_target', side_effect=[target,r'\\192.168.1.1\other']), patch('network_drives._api') as api, patch('network_drives.time.sleep'):
            cancel = api.return_value.WNetCancelConnection2W
            cancel.return_value = 2401
            with self.assertRaises(ValueError):
                disconnect_drive('Z:',target)
            cancel.assert_called_once()

    def test_does_not_overwrite_unrelated_drive(self):
        with patch('network_drives.mapped_target', return_value=r'\\192.168.1.1\other'), patch('network_drives.occupied', return_value=True):
            with self.assertRaises(ValueError):
                connect_drive(r'\\192.168.1.1\data', 'Z:')
            with self.assertRaises(ValueError):
                disconnect_drive('Z:', r'\\192.168.1.1\data')

def verify_live_share(share):
    """Explicit opt-in; only a newly created temporary directory is touched."""
    from network_drives import mapped_target
    root = Path(share)
    if not root.is_dir() or len(root.drive) != 2 or not mapped_target(root.drive):
        raise ValueError('Expected an existing Windows mapped network drive.')
    with tempfile.TemporaryDirectory(prefix='mynas-local-check-') as local, tempfile.TemporaryDirectory(
            prefix='mynas-smb-check-', dir=root) as remote:
        local, remote = Path(local), Path(remote)
        a, b = local/'data', remote/'data'
        a.mkdir(); b.mkdir()
        state = local/'state.json'
        (a/'upload.txt').write_text('MyNas upload check', encoding='utf-8')
        (b/'download.txt').write_text('MyNas download check', encoding='utf-8')
        result = sync_pair(a, b, state)
        assert result['files'] == 2 and not result['errors'] and not result['conflicts'], result
        assert (b/'upload.txt').read_text(encoding='utf-8') == 'MyNas upload check'
        assert (a/'download.txt').read_text(encoding='utf-8') == 'MyNas download check'
        assert sync_pair(a, b, state)['files'] == 0
        (a/'upload.txt').write_text('updated', encoding='utf-8')
        updated = sync_pair(a, b, state)
        assert updated['files'] == 1 and not updated['errors'] and not updated['conflicts'], updated
        assert (b/'upload.txt').read_text(encoding='utf-8') == 'updated'
        print('Live SMB: upload, download, unchanged scan, update passed.')
        print('Owned test folders:', local, remote)
    assert not local.exists() and not remote.exists(), 'Temporary test folders remain'
    print('Owned local and NAS test folders removed.')

if __name__ == '__main__':
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == '--live-share':
        verify_live_share(sys.argv[2])
    else:
        unittest.main()
