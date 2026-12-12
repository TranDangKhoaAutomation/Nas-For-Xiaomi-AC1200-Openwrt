"""Bounded read-only HTTP Range transport for Windows NAS media previews.

The stream is process-local (IPv4 loopback only), keeps a small byte-bounded
RAM cache, and reads the NAS through one worker.  It never writes to the NAS
or to disk.  A caller-supplied validator is run away from the GUI thread for
every HTTP request and again around each underlying read.
"""

from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
import mimetypes
import os
import secrets
import socket
import threading
import time
from socketserver import ThreadingMixIn


class MediaStreamError(Exception):
    """Base error suitable for a user-facing preview retry message."""


class MediaStreamStaleError(MediaStreamError):
    """The route/session validator rejected this media stream."""


class MediaStreamClosedError(MediaStreamError):
    """The stream was closed or revoked."""


class MediaStreamTimeoutError(MediaStreamError):
    """A bounded startup, read, or shutdown operation timed out."""


class MediaStreamNotReadyError(MediaStreamError):
    """The loopback server has not finished its asynchronous startup."""


class MediaStreamCancelledError(MediaStreamError):
    """A caller canceled a bounded preview read."""


class _ReadCancelled(MediaStreamError):
    """An obsolete speculative read was canceled after a seek."""


_MAX_CACHE = 12 * 1024 * 1024
_MAX_CHUNK = 512 * 1024
_MAX_AHEAD = 4
_MAX_HANDLERS = 4
_READ_TIMEOUT = 12.0
_START_TIMEOUT = 15.0
_CLOSE_TIMEOUT = 4.0
_ZOMBIE_LOCK = threading.Lock()
_ZOMBIE_READER = None
_ZOMBIE_REAPER = None
_GLOBAL_SOURCE_LOCK = threading.Condition()
_GLOBAL_SOURCE_OWNER = None


def _claim_source(owner):
    global _GLOBAL_SOURCE_OWNER
    with _GLOBAL_SOURCE_LOCK:
        if _GLOBAL_SOURCE_OWNER is not None:
            raise MediaStreamError('Another NAS preview read is still active; retry when it finishes.')
        _GLOBAL_SOURCE_OWNER = owner


def _release_source(owner):
    global _GLOBAL_SOURCE_OWNER
    with _GLOBAL_SOURCE_LOCK:
        if _GLOBAL_SOURCE_OWNER is owner:
            _GLOBAL_SOURCE_OWNER = None
            _GLOBAL_SOURCE_LOCK.notify_all()


def wait_source_idle(timeout, cancel_event=None):
    """Wait boundedly for the process-wide NAS media reader slot to clear."""
    deadline = time.monotonic() + max(0.0, float(timeout))
    with _GLOBAL_SOURCE_LOCK:
        while _GLOBAL_SOURCE_OWNER is not None:
            if cancel_event is not None and cancel_event.is_set():
                return False
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            _GLOBAL_SOURCE_LOCK.wait(min(remaining, 0.1))
        return True


def _retain_zombie(reader):
    """Hold one pending OVERLAPPED operation until Windows completes it."""
    global _ZOMBIE_READER, _ZOMBIE_REAPER
    with _ZOMBIE_LOCK:
        if _ZOMBIE_READER is not None and _ZOMBIE_READER is not reader:
            raise MediaStreamError('A previous NAS read is still canceling.')
        _ZOMBIE_READER = reader
        if _ZOMBIE_REAPER is None or not _ZOMBIE_REAPER.is_alive():
            def reap():
                global _ZOMBIE_READER, _ZOMBIE_REAPER
                while True:
                    with _ZOMBIE_LOCK:
                        current = _ZOMBIE_READER
                        if current is None:
                            _ZOMBIE_REAPER = None
                            return
                        active = current._active
                    if active is None:
                        with current._lock:
                            events = [item[1] for item in current._zombie_operations]
                            current._zombie_operations.clear()
                            handle = current.handle
                            current.handle = None
                            current._closed = True
                        for event in events:
                            current._kernel.CloseHandle(event)
                        if handle:
                            current._kernel.CloseHandle(handle)
                        with _ZOMBIE_LOCK:
                            if _ZOMBIE_READER is current:
                                _ZOMBIE_READER = None
                                _ZOMBIE_REAPER = None
                        _release_source(getattr(current, '_source_owner', None))
                        return
                    _, event, _ = active
                    if current._kernel.WaitForSingleObject(event, 1000) != 0:
                        continue
                    with current._lock:
                        handle = current.handle
                        if current._active is active:
                            current._active = None
                            current._zombie_operations.clear()
                            current.handle = None
                            current._closed = True
                    if handle:
                        current._kernel.CloseHandle(event)
                        current._kernel.CloseHandle(handle)
                    with _ZOMBIE_LOCK:
                        if _ZOMBIE_READER is current:
                            _ZOMBIE_READER = None
                            _ZOMBIE_REAPER = None
                    _release_source(getattr(current, '_source_owner', None))
                    return
            _ZOMBIE_REAPER = threading.Thread(target=reap,
                name='MyNas-canceled-read-reaper', daemon=True)
            _ZOMBIE_REAPER.start()


