"""Control center behavior, isolated from the real NAS and user's folders."""
from pathlib import Path
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import folder_sync
import windows_directory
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

    def test_unchanged_scans_reuse_cached_digests_and_changed_file_is_rehashed(self):
        source, destination = self.a/'large.bin', self.b/'large.bin'
        content = b'a' * (1024 * 1024)
        source.write_bytes(content)
        with patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            first = self.run_sync()
            self.assertEqual(first['files'], 1)
            self.assertEqual(digest.call_count, 5, 'the transfer hashes source bytes while copying instead of rereading before copy')
            digest.reset_mock()

            unchanged = self.run_sync()
            self.assertEqual(unchanged['files'], 0)
            self.assertEqual(digest.call_count, 0, 'unchanged local and SMB files should reuse cached hashes')

            source.write_bytes(b'b' * len(content))
            st = source.stat()
            os.utime(source, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
            changed = self.run_sync()
            self.assertEqual(changed['files'], 1)
            self.assertEqual(destination.read_bytes(), b'b' * len(content))
            self.assertGreaterEqual(digest.call_count, 1, 'metadata change must trigger content hashing')

    def test_metadata_cache_is_invalidated_by_identity_change(self):
        (self.a/'same.txt').write_text('same content')
        self.run_sync('both')
        with patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            sync_pair(self.a, self.b, self.state, 'upload')
            self.assertGreater(digest.call_count, 0, 'new path/mode identity must not reuse prior cache records')

    def test_metadata_cache_is_rehashed_after_bounded_interval(self):
        import json
        (self.a/'aged.txt').write_text('periodic verification')
        self.run_sync()
        state = json.loads(self.state.read_text(encoding='utf-8'))
        for row in state['observed'].values():
            for side in row.values():
                side['checked'] = 1
        self.state.write_text(json.dumps(state), encoding='utf-8')
        with patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            self.run_sync()
            self.assertGreater(digest.call_count, 0, 'metadata cache must force periodic full hashing')

    def test_cache_hits_do_not_extend_verification_deadline(self):
        import json
        (self.a/'deadline.txt').write_text('verify by age, not by scan count')
        self.run_sync()
        state = json.loads(self.state.read_text(encoding='utf-8'))
        now = time.time()
        checked = now - 23 * 60 * 60
        for row in state['observed'].values():
            for side in row.values():
                side['checked'] = checked
        self.state.write_text(json.dumps(state), encoding='utf-8')

        with patch('folder_sync.time.time', return_value=now), \
             patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            self.run_sync()
            self.assertEqual(digest.call_count, 0, '23-hour-old unchanged digests should still be cached')
        state = json.loads(self.state.read_text(encoding='utf-8'))
        timestamps = [side['checked'] for row in state['observed'].values() for side in row.values()]
        self.assertTrue(timestamps)
        self.assertTrue(all(value == checked for value in timestamps),
                        'a metadata-only cache hit must retain the original verification time')

        with patch('folder_sync.time.time', return_value=now + 25 * 60 * 60), \
             patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            self.run_sync()
            self.assertGreater(digest.call_count, 0, 'an unchanged file must be rehashed after 24 hours')

    def test_metadata_cache_rejects_future_verification_timestamp(self):
        import json
        (self.a/'future.txt').write_text('clock moved backwards')
        self.run_sync()
        state = json.loads(self.state.read_text(encoding='utf-8'))
        for row in state['observed'].values():
            for side in row.values():
                side['checked'] = time.time() + folder_sync.FULL_REHASH_SECONDS
        self.state.write_text(json.dumps(state), encoding='utf-8')
        with patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest:
            self.run_sync()
            self.assertGreater(digest.call_count, 0, 'future clock values must not keep cached hashes fresh')

    def test_change_after_scan_is_rejected_without_uploading_stale_bytes(self):
        source, destination = self.a/'race.txt', self.b/'race.txt'
        source.write_text('scanned version')
        changed = False
        def progress(update):
            nonlocal changed
            if update['phase'] == 'transfer' and not changed:
                changed = True
                source.write_text('changed after scan')
        result = sync_pair(self.a, self.b, self.state, progress=progress)
        self.assertEqual(result['files'], 0)
        self.assertTrue(result['errors'])
        self.assertFalse(destination.exists())

    def test_cancel_during_scan_preserves_old_state(self):
        (self.a/'cancel.txt').write_text('cancel me')
        cancel = __import__('threading').Event()
        def progress(update):
            if update['phase'] == 'scan-local' and update['files'] == 0:
                cancel.set()
        with self.assertRaises(folder_sync.SyncCancelled):
            sync_pair(self.a, self.b, self.state, progress=progress, cancel=cancel)
        self.assertFalse(self.state.exists())

    def test_source_changed_after_scan_same_size_and_restored_mtime_is_rejected(self):
        import json
        source, destination = self.a/'race.bin', self.b/'race.bin'
        original = b'a' * (1024 * 1024)
        source.write_bytes(original)
        original_mtime = source.stat().st_mtime_ns
        changed = False
        def progress(update):
            nonlocal changed
            if update['phase'] == 'transfer' and not changed:
                changed = True
                source.write_bytes(b'b' * len(original))
                os.utime(source, ns=(original_mtime, original_mtime))
        result = sync_pair(self.a, self.b, self.state, 'upload', progress=progress)
        self.assertTrue(result['errors'])
        self.assertFalse(destination.exists())
        self.assertEqual(source.read_bytes(), b'b' * len(original))
        failed_state = json.loads(self.state.read_text(encoding='utf-8'))
        self.assertNotIn('race.bin', failed_state['files'])
        self.assertEqual(failed_state['observed']['race.bin']['local']['checked'], 0)
        retry = sync_pair(self.a, self.b, self.state, 'upload')
        self.assertEqual(retry['files'], 1)
        self.assertEqual(destination.read_bytes(), b'b' * len(original))

    def test_source_changed_between_scan_and_transfer_is_rejected(self):
        source, destination = self.a/'after-scan.bin', self.b/'after-scan.bin'
        source.write_bytes(b'scanned bytes')
        changed = False
        def progress(update):
            nonlocal changed
            if update['phase'] == 'scan-local' and update['files'] == 1 and not changed:
                changed = True
                source.write_bytes(b'changed bytes!')
        result = sync_pair(self.a, self.b, self.state, 'upload', progress=progress)
        self.assertTrue(result['errors'])
        self.assertFalse(destination.exists())
        self.assertEqual(source.read_bytes(), b'changed bytes!')

    def test_destination_change_during_copy_is_preserved_and_not_overwritten(self):
        source, destination = self.a/'race.bin', self.b/'race.bin'
        source.write_bytes(b'previous destination')
        self.run_sync('upload')
        source.write_bytes(b'next source version')
        changed = False
        def progress(update):
            nonlocal changed
            if update['phase'] == 'transfer' and not changed:
                changed = True
                destination.write_bytes(b'concurrent destination edit')
        result = sync_pair(self.a, self.b, self.state, 'upload', progress=progress)
        self.assertTrue(result['errors'])
        self.assertEqual(destination.read_bytes(), b'concurrent destination edit')
        self.assertEqual(self.a.joinpath('race.bin').read_bytes(), b'next source version')

    def test_new_destination_created_during_copy_is_not_overwritten(self):
        source, destination = self.a/'new.bin', self.b/'new.bin'
        source.write_bytes(b'scanned source')
        created = False
        def progress(update):
            nonlocal created
            if update['phase'] == 'transfer' and not created:
                created = True
                destination.write_bytes(b'created concurrently')
        result = sync_pair(self.a, self.b, self.state, 'upload', progress=progress)
        self.assertTrue(result['errors'])
        self.assertEqual(destination.read_bytes(), b'created concurrently')
        self.assertEqual(folder_sync.load_json(self.state, {}).get('files'), {})

    def test_temp_corruption_is_rejected_before_publish(self):
        source, destination = self.a/'corrupt.bin', self.b/'corrupt.bin'
        source.write_bytes(b'original bytes')
        real_current = folder_sync.current
        corrupted = False
        def corrupt_before_independent_hash(path, cancel=None, progress=None, phase='verify'):
            nonlocal corrupted
            if phase == 'verify-copy' and not corrupted:
                corrupted = True
                Path(path).write_bytes(b'corrupted temp')
            return real_current(path, cancel, progress, phase)
        with patch('folder_sync.current', side_effect=corrupt_before_independent_hash):
            result = sync_pair(self.a, self.b, self.state, 'upload')
        self.assertTrue(result['errors'])
        self.assertFalse(destination.exists())
        self.assertEqual(source.read_bytes(), b'original bytes')

    def test_cancel_during_copy_preserves_source_target_and_ledger(self):
        import threading
        source, destination = self.a/'cancel.bin', self.b/'cancel.bin'
        source.write_bytes(b'old destination')
        self.run_sync('upload')
        source.write_bytes(b'b' * (1024 * 1024))
        before_state = self.state.read_bytes()
        cancel = threading.Event()
        def progress(update):
            if update['phase'] == 'transfer':
                cancel.set()
        with self.assertRaises(folder_sync.SyncCancelled):
            sync_pair(self.a, self.b, self.state, 'upload', progress=progress, cancel=cancel)
        self.assertEqual(source.read_bytes(), b'b' * (1024 * 1024))
        self.assertEqual(destination.read_bytes(), b'old destination')
        self.assertEqual(self.state.read_bytes(), before_state)

    def test_temp_is_fsynced_before_publication(self):
        source, destination = self.a/'durable.bin', self.b/'durable.bin'
        source.write_bytes(b'durable')
        events = []
        real_fsync = os.fsync
        real_replace = os.replace
        real_rename = os.rename
        real_link = os.link
        def observed_fsync(fd):
            events.append('fsync')
            return real_fsync(fd)
        with patch('folder_sync.os.fsync', side_effect=observed_fsync), \
             patch('folder_sync.os.replace', side_effect=lambda src, dst: (events.append('publish'), real_replace(src, dst))):
            # On Windows a new file is published with rename; on other systems
            # it is linked without replacement, so instrument that path too.
            if os.name != 'nt':
                with patch('folder_sync.os.link', side_effect=lambda src, dst: (events.append('publish'), real_link(src, dst))):
                    result = sync_pair(self.a, self.b, self.state, 'upload')
            else:
                with patch('folder_sync.os.rename', side_effect=lambda src, dst: (events.append('publish'), real_rename(src, dst))):
                    result = sync_pair(self.a, self.b, self.state, 'upload')
        self.assertEqual(result['files'], 1)
        self.assertIn('publish', events)
        self.assertGreaterEqual(events.index('publish'), 1)
        self.assertEqual(events[0], 'fsync')

    def test_readonly_source_metadata_can_be_published_and_failed_temp_is_removed(self):
        import stat
        source, destination = self.a/'readonly.bin', self.b/'readonly.bin'
        source.write_bytes(b'read-only source')
        source.chmod(stat.S_IREAD)
        result = sync_pair(self.a, self.b, self.state, 'upload')
        self.assertEqual(result['files'], 1)
        self.assertEqual(destination.read_bytes(), b'read-only source')
        self.assertFalse(destination.stat().st_mode & stat.S_IWRITE)

        bad_source = self.a/'readonly-fail.bin'
        bad_source.write_bytes(b'temp should be cleaned')
        bad_source.chmod(stat.S_IREAD)
        real_current = folder_sync.current
        def mismatch_temp(path, cancel=None, progress=None, phase='verify'):
            if phase == 'verify-copy':
                return '0' * 64
            return real_current(path, cancel, progress, phase)
        with patch('folder_sync.current', side_effect=mismatch_temp):
            failed = sync_pair(self.a, self.b, self.state, 'upload')
        self.assertTrue(failed['errors'])
        self.assertFalse((self.b/'readonly-fail.bin').exists())
        self.assertFalse(list(self.b.glob('.mynas-sync-*')))

    def test_cancel_after_final_checks_still_prevents_publication(self):
        import threading
        source, destination = self.a/'cancel-final.bin', self.b/'cancel-final.bin'
        source.write_bytes(b'do not publish')
        cancel = threading.Event()
        real_current = folder_sync.current
        final_destination_checks = 0
        def cancel_at_final_check(path, cancel=None, progress=None, phase='verify'):
            nonlocal final_destination_checks
            result = real_current(path, cancel, progress, phase)
            if phase == 'verify-destination':
                final_destination_checks += 1
                if final_destination_checks == 2:
                    cancel_event.set()
            return result
        cancel_event = cancel
        with patch('folder_sync.current', side_effect=cancel_at_final_check):
            with self.assertRaises(folder_sync.SyncCancelled):
                sync_pair(self.a, self.b, self.state, 'upload', cancel=cancel)
        self.assertFalse(destination.exists())
        self.assertEqual(source.read_bytes(), b'do not publish')
        self.assertFalse(self.state.exists())

    def test_small_directory_skips_batch_metadata_probe(self):
        for index in range(8):
            (self.a/f'small-{index}.txt').write_text(str(index))
        with patch('windows_directory.enumerate_directory', side_effect=AssertionError('small folder must use lstat')) as batch:
            result = folder_sync.scan(self.a, [])
        self.assertEqual(len(result), 8)
        batch.assert_not_called()

    def test_ninth_entry_uses_batch_metadata(self):
        for index in range(9):
            (self.a/f'large-{index}.txt').write_text(str(index))
        with patch('windows_directory.enumerate_directory', wraps=windows_directory.enumerate_directory) as batch:
            result = folder_sync.scan(self.a, [])
        self.assertEqual(len(result), 9)
        batch.assert_called_once()

    def test_large_directory_uses_lstat_fallback_when_batch_is_untrusted(self):
        for index in range(9):
            (self.a/f'fallback-{index}.txt').write_text(str(index))
        with patch('windows_directory.enumerate_directory', return_value=None):
            result = folder_sync.scan(self.a, [])
        self.assertEqual(len(result), 9)
        for index in range(9):
            path = self.a/f'fallback-{index}.txt'
            self.assertEqual(result[path.name.casefold()][2], folder_sync._stat_signature(path.lstat()))

    def test_cancel_during_small_folder_probe_prevents_child_stat_or_hash(self):
        import threading
        for index in range(8):
            (self.a/f'cancel-probe-{index}.txt').write_text('x')
        cancel = threading.Event()
        real_scandir, real_lstat = os.scandir, Path.lstat
        lstat_paths = []
        class CancellingScandir:
            def __init__(self, path):
                self.inner = real_scandir(path)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return self.inner.__exit__(*args)
            def __iter__(self):
                for index, entry in enumerate(self.inner):
                    if index == 0:
                        cancel.set()
                    yield entry
        def counted_lstat(path):
            lstat_paths.append(Path(path))
            return real_lstat(path)
        with patch('folder_sync.os.scandir', side_effect=lambda path: CancellingScandir(path)), \
             patch.object(Path, 'lstat', counted_lstat), \
             patch('folder_sync.fingerprint_with_signature', wraps=folder_sync.fingerprint_with_signature) as digest, \
             patch('windows_directory.enumerate_directory') as batch:
            with self.assertRaises(folder_sync.SyncCancelled):
                folder_sync.scan(self.a, [], cancel=cancel)
        self.assertTrue(lstat_paths)
        self.assertTrue(all(path == self.a for path in lstat_paths), 'no child metadata may be fetched after cancellation')
        digest.assert_not_called()
        batch.assert_not_called()

    def test_transfer_hash_byte_accounting_keeps_destination_checks(self):
        size = 2 * 1024 * 1024
        payload = b'x' * size
        real_fingerprint = folder_sync.fingerprint_with_signature

        def measure(action):
            hashed = {}
            copied = 0
            def counted(path, before=None, cancel=None, progress=None):
                name = str(path)
                last = 0
                def count_bytes(amount):
                    nonlocal last
                    hashed[name] = hashed.get(name, 0) + amount - last
                    last = amount
                    if progress:
                        progress(amount)
                return real_fingerprint(path, before, cancel, count_bytes if progress else None)
            def progress(update):
                nonlocal copied
                if update['phase'] == 'transfer':
                    copied = update['bytes']
            with patch('folder_sync.fingerprint_with_signature', side_effect=counted):
                action(progress)
            return hashed, copied

        # New upload: only scan and post-copy source digests read the source;
        # the copy itself computes the expected SHA while writing. The old
        # pre-copy source digest would add another `size` bytes read.
        upload_source = self.a/'upload.bin'
        upload_source.write_bytes(payload)
        hashed, copied = measure(lambda progress: sync_pair(
            self.a, self.b, self.state, 'upload', progress=progress))
        self.assertEqual(copied, size)
        self.assertEqual(hashed[str(upload_source)], 2 * size)
        self.assertEqual(sum(v for k, v in hashed.items() if '.mynas-sync-' in k), size)

        # New download follows the same single-copy-pass behavior.
        download_source = self.b/'download.bin'
        download_source.write_bytes(payload)
        hashed, copied = measure(lambda progress: sync_pair(
            self.a, self.b, self.state, 'download', progress=progress))
        self.assertEqual(copied, size)
        self.assertEqual(hashed[str(download_source)], 2 * size)
        self.assertEqual(sum(v for k, v in hashed.items() if '.mynas-sync-' in k), size)

        # Existing target verification remains two full hashes (before and
        # after the copy); only the redundant source pre-read is removed.
        existing_source = self.a/'existing.bin'
        existing_source.write_bytes(payload)
        sync_pair(self.a, self.b, self.state, 'upload')
        existing_target = self.b/'existing.bin'
        existing_source.write_bytes(b'y' * size)
        hashed, copied = measure(lambda progress: sync_pair(
            self.a, self.b, self.state, 'upload', progress=progress))
        self.assertEqual(copied, size)
        self.assertEqual(hashed[str(existing_source)], 2 * size)
        self.assertEqual(hashed[str(existing_target)], 2 * size)
        self.assertEqual(sum(v for k, v in hashed.items() if '.mynas-sync-' in k), size)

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
