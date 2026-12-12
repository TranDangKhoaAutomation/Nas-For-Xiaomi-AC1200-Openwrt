import http.client
import gc
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
import wave
import weakref
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import media_stream as media_stream_module
from media_stream import (BufferedMedia, MediaStreamCancelledError,
                          MediaStreamClosedError, MediaStreamError,
                          _ReadCancelled, _WindowsOverlappedReader,
                          _parse_range, read_small_file, wait_source_idle)


class _FileReader:
    """Portable deterministic stand-in for the Win32 overlapped reader."""

    active = 0
    max_active = 0
    calls = []
    gate = None
    block_offset = None
    block_entered = None
    canceled_offsets = set()
    gates = {}
    entered_offsets = {}
    _lock = threading.Lock()

    def __init__(self, path):
        self.path = path
        self.closed = False

    def open(self):
        return os.path.getsize(self.path)

    def read_at(self, offset, count, timeout=0, cancel_event=None):
        with self._lock:
            type(self).active += 1
            type(self).max_active = max(type(self).max_active, type(self).active)
            type(self).calls.append((offset, count))
        try:
            gate = type(self).gates.get(offset)
            entered = type(self).entered_offsets.get(offset)
            if gate is None and type(self).gate is not None and offset == type(self).block_offset:
                gate, entered = type(self).gate, type(self).block_entered
            if gate is not None:
                if entered is not None:
                    entered.set()
                gate.wait(timeout=5)
                if offset in type(self).canceled_offsets:
                    raise _ReadCancelled('fake canceled prefetch')
            with open(self.path, 'rb') as stream:
                stream.seek(offset)
                return stream.read(count)
        finally:
            with self._lock:
                type(self).active -= 1

    def cancel_current(self):
        if type(self).calls:
            type(self).canceled_offsets.add(type(self).calls[-1][0])
        gate = type(self).gate
        if gate is not None:
            gate.set()
        for gate in type(self).gates.values():
            gate.set()

    def cancel(self):
        self.closed = True
        self.cancel_current()

    def close(self):
        self.closed = True

    @property
    def _active(self):
        return None