def _parse_range(value, size):
    """Return (start, end) inclusive, or None when Range is absent."""
    if value is None:
        return (0, size - 1) if size else (0, -1)
    value = value.strip()
    if not value.lower().startswith('bytes=') or ',' in value:
        raise ValueError('unsupported range')
    spec = value[6:].strip()
    if '-' not in spec or size <= 0:
        raise ValueError('unsatisfiable range')
    left, right = spec.split('-', 1)
    try:
        if left == '':
            suffix = int(right)
            if suffix <= 0:
                raise ValueError('unsatisfiable suffix')
            return max(0, size - suffix), size - 1
        start = int(left)
        end = size - 1 if right == '' else int(right)
    except (TypeError, ValueError) as exc:
        raise ValueError('invalid range') from exc
    if start < 0 or end < start or start >= size:
        raise ValueError('unsatisfiable range')
    return start, min(end, size - 1)


def read_small_file(source_path, cap, validate_callback, cancel_event=None):
    """Read a small preview into RAM, capped at 2 MiB and cancellable.

    Call from a dedicated worker thread, never a GUI callback. The source is
    read-only; validation runs before and after every overlapped read.
    """
    cap = max(0, min(int(cap), 2 * 1024 * 1024))
    if cap <= 0 or not callable(validate_callback):
        raise ValueError('A positive cap and validator are required.')
    owner = object()
    _claim_source(owner)
    reader = _WindowsOverlappedReader(source_path)
    reader._worker_native_id = threading.get_native_id()
    reader._source_owner = owner
    failed_to_close = False
    watcher_stop = threading.Event()
    watcher = None
    if cancel_event is not None:
        def cancel_open_or_read():
            while not watcher_stop.wait(0.1):
                if cancel_event.is_set():
                    reader.cancel()
                    return
        watcher = threading.Thread(target=cancel_open_or_read,
                                   name='MyNas-small-preview-cancel', daemon=True)
        watcher.start()
    try:
        if cancel_event is not None and cancel_event.is_set():
            raise MediaStreamCancelledError('Preview read canceled.')
        if validate_callback() is not True:
            raise MediaStreamStaleError('NAS session is no longer valid.')
        size = reader.open()
        if size > cap:
            raise MediaStreamError('Preview source exceeds the small-file cache limit.')
        output = bytearray()
        offset = 0
        while offset < size:
            if cancel_event is not None and cancel_event.is_set():
                raise MediaStreamCancelledError('Preview read canceled.')
            if validate_callback() is not True:
                raise MediaStreamStaleError('NAS session is no longer valid.')
            count = min(256 * 1024, size - offset, cap - offset)
            try:
                block = reader.read_at(offset, count, cancel_event=cancel_event)
            except MediaStreamError as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise MediaStreamCancelledError('Preview read canceled.') from exc
                raise
            if not block:
                raise MediaStreamError('NAS returned incomplete preview data.')
            if validate_callback() is not True:
                raise MediaStreamStaleError('NAS session changed while reading preview data.')
            output.extend(block)
            offset += len(block)
        if cancel_event is not None and cancel_event.is_set():
            raise MediaStreamCancelledError('Preview read canceled.')
        return bytes(output)
    finally:
        watcher_stop.set()
        if watcher is not None:
            watcher.join(timeout=0.5)
        reader.cancel()
        try:
            reader.close()
        except MediaStreamTimeoutError:
            failed_to_close = True
        if not failed_to_close:
            _release_source(owner)


