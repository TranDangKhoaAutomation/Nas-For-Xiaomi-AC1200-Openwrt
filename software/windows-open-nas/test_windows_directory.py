"""Windows batched directory metadata tests, isolated to temporary trees."""
import os
from pathlib import Path
import stat
import tempfile
import time
import unittest
from unittest.mock import patch

import folder_sync
import windows_directory


@unittest.skipUnless(os.name == 'nt', 'Windows directory API only')
class WindowsDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mynas-directory-metadata-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def cache_for(self, scanned):
        return {key: {'stat': list(row[2]), 'hash': row[1], 'checked': time.time()}
                for key, row in scanned.items()}

    def test_extended_batch_matches_lstat_and_reduces_per_entry_metadata_calls(self):
        for index in range(96):
            (self.root / f'file-{index:03}.dat').write_bytes(f'payload-{index}'.encode())
        (self.root / 'nested').mkdir()
        (self.root / 'nested' / 'nested.txt').write_text('nested')

        rows = windows_directory.enumerate_directory(self.root)
        self.assertIsNotNone(rows, 'temporary NTFS directory should support the extended info class')
        self.assertIn(rows.provider, ('extd128', 'both64'))
        by_name = dict(rows)
        self.assertIn('.', by_name)
        self.assertIn('..', by_name)
        for path in self.root.glob('*.dat'):
            batch = by_name[path.name]
            actual = path.lstat()
            self.assertEqual(folder_sync._stat_signature(batch), folder_sync._stat_signature(actual))
            self.assertEqual(batch.st_file_attributes, actual.st_file_attributes)

        initial = folder_sync.scan(self.root, [])
        cached = self.cache_for(initial)
        real_lstat = Path.lstat
        calls = []
        def counted_lstat(path):
            calls.append(path)
            return real_lstat(path)
        with patch.object(Path, 'lstat', counted_lstat):
            unchanged = folder_sync.scan(self.root, [], cached)
        self.assertEqual(set(unchanged), set(initial))
        # Root directory validation plus per-directory dot/sample calibration, not
        # one lstat call for every cached child.
        self.assertLessEqual(len(calls), 7)

    def test_cache_invalidates_when_file_id_changes_even_if_other_cached_fields_match(self):
        source = self.root/'replace.bin'
        source.write_bytes(b'old!')
        old = folder_sync.scan(self.root, [])
        previous = old['replace.bin']
        replacement = self.root/'replacement.tmp'
        replacement.write_bytes(b'new!')
        os.utime(replacement, ns=(source.stat().st_atime_ns, source.stat().st_mtime_ns))
        os.replace(replacement, source)
        current = source.lstat()
        self.assertNotEqual(current.st_ino, previous[2][2])
        # Simulate a cache whose other metadata was made identical; only the
        # file ID distinguishes this replacement from the old inode.
        stale_signature = folder_sync._stat_signature(current)[:2] + (previous[2][2],) + folder_sync._stat_signature(current)[3:]
        cache = {'replace.bin': {'stat': list(stale_signature), 'hash': previous[1], 'checked': time.time()}}
        scanned = folder_sync.scan(self.root, [], cache)
        self.assertNotEqual(scanned['replace.bin'][1], previous[1])
        self.assertEqual(scanned['replace.bin'][1], folder_sync.fingerprint(source))

    def test_unsupported_api_falls_back_to_lstat_scanner(self):
        (self.root/'fallback.txt').write_text('works')
        with patch('windows_directory._enumerate_handle', side_effect=OSError('unsupported provider')):
            self.assertIsNone(windows_directory.enumerate_directory(self.root))
            scanned = folder_sync.scan(self.root, [])
        self.assertEqual(scanned['fallback.txt'][1], folder_sync.fingerprint(self.root/'fallback.txt'))

    def test_untrusted_sample_metadata_falls_back_to_lstat(self):
        from dataclasses import replace
        (self.root/'sample.txt').write_text('calibrate')
        records = windows_directory._enumerate_handle(self.root)
        damaged = [(name, replace(info, st_mtime_ns=info.st_mtime_ns + 1) if name == 'sample.txt' else info)
                   for name, info in records]
        with patch('windows_directory._enumerate_handle', return_value=damaged):
            self.assertIsNone(windows_directory.enumerate_directory(self.root))
            result = folder_sync.scan(self.root, [])
        self.assertEqual(result['sample.txt'][1], folder_sync.fingerprint(self.root/'sample.txt'))

    def test_malformed_names_are_rejected_and_dot_entries_are_skipped(self):
        for name in ('', '../escape', '..\\escape', 'folder\\child', 'folder/child', 'C:drive-relative', '\\absolute'):
            self.assertFalse(windows_directory._safe_name(name), name)
        self.assertTrue(windows_directory._safe_name('.'))
        self.assertTrue(windows_directory._safe_name('..'))

    def test_extended_file_id_and_filetime_use_full_integer_precision(self):
        record = windows_directory._FileIdExtdDirInfo()
        record.FileAttributes = 0x80
        record.EndOfFile = 123
        record.LastWriteTime = windows_directory._FILETIME_EPOCH_TICKS + 1234567
        record.CreationTime = windows_directory._FILETIME_EPOCH_TICKS + 7654321
        expected_id = (1 << 100) | 0x12345
        for index, value in enumerate(expected_id.to_bytes(16, 'little')):
            record.FileId[index] = value
        snapshot = windows_directory._snapshot(record)
        self.assertEqual(snapshot.st_ino, expected_id)
        self.assertEqual(snapshot.st_mtime_ns, 123456700)
        self.assertEqual(snapshot.st_ctime_ns, 765432100)


class WindowsDirectoryPortableTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mynas-directory-portable-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_non_windows_import_and_call_fall_back_without_windows_api(self):
        with patch('windows_directory.os.name', 'posix'):
            self.assertIsNone(windows_directory.enumerate_directory(Path('.')))

    @unittest.skipUnless(os.name == 'nt', 'Windows directory API only')
    def test_explicit_extd_unsupported_error_is_cached_per_anchor(self):
        (self.root/'sample.bin').write_bytes(b'x')
        anchor = windows_directory._provider_anchor(self.root)
        prior = windows_directory._EXTD_UNSUPPORTED_ANCHORS.pop(anchor, None)
        self.addCleanup(lambda: windows_directory._EXTD_UNSUPPORTED_ANCHORS.pop(anchor, None))
        if prior:
            windows_directory._EXTD_UNSUPPORTED_ANCHORS[anchor] = prior
        real_read = windows_directory._read_directory
        attempted = []
        def unsupported_once(handle, cancel, record_type, info_class, restart_info_class):
            attempted.append(record_type)
            if record_type is windows_directory._FileIdExtdDirInfo:
                error = OSError(22, 'simulated unsupported metadata class')
                error.winerror = 87
                raise error
            return real_read(handle, cancel, record_type, info_class, restart_info_class)
        with patch('windows_directory._read_directory', side_effect=unsupported_once):
            first = windows_directory._enumerate_handle(self.root)
            self.assertEqual(first.provider, 'both64')
            self.assertEqual(attempted, [windows_directory._FileIdExtdDirInfo,
                                         windows_directory._FileIdBothDirInfo])
            attempted.clear()
            second = windows_directory._enumerate_handle(self.root)
            self.assertEqual(second.provider, 'both64')
            self.assertEqual(attempted, [windows_directory._FileIdBothDirInfo])