class MediaStreamRangeTests(unittest.TestCase):
    def setUp(self):
        _FileReader.calls = []
        _FileReader.active = 0
        _FileReader.max_active = 0
        _FileReader.gate = None
        _FileReader.block_offset = None
        _FileReader.block_entered = None
        _FileReader.canceled_offsets = set()
        _FileReader.gates = {}
        _FileReader.entered_offsets = {}
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'sample.mp4'
        self.data = bytes((i % 251 for i in range(2 * 1024 * 1024 + 123)))
        self.path.write_bytes(self.data)
        self.valid = True
        self.validator_calls = 0

        def validate():
            self.validator_calls += 1
            return self.valid

        self.validate = validate
        self._patcher = patch('media_stream._WindowsOverlappedReader', _FileReader)
        self._patcher.start()
        self.stream = BufferedMedia(self.path, self.validate, cache_bytes=1024 * 1024,
                                    chunk_bytes=64 * 1024, ahead_chunks=2).start()
        self.url = self.stream.wait_ready(3)
        parsed = self.url.split(':', 2)
        self.port = int(parsed[2].split('/', 1)[0])
        self.token = parsed[2].split('/', 1)[1]

    def tearDown(self):
        if _FileReader.gate is not None:
            _FileReader.gate.set()
        for gate in _FileReader.gates.values():
            gate.set()
        if self.stream is not None:
            self.stream.close()
        self._patcher.stop()
        self.temp.cleanup()

    def request(self, method='GET', path=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        connection.request(method, path or '/' + self.token, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        result = response.status, dict(response.getheaders()), body
        connection.close()
        return result

    def test_get_exact_range_and_suffix(self):
        status, headers, body = self.request(headers={'Range': 'bytes=12345-13210'})
        self.assertEqual(status, 206)
        self.assertEqual(headers['Content-Range'], f'bytes 12345-13210/{len(self.data)}')
        self.assertEqual(body, self.data[12345:13211])

        status, headers, body = self.request(headers={'Range': 'bytes=-91'})
        self.assertEqual(status, 206)
        self.assertEqual(body, self.data[-91:])
        self.assertEqual(headers['Content-Length'], '91')

    def test_head_and_unsatisfiable_ranges(self):
        status, headers, body = self.request('HEAD', headers={'Range': 'bytes=4-9'})
        self.assertEqual(status, 206)
        self.assertEqual(headers['Content-Range'], f'bytes 4-9/{len(self.data)}')
        self.assertEqual(body, b'')
        status, headers, _ = self.request(headers={'Range': 'bytes=99999999-'})
        self.assertEqual(status, 416)
        self.assertEqual(headers['Content-Range'], f'bytes */{len(self.data)}')
        self.assertEqual(_parse_range(None, 0), (0, -1))

    def test_seek_serves_requested_offset_and_cache_is_bounded(self):
        start = 700 * 1024
        status, _, body = self.request(headers={'Range': f'bytes={start}-{start + 777}'})
        self.assertEqual(status, 206)
        self.assertEqual(body, self.data[start:start + 778])
        status, _, second = self.request(headers={'Range': f'bytes={start}-{start + 777}'})
        self.assertEqual(status, 206)
        self.assertEqual(second, body)
        stats = self.stream.stats()
        self.assertLessEqual(stats['cache_bytes'], 1024 * 1024)
        self.assertGreaterEqual(stats['cache_hits'], 1)
        self.assertEqual(_FileReader.max_active, 1)

    def test_foreground_reuses_active_prefetch_but_seek_cancels_it(self):
        gate = threading.Event()
        entered = threading.Event()
        gate2 = threading.Event()
        entered2 = threading.Event()
        _FileReader.gates = {64 * 1024: gate, 128 * 1024: gate2}
        _FileReader.entered_offsets = {64 * 1024: entered, 128 * 1024: entered2}
        status, _, _ = self.request(headers={'Range': 'bytes=0-7'})
        self.assertEqual(status, 206)
        self.assertTrue(entered.wait(2), 'read-ahead chunk did not start')

        result = {}
        same_thread = threading.Thread(target=lambda: result.setdefault(
            'same', self.request(headers={'Range': 'bytes=65536-65543'})))
        same_thread.start()
        time.sleep(0.15)
        self.assertFalse(gate.is_set(), 'demand for active prefetch must reuse it')
        self.assertEqual(sum(offset == 64 * 1024 for offset, _ in _FileReader.calls), 1)
        gate.set()
        same_thread.join(3)
        self.assertFalse(same_thread.is_alive())
        self.assertEqual(result['same'][2], self.data[65536:65544])

        self.assertTrue(entered2.wait(2), 'next read-ahead chunk did not start')
        far = 1024 * 1024
        status, _, body = self.request(headers={'Range': f'bytes={far}-{far + 7}'})
        self.assertEqual(status, 206)
        self.assertEqual(body, self.data[far:far + 8])
        self.assertIn(far // 65536 * 65536, [offset for offset, _ in _FileReader.calls])

    def test_bad_token_and_non_loopback_origin_rejected(self):
        status, _, _ = self.request(path='/not-the-token')
        self.assertEqual(status, 404)
        self.assertEqual(self.url.split('/')[2].split(':')[0], '127.0.0.1')
        self.assertNotIn(str(self.path), self.url)

        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        connection.putrequest('GET', '/' + self.token, skip_host=True)
        connection.putheader('Host', 'example.org')
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 404)
        response.read()
        connection.close()

        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        connection.putrequest('GET', '/' + self.token, skip_host=True)
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 404)
        response.read()
        connection.close()

    def test_validator_runs_before_cache_hit_and_revokes_stale_session(self):
        self.request(headers={'Range': 'bytes=0-7'})
        before = self.validator_calls
        self.request(headers={'Range': 'bytes=0-7'})
        self.assertGreaterEqual(self.validator_calls - before, 2)  # request + cached chunk
        self.valid = False
        status, _, _ = self.request(headers={'Range': 'bytes=0-7'})
        self.assertEqual(status, 410)
        self.assertTrue(self.stream.stats()['revoked'])
        self.assertEqual(self.stream.stats()['cache_bytes'], 0)

    def test_close_revokes_endpoint_and_stops_threads(self):
        stream = self.stream
        self.stream = None
        stream.close()
        self.assertIsNone(stream.url)
        with self.assertRaises(MediaStreamClosedError):
            stream._validate_now()
        self.assertFalse(stream._reader_thread.is_alive())
        self.assertFalse(stream.stats()['http_alive'])
        second = BufferedMedia(self.path, lambda: True, cache_bytes=1024 * 1024,
                               chunk_bytes=64 * 1024, ahead_chunks=0)
        try:
            self.assertTrue(second.wait_ready(3).startswith('http://127.0.0.1:'))
        finally:
            second.close()
        self.assertTrue(wait_source_idle(1))

    def test_close_interrupts_idle_loopback_client(self):
        stream = self.stream
        self.stream = None
        client = socket.create_connection(('127.0.0.1', self.port), timeout=2)
        time.sleep(0.1)
        started = time.monotonic()
        stream.close()
        elapsed = time.monotonic() - started
        client.close()
        self.assertLess(elapsed, 3.0)
        self.assertFalse(stream.stats()['http_alive'])

    @unittest.skipUnless(os.name == 'nt', 'Win32 overlapped API test')
    def test_windows_overlapped_reader_returns_exact_local_file_offsets(self):
        self._patcher.stop()
        reader = _WindowsOverlappedReader(self.path)
        try:
            self.assertEqual(reader.open(), len(self.data))
            self.assertEqual(reader.read_at(12345, 65537), self.data[12345:12345 + 65537])
            self.assertEqual(reader.read_at(len(self.data) - 19, 19), self.data[-19:])
        finally:
            reader.close()
            self._patcher.start()

    def test_qt_player_consumes_complete_long_loopback_response(self):
        """Regress the short socket timeout that truncated Qt media at ~768 KiB."""
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtWidgets import QApplication
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError as exc:
            self.skipTest(f'Qt Multimedia unavailable: {exc}')

        self.stream.close()
        self.stream = None
        self._patcher.stop()  # Exercise the production Win32 overlapped reader.
        audio = self.path.with_name('long-qt-test.wav')
        with wave.open(str(audio), 'wb') as output_file:
            output_file.setnchannels(1)
            output_file.setsampwidth(2)
            output_file.setframerate(8000)
            frame = b'\0\0' * 8000
            for _ in range(130):
                output_file.writeframes(frame)

        app = QApplication.instance() or QApplication([])
        stream = BufferedMedia(audio, lambda: True).start()
        player = QMediaPlayer()
        audio_output = QAudioOutput()
        audio_output.setMuted(True)
        player.setAudioOutput(audio_output)
        errors = []
        player.errorOccurred.connect(lambda error, message: errors.append((error, message)))
        try:
            player.setSource(QUrl(stream.wait_ready(5)))
            player.setPlaybackRate(8.0)
            player.play()
            deadline = time.monotonic() + 30
            while (time.monotonic() < deadline and
                   player.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia and
                   player.error() == QMediaPlayer.Error.NoError):
                app.processEvents()
                time.sleep(0.01)
            result_error = player.error()
            result_status = player.mediaStatus()
            result_duration = player.duration()
            stats = stream.stats()
            self.assertEqual(result_error, QMediaPlayer.Error.NoError,
                             player.errorString())
            self.assertEqual(result_status, QMediaPlayer.MediaStatus.EndOfMedia)
            self.assertEqual(result_duration, 130000)
            self.assertEqual(errors, [])
            self.assertGreaterEqual(stats['bytes_sent'], os.path.getsize(audio))
            self.assertLess(stats['bytes_sent'], os.path.getsize(audio) * 2)
            self.assertEqual(stats['bytes_read'], os.path.getsize(audio))
            self.assertEqual(stats['http_errors'], 0)
            self.assertIsNone(stats['last_error'])
        finally:
            player.stop()
            player.setSource(QUrl())
            app.processEvents()
            stream.close()
            self._patcher.start()
        closed = stream.stats()
        self.assertFalse(closed['reader_alive'])
        self.assertFalse(closed['http_alive'])
        self.assertEqual(closed['cache_bytes'], 0)

    def test_small_file_helper_keeps_exact_bytes_and_enforces_cap(self):
        self.stream.close()
        self.stream = None
        small = self.path.with_name('small.jpg')
        small_data = self.data[:1024 * 1024]
        small.write_bytes(small_data)
        result = read_small_file(small, 2 * 1024 * 1024, lambda: True)
        self.assertEqual(result, small_data)
        with self.assertRaises(MediaStreamError):
            read_small_file(self.path, 128, lambda: True)

    def test_small_file_helper_checks_cancel_before_open(self):
        self.stream.close()
        self.stream = None
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(MediaStreamCancelledError):
            read_small_file(self.path, 1024, lambda: True, cancel)

    def test_small_file_helper_validates_for_each_read(self):
        self.stream.close()
        self.stream = None
        calls = []
        def validate():
            calls.append(True)
            return True
        small = self.path.with_name('small.jpg')
        small_data = self.data[:1024 * 1024]
        small.write_bytes(small_data)
        result = read_small_file(small, 2 * 1024 * 1024, validate)
        self.assertEqual(result, small_data)
        self.assertGreaterEqual(len(calls), 9)

    def test_pending_overlapped_io_is_globally_retained_until_reaped(self):
        owner = object()
        with media_stream_module._GLOBAL_SOURCE_LOCK:
            media_stream_module._GLOBAL_SOURCE_OWNER = owner
        class FakeKernel:
            def __init__(self): self.closed = []
            def WaitForSingleObject(self, event, timeout):
                return 0 if event.is_set() else 0x102
            def CloseHandle(self, handle): self.closed.append(handle)
        class FakeReader:
            def __init__(self):
                self._lock = threading.Lock()
                self._kernel = FakeKernel()
                self._source_owner = owner
                self._closed = False
                self.handle = object()
                self.event = threading.Event()
                self.buffer = type('Buffer', (), {})()
                self.buffer_ref = weakref.ref(self.buffer)
                operation = (object(), self.event, self.buffer)
                self._active = operation
                self._zombie_operations = [operation]
        reader = FakeReader()
        media_stream_module._retain_zombie(reader)
        with media_stream_module._ZOMBIE_LOCK:
            reaper_thread = media_stream_module._ZOMBIE_REAPER
        reader.buffer = None
        with self.assertRaises(MediaStreamError):
            media_stream_module._claim_source(object())
        gc.collect()
        self.assertIsNotNone(reader.buffer_ref())
        reader.event.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with media_stream_module._ZOMBIE_LOCK:
                active_zombie = media_stream_module._ZOMBIE_READER
            if active_zombie is None:
                break
            time.sleep(0.02)
        self.assertIsNone(active_zombie)
        self.assertIsNone(reader.handle)
        self.assertEqual(len(reader._kernel.closed), 2)
        with media_stream_module._GLOBAL_SOURCE_LOCK:
            self.assertIsNone(media_stream_module._GLOBAL_SOURCE_OWNER)
        reaper_thread.join(1)
        gc.collect()
        self.assertIsNone(reader.buffer_ref())


if __name__ == '__main__':
    unittest.main()