class _WindowsOverlappedReader:
    """Single-thread-owned Win32 overlapped file handle with cancellable I/O."""

    def __init__(self, path):
        self.path = os.fspath(path)
        self.handle = None
        self._lock = threading.Lock()
        self._active = None
        self._closed = False
        self._kernel = None
        self._zombie_operations = []

    def open(self):
        if os.name != 'nt':
            raise MediaStreamError('Native overlapped media reads require Windows.')
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                       wintypes.DWORD, wintypes.LPVOID,
                                       wintypes.DWORD, wintypes.DWORD,
                                       wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
        kernel.GetFileAttributesW.restype = wintypes.DWORD
        class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
            _fields_ = [('dwFileAttributes', wintypes.DWORD),
                        ('ftCreationTime', wintypes.FILETIME),
                        ('ftLastAccessTime', wintypes.FILETIME),
                        ('ftLastWriteTime', wintypes.FILETIME),
                        ('dwVolumeSerialNumber', wintypes.DWORD),
                        ('nFileSizeHigh', wintypes.DWORD),
                        ('nFileSizeLow', wintypes.DWORD),
                        ('nNumberOfLinks', wintypes.DWORD),
                        ('nFileIndexHigh', wintypes.DWORD),
                        ('nFileIndexLow', wintypes.DWORD)]
        kernel.GetFileInformationByHandle.argtypes = [wintypes.HANDLE,
            ctypes.POINTER(BY_HANDLE_FILE_INFORMATION)]
        kernel.GetFileInformationByHandle.restype = wintypes.BOOL
        self._info_type = BY_HANDLE_FILE_INFORMATION
        kernel.GetFileSizeEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_longlong)]
        kernel.GetFileSizeEx.restype = wintypes.BOOL
        kernel.ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                                    ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        kernel.ReadFile.restype = wintypes.BOOL
        kernel.GetOverlappedResult.argtypes = [wintypes.HANDLE, wintypes.LPVOID,
                                               ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
        kernel.GetOverlappedResult.restype = wintypes.BOOL
        kernel.CancelIoEx.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
        kernel.CancelIoEx.restype = wintypes.BOOL
        kernel.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL,
                                        wintypes.LPCWSTR]
        kernel.CreateEventW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        self._kernel = kernel

        # Do not follow a final-component reparse point.  This avoids opening
        # an unexpected target if a NAS entry changes between list and preview.
        attrs = kernel.GetFileAttributesW(self.path)
        if attrs == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        if attrs & (0x10 | 0x400):
            raise MediaStreamError('Media source is a directory or reparse point.')

        handle = kernel.CreateFileW(self.path, 0x80000000, 0x1 | 0x2 | 0x4,
                                   None, 3, 0x40200000, None)  # OVERLAPPED | OPEN_REPARSE_POINT
        invalid = ctypes.c_void_p(-1).value
        if handle in (None, invalid):
            raise ctypes.WinError(ctypes.get_last_error())
        if self._closed:
            kernel.CloseHandle(handle)
            raise MediaStreamClosedError('Media open was canceled.')
        info = self._info_type()
        if not kernel.GetFileInformationByHandle(handle, ctypes.byref(info)):
            error = ctypes.get_last_error()
            kernel.CloseHandle(handle)
            raise ctypes.WinError(error)
        if info.dwFileAttributes & (0x10 | 0x400):
            kernel.CloseHandle(handle)
            raise MediaStreamError('Media source is a directory or reparse point.')
        size = ctypes.c_longlong()
        if not kernel.GetFileSizeEx(handle, ctypes.byref(size)):
            error = ctypes.get_last_error()
            kernel.CloseHandle(handle)
            raise ctypes.WinError(error)
        self.handle = handle
        return int(size.value)

    def read_at(self, offset, count, timeout=_READ_TIMEOUT, cancel_event=None):
        import ctypes
        from ctypes import wintypes

        if self._closed or self.handle is None:
            raise MediaStreamClosedError('Media reader is closed.')
        buffer = ctypes.create_string_buffer(count)
        event = self._kernel.CreateEventW(None, True, False, None)
        if not event:
            raise ctypes.WinError(ctypes.get_last_error())

        class OVERLAPPED(ctypes.Structure):
            _fields_ = [('Internal', ctypes.c_size_t), ('InternalHigh', ctypes.c_size_t),
                        ('Offset', wintypes.DWORD), ('OffsetHigh', wintypes.DWORD),
                        ('hEvent', wintypes.HANDLE)]

        ov = OVERLAPPED()
        ov.Offset = offset & 0xFFFFFFFF
        ov.OffsetHigh = (offset >> 32) & 0xFFFFFFFF
        ov.hEvent = event
        with self._lock:
            if self._closed:
                self._kernel.CloseHandle(event)
                raise MediaStreamClosedError('Media reader is closed.')
            self._active = (ov, event, buffer)

        keep_operation = False
        timed_out = False
        try:
            transferred = wintypes.DWORD()
            ok = self._kernel.ReadFile(self.handle, buffer, count,
                                       ctypes.byref(transferred), ctypes.byref(ov))
            if not ok:
                error = ctypes.get_last_error()
                if error != 997:  # ERROR_IO_PENDING
                    raise ctypes.WinError(error)
                deadline = time.monotonic() + max(0.0, timeout)
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        self._kernel.CancelIoEx(self.handle, ctypes.byref(ov))
                        result = self._kernel.WaitForSingleObject(event, 2500)
                        if result != 0:
                            keep_operation = True
                            with self._lock:
                                self._closed = True
                                self._zombie_operations.append((ov, event, buffer))
                            _retain_zombie(self)
                            raise MediaStreamTimeoutError('NAS did not complete canceled preview I/O.')
                        try:
                            self._kernel.GetOverlappedResult(self.handle, ctypes.byref(ov),
                                                            ctypes.byref(transferred), False)
                        except OSError:
                            pass
                        raise MediaStreamCancelledError('Preview read canceled.')
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        result = 0x102
                        break
                    millis = min(int(remaining * 1000), 100) if cancel_event is not None else int(remaining * 1000)
                    result = self._kernel.WaitForSingleObject(event, max(0, millis))
                    if result != 0x102:
                        break
                if result == 0x102:  # WAIT_TIMEOUT
                    timed_out = True
                    with self._lock:
                        self._closed = True
                    self._kernel.CancelIoEx(self.handle, ctypes.byref(ov))
                    result = self._kernel.WaitForSingleObject(event, 2500)
                    if result != 0:
                        # Keep kernel-owned objects alive until the redirector
                        # completes; close() will report a controlled timeout.
                        keep_operation = True
                        with self._lock:
                            self._zombie_operations.append((ov, event, buffer))
                        _retain_zombie(self)
                        raise MediaStreamTimeoutError('NAS đọc media quá lâu; đã yêu cầu hủy thao tác.')
                elif result != 0:
                    raise ctypes.WinError(ctypes.get_last_error())
                if not self._kernel.GetOverlappedResult(self.handle, ctypes.byref(ov),
                                                        ctypes.byref(transferred), False):
                    error = ctypes.get_last_error()
                    if error == 995:  # ERROR_OPERATION_ABORTED
                        if self._closed:
                            if timed_out:
                                raise MediaStreamTimeoutError('NAS read timed out and was canceled.')
                            raise MediaStreamClosedError('Đọc media đã bị hủy.')
                        raise _ReadCancelled('Prefetch was superseded by a seek.')
                    raise ctypes.WinError(error)
            return buffer.raw[:transferred.value]
        finally:
            with self._lock:
                if not keep_operation:
                    self._active = None
            # In the exceptional cancellation-timeout case, keep the kernel
            # buffers alive until this call unwinds; caller reports timeout.
            if not keep_operation:
                self._kernel.CloseHandle(event)

    def cancel_current(self):
        """Cancel active speculative I/O without closing the reusable handle."""
        import ctypes
        with self._lock:
            active, handle = self._active, self.handle
        if active and handle:
            self._kernel.CancelIoEx(handle, ctypes.byref(active[0]))

    def cancel(self):
        import ctypes
        with self._lock:
            self._closed = True
            active = self._active
            handle = self.handle
        if active and handle:
            self._kernel.CancelIoEx(handle, ctypes.byref(active[0]))
        elif not handle:
            # CreateFileW against an offline SMB share can block.  Cancel the
            # synchronous open on its owning worker rather than abandoning it.
            native_id = getattr(self, '_worker_native_id', None)
            if native_id and os.name == 'nt':
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                kernel.OpenThread.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
                kernel.OpenThread.restype = ctypes.c_void_p
                kernel.CancelSynchronousIo.argtypes = [ctypes.c_void_p]
                kernel.CancelSynchronousIo.restype = ctypes.c_int
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                thread_handle = kernel.OpenThread(0x0001, False, native_id)
                if thread_handle:
                    kernel.CancelSynchronousIo(thread_handle)
                    kernel.CloseHandle(thread_handle)

    def close(self):
        with self._lock:
            if self._active is not None:
                raise MediaStreamTimeoutError('Đang hủy lượt đọc NAS; chưa thể đóng tay cầm tệp an toàn.')
            handle, self.handle = self.handle, None
            self._closed = True
        if handle and self._kernel:
            self._kernel.CloseHandle(handle)


class _BoundedHTTPServer(ThreadingMixIn, HTTPServer):
    allow_reuse_address = False
    request_queue_size = 8
    daemon_threads = True
    block_on_close = False

    def __init__(self, address, handler, owner):
        self.owner = owner
        self._slots = threading.BoundedSemaphore(_MAX_HANDLERS)
        self._client_lock = threading.Lock()
        self._client_threads = set()
        self._client_sockets = set()
        self._closing = False
        super().__init__(address, handler, bind_and_activate=True)

    def process_request(self, request, client_address):
        if not self._slots.acquire(False):
            try:
                request.sendall(b'HTTP/1.1 503 Busy\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            except OSError:
                pass
            self.shutdown_request(request)
            return
        thread = None
        start_error = None
        with self._client_lock:
            if self._closing:
                closing = True
            else:
                closing = False
                thread = threading.Thread(target=self.process_request_thread,
                    args=(request, client_address), daemon=self.daemon_threads)
                self._client_sockets.add(request)
                self._client_threads.add(thread)
                try:
                    thread.start()
                except BaseException as exc:
                    start_error = exc
                    self._client_sockets.discard(request)
                    self._client_threads.discard(thread)
        if closing:
            self._slots.release()
            self.shutdown_request(request)
            return
        if start_error is not None:
            self._slots.release()
            self.shutdown_request(request)
            raise start_error

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()
            with self._client_lock:
                self._client_threads.discard(threading.current_thread())
                self._client_sockets.discard(request)

    def handle_error(self, request, client_address):
        # Broken pipes, resets, and partial-header timeouts are expected when
        # Qt closes or seeks a stream. Never print a client address or URL.
        return

    def shutdown_clients(self):
        with self._client_lock:
            self._closing = True
            clients = tuple(self._client_sockets)
        for client in clients:
            try:
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                client.close()
            except OSError:
                pass

    def join_clients(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            with self._client_lock:
                clients = tuple(self._client_threads)
            if not clients:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            clients[0].join(min(remaining, 0.2))


class BufferedMedia:
    """A bounded, authenticated-by-callback loopback Range stream.

    ``validate_callback`` must be a zero-argument function returning True for
    the current route/session and source.  It runs only on startup/HTTP/reader
    threads, never on the Qt GUI thread.  False or any exception revokes this
    stream and clears its cache.
    """

    def __init__(self, source_path, validate_callback, *, cache_bytes=8 * 1024 * 1024,
                 chunk_bytes=256 * 1024, ahead_chunks=2):
        if not callable(validate_callback):
            raise TypeError('validate_callback must be callable')
        self.source_path = os.fspath(source_path)
        if not os.path.isabs(self.source_path):
            raise ValueError('Media source path must be absolute.')
        self._validate = validate_callback
        self.cache_bytes = max(0, min(int(cache_bytes), _MAX_CACHE))
        self.chunk_bytes = max(64 * 1024, min(int(chunk_bytes), _MAX_CHUNK))
        if self.cache_bytes < self.chunk_bytes:
            raise ValueError('cache_bytes must fit at least one chunk.')
        self.ahead_chunks = max(0, min(int(ahead_chunks), _MAX_AHEAD))
        self._lock = threading.Condition(threading.RLock())
        self._cache = OrderedDict()
        self._cache_size = 0
        self._size = None
        self._mime = mimetypes.guess_type(self.source_path)[0] or 'application/octet-stream'
        self._paused = False
        self._closed = False
        self._revoked = False
        self._ready_event = threading.Event()
        self._ready_error = None
        self._server = None
        self._server_thread = None
        self._reader_thread = None
        self._reader = None
        self._worker_native_id = None
        self._url = None
        self._token = secrets.token_urlsafe(32)
        self._demands = OrderedDict()
        self._prefetch = OrderedDict()
        self._active_chunk = None
        self._active_prefetch = False
        self._last_demand_chunk = None
        self._requests = 0
        self._bytes_read = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._bytes_sent = 0
        self._http_errors = 0
        self._client_disconnects = 0
        self._last_error = None

    @property
    def url(self):
        with self._lock:
            return self._url

    @property
    def size(self):
        with self._lock:
            return self._size

    def start(self):
        with self._lock:
            if self._closed:
                raise MediaStreamClosedError('Media stream is closed.')
            if self._reader_thread is None:
                _claim_source(self)
                self._reader_thread = threading.Thread(target=self._reader_main,
                    name='MyNas-media-reader', daemon=True)
                try:
                    self._reader_thread.start()
                except BaseException:
                    _release_source(self)
                    self._reader_thread = None
                    raise
        return self

    def wait_ready(self, timeout=_START_TIMEOUT):
        self.start()
        if not self._ready_event.wait(max(0.0, float(timeout))):
            raise MediaStreamTimeoutError('Media preview startup timed out.')
        if self._ready_error:
            raise self._ready_error
        if self.url is None:
            raise MediaStreamClosedError('Media stream closed before startup.')
        return self.url

    def set_paused(self, paused):
        with self._lock:
            self._paused = bool(paused)
            if self._paused:
                self._prefetch.clear()
            self._lock.notify_all()

    def stats(self):
        with self._lock:
            reader = self._reader
            reader_alive = bool(self._reader_thread and self._reader_thread.is_alive())
            http_alive = bool(self._server_thread and self._server_thread.is_alive())
            pending_io = bool(reader and reader._active is not None)
        with _ZOMBIE_LOCK:
            quarantined = _ZOMBIE_READER is not None
        with self._lock:
            return {'ready': self._url is not None, 'closed': self._closed,
                    'revoked': self._revoked, 'size_bytes': self._size,
                    'cache_bytes': self._cache_size, 'cache_limit_bytes': self.cache_bytes,
                    'chunk_bytes': self.chunk_bytes, 'cached_chunks': len(self._cache),
                    'queued_demands': len(self._demands), 'queued_prefetch': len(self._prefetch),
                    'active_nas_reads': int(self._active_chunk is not None),
                    'requests': self._requests, 'bytes_read': self._bytes_read,
                    'bytes_sent': self._bytes_sent, 'http_errors': self._http_errors,
                    'client_disconnects': self._client_disconnects,
                    'cache_hits': self._cache_hits, 'cache_misses': self._cache_misses,
                    'reader_alive': reader_alive, 'http_alive': http_alive,
                    'pending_io': pending_io, 'quarantined_io': quarantined,
                    'last_error': self._last_error}

    def _validate_now(self):
        if self._closed or self._revoked:
            raise MediaStreamClosedError('Media preview is closed or no longer valid.')
        try:
            result = self._validate()
        except BaseException as exc:
            self._revoke('Session/NAS route validation failed.')
            raise MediaStreamStaleError('Kết nối NAS đã thay đổi; hãy kết nối lại rồi mở tệp.') from exc
        if result is not True:
            self._revoke('Session/NAS route validation rejected stream.')
            raise MediaStreamStaleError('Kết nối NAS đã thay đổi; hãy kết nối lại rồi mở tệp.')

    def _revoke(self, message):
        with self._lock:
            if self._revoked or self._closed:
                return
            self._revoked = True
            self._last_error = message
            self._cache.clear()
            self._cache_size = 0
            self._demands.clear()
            self._prefetch.clear()
            reader = self._reader
            self._lock.notify_all()
        if reader:
            reader.cancel()

    def _reader_main(self):
        try:
            self._worker_native_id = threading.get_native_id()
            self._validate_now()
            reader = _WindowsOverlappedReader(self.source_path)
            reader._worker_native_id = self._worker_native_id
            reader._source_owner = self
            with self._lock:
                self._reader = reader
            size = reader.open()
            self._validate_now()
            with self._lock:
                if self._closed or self._revoked:
                    reader.close()
                    raise MediaStreamClosedError('Media stream closed during startup.')
                self._size = size
            owner = self

            class Handler(BaseHTTPRequestHandler):
                protocol_version = 'HTTP/1.1'

                def log_message(self, *_args):
                    return  # Never log source path, token, or request URL.

                def setup(self):
                    self.request.settimeout(1.0)
                    super().setup()
                    self.connection.settimeout(1.0)

                def _safe_error(self, code, message=None):
                    try:
                        self.send_error(code, message)
                    except (OSError, socket.timeout):
                        pass

                def do_HEAD(self):
                    # The short timeout protects the server from idle/partial
                    # request headers; it must not cap slow media consumers.
                    self.connection.settimeout(None)
                    self._serve(head=True)

                def do_GET(self):
                    # Qt may consume media at playback pace. A short socket
                    # timeout here truncates valid long responses mid-stream.
                    self.connection.settimeout(None)
                    self._serve(head=False)

                def do_POST(self):
                    self._safe_error(405)

                def _serve(self, head):
                    expected_host = f'127.0.0.1:{owner._server.server_port}' if owner._server else ''
                    hosts = self.headers.get_all('Host', [])
                    if (self.client_address[0] != '127.0.0.1' or len(hosts) != 1 or
                            hosts[0].lower() != expected_host.lower() or
                            self.path != '/' + owner._token):
                        self._safe_error(404)
                        return
                    with owner._lock:
                        if owner._closed or owner._revoked:
                            self._safe_error(410)
                            return
                        owner._requests += 1
                        size_now = owner._size or 0
                    try:
                        owner._validate_now()
                    except MediaStreamStaleError:
                        self._safe_error(410, 'NAS session expired')
                        return
                    except MediaStreamError:
                        self._safe_error(410)
                        return
                    try:
                        start, end = _parse_range(self.headers.get('Range'), size_now)
                    except ValueError:
                        self.send_response(416)
                        self.send_header('Content-Range', 'bytes */' + str(size_now))
                        self.send_header('Content-Length', '0')
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        return
                    partial = self.headers.get('Range') is not None
                    length = max(0, end - start + 1)
                    self.send_response(206 if partial else 200)
                    self.send_header('Accept-Ranges', 'bytes')
                    self.send_header('Content-Type', owner._mime)
                    self.send_header('Content-Length', str(length))
                    if partial:
                        self.send_header('Content-Range', f'bytes {start}-{end}/{size_now}')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    if head or length == 0:
                        return
                    first = start // owner.chunk_bytes
                    last = end // owner.chunk_bytes
                    for index in range(first, last + 1):
                        try:
                            block = owner._get_chunk(index)
                            block_start = index * owner.chunk_bytes
                            left = max(start, block_start) - block_start
                            right = min(end + 1, block_start + len(block)) - block_start
                            payload = block[left:right]
                            self.wfile.write(payload)
                            with owner._lock:
                                owner._bytes_sent += len(payload)
                        except (BrokenPipeError, ConnectionResetError, socket.timeout, OSError):
                            with owner._lock:
                                # Media players commonly abandon a response
                                # after seeking/stopping or after a duplicate
                                # range probe. This is not an NAS read failure.
                                owner._client_disconnects += 1
                            return
                        except MediaStreamError as exc:
                            with owner._lock:
                                owner._http_errors += 1
                                owner._last_error = type(exc).__name__
                            return

            server = _BoundedHTTPServer(('127.0.0.1', 0), Handler, self)
            server_thread = threading.Thread(target=server.serve_forever,
                name='MyNas-media-http', daemon=True)
            server_thread.start()
            with self._lock:
                if self._closed or self._revoked:
                    server.shutdown()
                    server.server_close()
                    reader.close()
                    raise MediaStreamClosedError('Media stream closed during startup.')
                self._server = server
                self._server_thread = server_thread
                self._server_address = server.server_address
                self._url = f'http://127.0.0.1:{server.server_port}/{self._token}'
            self._ready_event.set()

            while True:
                with self._lock:
                    while not self._closed and not self._revoked and not self._demands and not self._prefetch:
                        self._lock.wait(0.5)
                    if self._closed or self._revoked:
                        break
                    if self._demands:
                        chunk = self._demands.popitem(last=True)[0]
                        speculative = False
                    else:
                        chunk = self._prefetch.popitem(last=False)[0]
                        speculative = True
                    if chunk in self._cache:
                        continue
                    self._active_chunk = chunk
                    self._active_prefetch = speculative
                try:
                    self._validate_now()
                    offset = chunk * self.chunk_bytes
                    with self._lock:
                        size = self._size or 0
                    if offset >= size:
                        raise MediaStreamError('Requested range exceeds source file size.')
                    block = reader.read_at(offset, min(self.chunk_bytes, size - offset))
                    if not block:
                        raise MediaStreamError('NAS returned an empty media chunk.')
                    self._validate_now()
                    with self._lock:
                        if not self._closed and not self._revoked:
                            self._cache_put(chunk, block)
                            self._bytes_read += len(block)
                            # Read ahead only after a demand chunk has completed;
                            # no speculation while paused and never fetch the whole file.
                            if not speculative and not self._paused and self.ahead_chunks:
                                total_chunks = (size + self.chunk_bytes - 1) // self.chunk_bytes
                                for ahead in range(chunk + 1, min(total_chunks, chunk + 1 + self.ahead_chunks)):
                                    if ahead not in self._cache and ahead not in self._demands:
                                        self._prefetch[ahead] = None
                                while len(self._prefetch) > self.ahead_chunks:
                                    self._prefetch.popitem(last=False)
                            self._lock.notify_all()
                except _ReadCancelled:
                    pass
                except MediaStreamTimeoutError as exc:
                    with self._lock:
                        self._last_error = str(exc)
                    self._revoke('NAS media read timed out; stream closed for safety.')
                    break
                except MediaStreamError as exc:
                    with self._lock:
                        self._last_error = str(exc)
                        self._lock.notify_all()
                    if isinstance(exc, (MediaStreamClosedError, MediaStreamStaleError)):
                        break
                except BaseException as exc:
                    with self._lock:
                        self._last_error = type(exc).__name__
                        self._lock.notify_all()
                finally:
                    with self._lock:
                        self._active_chunk = None
                        self._active_prefetch = False
                        self._lock.notify_all()
        except BaseException as exc:
            with self._lock:
                if not self._closed:
                    self._ready_error = exc if isinstance(exc, MediaStreamError) else MediaStreamError(
                        'Could not open media source on the NAS.')
                    self._last_error = type(exc).__name__
            self._ready_event.set()
        finally:
            with self._lock:
                server = self._server
                server_thread = self._server_thread
                reader = self._reader
            if server:
                server.shutdown()
                server.server_close()
                if not server.join_clients(2.0):
                    with self._lock:
                        self._last_error = 'http-client-shutdown-timeout'
            if server_thread and server_thread is not threading.current_thread():
                server_thread.join(timeout=2.0)
            if reader:
                try:
                    reader.close()
                except MediaStreamTimeoutError:
                    with self._lock:
                        self._last_error = 'reader-close-timeout'
                with reader._lock:
                    pending_read = reader._active is not None
                if not pending_read:
                    _release_source(self)
            else:
                _release_source(self)

    def _cache_put(self, chunk, data):
        if not self.cache_bytes or len(data) > self.cache_bytes:
            return
        previous = self._cache.pop(chunk, None)
        if previous is not None:
            self._cache_size -= len(previous)
        while self._cache and self._cache_size + len(data) > self.cache_bytes:
            _, removed = self._cache.popitem(last=False)
            self._cache_size -= len(removed)
        self._cache[chunk] = bytes(data)
        self._cache_size += len(data)

    def _get_chunk(self, chunk):
        # The validator precedes even a RAM cache hit.
        self._validate_now()
        with self._lock:
            if self._closed or self._revoked:
                raise MediaStreamClosedError('Media preview is closed.')
            previous_demand = self._last_demand_chunk
            distant_seek = (previous_demand is not None and
                            abs(chunk - previous_demand) > self.ahead_chunks + 1)
            self._last_demand_chunk = chunk
            if distant_seek:
                self._prefetch.clear()
                self._demands.clear()
            block = self._cache.pop(chunk, None)
            if block is not None:
                self._cache[chunk] = block
                self._cache_hits += 1
                return block
            self._cache_misses += 1
            # Deduplicate across concurrent HTTP handlers.  A newest demand is
            # selected first so a seek supersedes an older speculative stream.
            self._demands.pop(chunk, None)
            self._demands[chunk] = None
            while len(self._demands) > _MAX_HANDLERS * 2:
                self._demands.popitem(last=False)
            self._prefetch.pop(chunk, None)
            cancel_speculation = (self._active_chunk is not None and self._active_prefetch
                                  and abs(self._active_chunk - chunk) > self.ahead_chunks + 1)
            reader = self._reader
            self._lock.notify_all()
        if cancel_speculation and reader:
            reader.cancel_current()
        with self._lock:
            deadline = time.monotonic() + _READ_TIMEOUT + 3.0
            while True:
                if self._closed or self._revoked:
                    raise MediaStreamClosedError('Media preview is closed.')
                block = self._cache.pop(chunk, None)
                if block is not None:
                    self._cache[chunk] = block
                    return block
                if self._last_error and self._active_chunk is None and not self._demands:
                    raise MediaStreamError('Could not read media from NAS.')
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise MediaStreamTimeoutError('Timed out waiting for NAS media data.')
                self._lock.wait(min(remaining, 0.5))

    def close(self):
        with self._lock:
            if not self._closed:
                self._closed = True
                self._url = None
                self._cache.clear()
                self._cache_size = 0
                self._demands.clear()
                self._prefetch.clear()
            server = self._server
            reader = self._reader
            worker = self._reader_thread
            self._lock.notify_all()
        if reader:
            reader.cancel()
        if server:
            server.shutdown_clients()
            server.shutdown()
            server.server_close()
            if not server.join_clients(2.0):
                raise MediaStreamTimeoutError('A loopback media request did not stop within the shutdown limit.')
        if worker and worker is not threading.current_thread():
            worker.join(timeout=_CLOSE_TIMEOUT)
            if worker.is_alive():
                raise MediaStreamTimeoutError('Đang hủy lượt đọc NAS; đóng phiên xem sẽ hoàn tất ngay khi Windows dừng I/O.')
        if reader:
            with reader._lock:
                if reader._active is not None:
                    raise MediaStreamTimeoutError('NAS read is still canceling; the safe close is being retried in the background.')
        server_thread = self._server_thread
        if server_thread and server_thread is not threading.current_thread():
            server_thread.join(timeout=2.0)
            if server_thread.is_alive():
                raise MediaStreamTimeoutError('Loopback media endpoint did not stop within the shutdown limit.')
        self._ready_event.set()

    def __enter__(self):
        return self.start()

    def __exit__(self, *_exc):
        self.close()

