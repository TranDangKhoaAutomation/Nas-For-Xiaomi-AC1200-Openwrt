"""Native Qt file browser for the Windows MyNas client."""
from __future__ import annotations

import json
import os
import stat
import threading
import time
from datetime import datetime
from pathlib import Path
import tempfile
import uuid
from media_cache import PreviewCache
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from urllib.parse import urlsplit

from PySide6.QtCore import QThread, QTimer, Qt, Signal, QUrl, Slot
from PySide6.QtCore import QSize
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMenu,
    QMessageBox, QProgressBar, QPushButton, QSlider, QStackedWidget, QStyle,
    QToolButton,
    QTextBrowser, QVBoxLayout, QWidget,
)


def _object(value):
    """Accept bridge-native values and the older bridge's encoded JSON."""
    if isinstance(value, (bytes, bytearray)):
        value = value.decode('utf-8')
    if isinstance(value, str):
        value = json.loads(value)
    return value if isinstance(value, dict) else {}


def _safe_name(value):
    name = str(value or '')
    if (not name or name in ('.', '..') or name.endswith((' ', '.')) or
            any(ord(c) < 32 or c in '\\/:*?"<>|' for c in name)):
        raise ValueError('Tên tệp hoặc thư mục không hợp lệ.')
    return name


def _child(parent, name):
    """Join a remote child using the Go SMB bridge's share-relative paths."""
    name = _safe_name(name)
    return f'{parent}\\{name}' if parent else name


def _size(value):
    value = max(0, int(value or 0))
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if value < 1024 or unit == 'TB':
            return f'{value} {unit}' if unit == 'B' else f'{value:.1f} {unit}'
        value /= 1024


class _Job(QThread):
    """Run a synchronous, thread-safe client RPC away from the GUI thread."""
    done = Signal(object, object, object)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function
        self.callback = None
        self.method = ''
        self.done_handler = None
        self._thread_finished = False
        self._result_handled = False

    def run(self):
        try:
            result = self.function()
            self.done.emit(self, result, None)
        except Exception as exc:
            self.done.emit(self, None, exc)
        finally:
            self.function = None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _NoProxy(ProxyHandler):
    def __init__(self):
        super().__init__({})

    def http_open(self, req):
        return None

    def https_open(self, req):
        return None


_PREVIEW_OPENER = build_opener(_NoProxy(), _NoRedirect())
_IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'}
_IMAGE_PREFETCH_CAP = 2 * 1024 * 1024


class _PreviewReadBusyError(RuntimeError):
    pass


def _validate_preview_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or parsed.port is None or
            parsed.username is not None or parsed.password is not None or parsed.fragment):
        raise ValueError('Preview URL is not a private loopback URL')
    return parsed


def _preview_request(url, timeout):
    parsed = _validate_preview_url(url)
    request = Request(url, headers={'X-KhoaNAS-Preview': '1'})
    response = _PREVIEW_OPENER.open(request, timeout=timeout)
    resolved = urlsplit(response.geturl())
    if (resolved.scheme, resolved.hostname, resolved.port) != ('http', '127.0.0.1', parsed.port):
        response.close()
        raise ValueError('Preview URL changed origin')
    return response


class _ImagePrefetchWorker:
    """One cancellable sequential image read-ahead worker per file view."""

    def __init__(self, client, cache):
        self.client, self.cache = client, cache
        self._condition = threading.Condition()
        self._pending = None
        self._active_cancel = None
        self._thread = None
        self._stopping = False

    def submit(self, remote_path, entry, epoch, share, session):
        name = str(entry.get('name', ''))
        try:
            size = int(entry.get('size'))
        except (TypeError, ValueError):
            return
        if (Path(name).suffix.casefold() not in _IMAGE_SUFFIXES or
                size > _IMAGE_PREFETCH_CAP or size < 0):
            return
        self.cancel()
        cancel = threading.Event()
        task = (str(remote_path), dict(entry), epoch, share, session, cancel)
        with self._condition:
            if self._stopping:
                return
            self._pending = task
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name='MyNas-image-prefetch', daemon=True)
                self._thread.start()
            self._condition.notify_all()

    def cancel(self):
        with self._condition:
            if self._pending:
                self._pending[-1].set()
                self._pending = None
            if self._active_cancel:
                self._active_cancel.set()
            self._condition.notify_all()

    def close(self, timeout=3.0):
        with self._condition:
            self._stopping = True
        self.cancel()
        with self._condition:
            self._condition.notify_all()
            thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(max(0.0, float(timeout)))
            return not thread.is_alive()
        return True

    def wait_idle(self, timeout=2.5):
        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._condition:
            while self._pending is not None or self._active_cancel is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._condition.wait(min(remaining, 0.1))
            return True

    def _run(self):
        while True:
            with self._condition:
                while not self._stopping and self._pending is None:
                    self._condition.wait()
                if self._stopping:
                    return
                task, self._pending = self._pending, None
                remote_path, entry, epoch, share, session, cancel = task
                self._active_cancel = cancel
            try:
                self._prefetch(remote_path, entry, epoch, share, session, cancel)
            except Exception:
                # Prefetch is optional; the foreground open reports its own errors.
                pass
            finally:
                with self._condition:
                    if self._active_cancel is cancel:
                        self._active_cancel = None
                    self._condition.notify_all()

    def _prefetch(self, remote_path, entry, epoch, share, session, cancel):
        from windows_smb import RoutedClient
        from media_stream import read_small_file
        if (cancel.is_set() or not session.is_set() or
                not isinstance(self.client, RoutedClient) or not self.client.native_active):
            return
        payload = _object(self.client.call('media', {'remote_path': remote_path}, timeout=20))
        source = payload.get('local_file')
        if not isinstance(source, str) or not source.startswith(chr(92) * 2):
            return
        path = Path(source)
        info = _Preview._local_file_info(path)
        identity = _Preview._local_identity(info)
        if info.st_size > _IMAGE_PREFETCH_CAP or cancel.is_set() or not session.is_set():
            return
        normalized = remote_path.replace('/', '\\').strip('\\').casefold()
        key = (epoch, share, normalized, info.st_size, identity)
        if self.cache.get(key) is not None:
            return

        def validate():
            if cancel.is_set() or not session.is_set() or not self.client.native_active:
                return False
            self.client.native.check_route()
            current = _Preview._local_file_info(path)
            return _Preview._local_identity(current) == identity

        data = read_small_file(path, _IMAGE_PREFETCH_CAP, validate, cancel_event=cancel)
        if not cancel.is_set() and session.is_set() and validate():
            self.cache.put(key, data)


class _Preview(QDialog):
    def __init__(self, client, path, entry, parent=None):
        super().__init__(parent)
        self.client, self.path, self.entry = client, path, entry
        self._owner = parent if isinstance(parent, FilesWidget) else None
        if self._owner:
            self._owner._cancel_image_prefetch()
        self.setWindowTitle(entry.get('name', 'Xem tệp'))
        self.resize(760, 540)
        layout = QVBoxLayout(self)
        self.status = QLabel('Đang mở bản xem trước…')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(False)
        self.stack.addWidget(self.text)
        self.image = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.image.setScaledContents(False)
        self.stack.addWidget(self.image)
        self.media_widget = None
        self._temporary_preview = None
        self.pdf_document = None
        self.pdf_view = None
        self._closed = False
        self._cleaned = False
        self._exec_returned = False
        self._pending_jobs = 0
        self._delete_scheduled = False
        self._cancel_fetch = __import__('threading').Event()
        self._source_pixmap = QPixmap()
        self._image_cache_key = None
        self._media_stream = None
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        controls.rejected.connect(self.reject)
        controls.accepted.connect(self.accept)
        layout.addWidget(controls)
        self._load()

    def _load(self):
        self._start(self._load_media, self._show_media)

    def _load_media(self):
        payload = _object(self.client.call('media', {'remote_path': self.path}, timeout=20))
        local_file = payload.get('local_file')
        from windows_smb import RoutedClient
        native = isinstance(self.client, RoutedClient) and self.client.native_active
        if isinstance(local_file, str) and native:
            if not local_file.startswith(chr(92) * 2):
                raise ValueError('Đường dẫn xem trước SMB không hợp lệ.')
            info = self._local_file_info(Path(local_file))
            payload['_local_identity'] = self._local_identity(info)
            suffix = Path(self.entry.get('name', '')).suffix.casefold()
            owner = self._owner
            if suffix in ('.mp4', '.m4v', '.mov') and owner and getattr(self.client, 'native_active', False):
                from media_stream import BufferedMedia
                epoch, share, path = owner._connection_epoch, owner.share, Path(local_file)
                identity = payload['_local_identity']
                def validate_stream():
                    if (self._closed or not owner._cache_key_current((epoch, share, '', 0, ''))):
                        return False
                    if not getattr(self.client, 'native_active', False):
                        return False
                    self.client.native.check_route()
                    current = self._local_file_info(path)
                    return self._local_identity(current) == identity
                stream = BufferedMedia(local_file, validate_stream).start()
                try:
                    stream.wait_ready(8)
                    if self._closed:
                        raise InterruptedError('Preview closed')
                except Exception:
                    stream.close()
                    raise
                payload['_stream'] = stream
        return payload

    def _start(self, fn, callback):
        owner = self.parent() if isinstance(self.parent(), FilesWidget) else None
        job = _Job(fn, owner)
        job.method = 'preview'
        job.done_handler = lambda _job, result, error: self._preview_result(_job, callback, result, error)
        self._pending_jobs += 1
        if owner is not None:
            owner._register_job(job)
        else:
            job.finished.connect(job.deleteLater)
        job.start()

    def _preview_result(self, job, callback, result, error):
        try:
            if self._closed:
                stream = result.get('_stream') if isinstance(result, dict) else None
                if stream is not None:
                    try:
                        stream.close()
                    except Exception as exc:
                        self._media_close_error = type(exc).__name__
                if job.method == 'media' or (not error and isinstance(result, dict) and result.get('url')):
                    self._request_stop_media()
                if not error and isinstance(result, str) and result.lower().endswith('.pdf'):
                    try:
                        os.unlink(result)
                    except OSError:
                        pass
                return
            if error:
                if isinstance(error, _PreviewReadBusyError):
                    self.status.setText('NAS vẫn đang hủy lượt tải trước. Hãy đợi một chút rồi mở ảnh lại.')
                else:
                    self.status.setText('Không xem trước được tệp này. Bạn vẫn có thể tải tệp xuống.')
                return
            callback(result)
        finally:
            self._pending_jobs = max(0, self._pending_jobs - 1)
            self._delete_if_finished()

    def _show_text(self, result):
        if isinstance(result, bytes):
            body = result.decode('utf-8', errors='replace')
        elif isinstance(result, str):
            body = result
        else:
            body = json.dumps(result, ensure_ascii=False, indent=2)
        self.text.setPlainText(body)
        self.stack.setCurrentWidget(self.text)
        self.status.hide()

    def _show_media(self, payload):
        url = str(payload.get('url', ''))
        local_file = payload.get('local_file')
        prepared_stream = payload.get('_stream')
        self._media_stream = prepared_stream
        from windows_smb import RoutedClient
        native = isinstance(self.client, RoutedClient) and self.client.native_active
        if native and isinstance(local_file, str):
            # The path is supplied by our own Windows adapter, not by the
            # network server. Windows authenticates the UNC file access.
            local_path = Path(local_file)
            if not str(local_path).startswith(chr(92)*2):
                self.status.setText('Đường dẫn xem trước SMB không hợp lệ.')
                return
        else:
            local_path = None
            try:
                _validate_preview_url(url)
            except Exception:
                self.status.setText('Bản xem trước không khả dụng cho tệp này.')
                return
        suffix = Path(self.entry.get('name', '')).suffix.casefold()
        if suffix in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'):
            self._start(lambda: self._fetch_image_preview(local_path, url), self._show_image)
            return
        if suffix in ('.txt', '.md', '.log', '.csv', '.json', '.xml', '.yaml', '.yml'):
            self._start(lambda: self._fetch_local(local_path, 2 * 1024 * 1024, self._cancel_fetch) if local_path else self._fetch(url, 2 * 1024 * 1024, self._cancel_fetch), self._show_text)
            return
        if suffix == '.pdf':
            self._start(lambda: self._fetch_local_pdf(local_path, self._cancel_fetch) if local_path else self._fetch_pdf(url, self._cancel_fetch), self._show_pdf)
            return
        if suffix in ('.mp4', '.m4v', '.mov', '.mp3', '.wav', '.m4a', '.aac'):
            try:
                from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
                from PySide6.QtMultimediaWidgets import QVideoWidget
                self.media_widget = QWidget()
                box = QVBoxLayout(self.media_widget)
                video = QVideoWidget()
                is_video = suffix in ('.mp4', '.m4v', '.mov')
                if is_video:
                    box.addWidget(video, 1)
                controls = QHBoxLayout()
                self.play_button = QPushButton('Tạm dừng')
                controls.addWidget(self.play_button)
                self.seek = QSlider(Qt.Orientation.Horizontal)
                self.seek.setRange(0, 0)
                controls.addWidget(self.seek, 1)
                self.media_time = QLabel('0:00 / 0:00')
                controls.addWidget(self.media_time)
                box.addLayout(controls)
                player = QMediaPlayer(self)
                audio = QAudioOutput(self)
                player.setAudioOutput(audio)
                if is_video:
                    player.setVideoOutput(video)
                if is_video and prepared_stream:
                    player.setSource(QUrl(prepared_stream.url))
                    player.playbackStateChanged.connect(
                        lambda state: prepared_stream.set_paused(state != QMediaPlayer.PlaybackState.PlayingState))
                else:
                    player.setSource(QUrl.fromLocalFile(str(local_path)) if local_path else QUrl(url))
                self.play_button.clicked.connect(self._toggle_play)
                self.seek.sliderMoved.connect(player.setPosition)
                player.positionChanged.connect(self._media_position)
                player.durationChanged.connect(self._media_duration)
                player.errorOccurred.connect(lambda _error, message: self._media_error(message))
                self._player, self._audio = player, audio
                self.stack.addWidget(self.media_widget)
                self.stack.setCurrentWidget(self.media_widget)
                self.status.hide()
                player.play()
                return
            except ImportError:
                pass
        self.status.setText('Định dạng này chưa có trình xem trong ứng dụng. Có thể tải tệp xuống.')

    def _set_image(self, data):
        if isinstance(data, QPixmap):
            pixmap = QPixmap(data)
        else:
            pixmap = QPixmap()
            pixmap.loadFromData(data)
        if pixmap.isNull():
            self.status.setText('Không giải mã được ảnh xem trước.')
            return False
        self._source_pixmap = pixmap
        self.image.setPixmap(pixmap.scaled(self.stack.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.stack.setCurrentWidget(self.image)
        self.status.hide()
        return True

    @staticmethod
    def _fetch_local(path, cap, cancelled=None):
        chunks, total = [], 0
        with path.open('rb') as stream:
            while True:
                if cancelled and cancelled.is_set():
                    raise InterruptedError('Preview cancelled')
                chunk = stream.read(min(256*1024,cap+1-total))
                if not chunk:
                    return b''.join(chunks)
                total += len(chunk)
                if total > cap:
                    raise ValueError('Preview exceeds size limit')
                chunks.append(chunk)

    @staticmethod
    def _fetch_local_pdf(source, cancelled=None):
        fd,path=tempfile.mkstemp(prefix='mynas-preview-',suffix='.pdf')
        try:
            total=0
            with os.fdopen(fd,'wb') as out, source.open('rb') as stream:
                if stream.read(5)!=b'%PDF-':
                    raise ValueError('Unsupported PDF type')
                stream.seek(0)
                while True:
                    if cancelled and cancelled.is_set():
                        raise InterruptedError('Preview cancelled')
                    chunk=stream.read(256*1024)
                    if not chunk:
                        break
                    total+=len(chunk)
                    if total>100*1024*1024:
                        raise ValueError('PDF exceeds preview limit')
                    out.write(chunk)
            return path
        except Exception:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise

    @staticmethod
    def _fetch(url, cap, cancelled=None):
        chunks, size = [], 0
        with _preview_request(url, timeout=15) as response:
            content_type = response.headers.get('Content-Type', '').split(';', 1)[0].strip().casefold()
            if not (content_type.startswith(('image/', 'text/')) or content_type in ('application/json', 'application/xml', 'application/octet-stream')):
                raise ValueError('Unsupported preview type')
            while True:
                if cancelled and cancelled.is_set():
                    raise InterruptedError('Preview cancelled')
                chunk = response.read(min(256 * 1024, cap + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > cap:
                    raise ValueError('Preview exceeds size limit')
        return b''.join(chunks)

    @staticmethod
    def _fetch_pdf(url, cancelled=None):
        fd, path = tempfile.mkstemp(prefix='mynas-preview-', suffix='.pdf')
        try:
            with os.fdopen(fd, 'wb') as output, _preview_request(url, timeout=15) as response:
                if response.headers.get('Content-Type', '').split(';', 1)[0].strip().casefold() != 'application/pdf':
                    raise ValueError('Unsupported PDF type')
                length = int(response.headers.get('Content-Length') or 0)
                if length > 100 * 1024 * 1024:
                    raise ValueError('PDF exceeds preview limit')
                total = 0
                while True:
                    if cancelled and cancelled.is_set():
                        raise InterruptedError('Preview cancelled')
                    chunk = response.read(min(256 * 1024, 100 * 1024 * 1024 + 1 - total))
                    if not chunk:
                        break
                    output.write(chunk)
                    total += len(chunk)
                    if total > 100 * 1024 * 1024:
                        raise ValueError('PDF exceeds preview limit')
            return path
        except Exception:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise

    def _show_image(self, data):
        if isinstance(data, tuple) and len(data) == 2:
            data, self._image_cache_key = data
        owner = self.parent() if isinstance(self.parent(), FilesWidget) else None
        if owner and self._image_cache_key and owner._cache_key_current(self._image_cache_key):
            owner._preview_cache.put(self._image_cache_key, data)
        if self._set_image(data) and owner:
            owner._schedule_adjacent_image_prefetch(self.path)

    def _fetch_image_preview(self, local_path, url):
        owner = self._owner
        key = None
        info = None
        if owner is not None:
            if local_path is not None:
                # A fresh stat on the worker thread prevents stale directory rows
                # from serving an obsolete cached image after an external edit.
                from windows_smb import RoutedClient
                if isinstance(self.client, RoutedClient) and self.client.native_active:
                    self.client.native.check_route()
                info = self._local_file_info(local_path)
                key = owner._preview_cache_key(self.path, self.entry, info=info)
            if key:
                cached = owner._preview_cache.get(key)
                if cached is not None:
                    return cached, key
        if local_path is not None and owner and owner._image_prefetch_worker:
            worker = owner._image_prefetch_worker
            worker.cancel()
            if not worker.wait_idle(2.5):
                raise _PreviewReadBusyError('The previous image prefetch is still stopping.')
            if key:
                cached = owner._preview_cache.get(key)
                if cached is not None:
                    return cached, key
        if local_path is not None and info is not None and info.st_size <= _IMAGE_PREFETCH_CAP:
            from windows_smb import RoutedClient
            if isinstance(self.client, RoutedClient) and self.client.native_active:
                epoch, share = owner._connection_epoch, owner.share
                identity = self._local_identity(info)
                def validate():
                    if (self._cancel_fetch.is_set() or self._closed or
                            not owner._cache_key_current((epoch, share, '', 0, '')) or
                            not self.client.native_active):
                        return False
                    self.client.native.check_route()
                    return self._local_identity(self._local_file_info(local_path)) == identity
                from media_stream import read_small_file, wait_source_idle
                if not wait_source_idle(1.5, self._cancel_fetch):
                    raise _PreviewReadBusyError('A canceled NAS reader is still releasing its handle.')
                data = read_small_file(local_path, _IMAGE_PREFETCH_CAP, validate,
                                       cancel_event=self._cancel_fetch)
            else:
                data = self._fetch_local(local_path, 32 * 1024 * 1024, self._cancel_fetch)
        else:
            data = (self._fetch_local(local_path, 32 * 1024 * 1024, self._cancel_fetch)
                    if local_path else self._fetch(url, 32 * 1024 * 1024, self._cancel_fetch))
        if local_path is not None and key:
            current = self._local_file_info(local_path)
            if self._local_identity(current) != key[4]:
                key = None
        return data, key

    @staticmethod
    def _local_file_info(path):
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                bool(getattr(info, 'st_file_attributes', 0) & 0x400)):
            raise ValueError('Không xem trước liên kết tệp trên NAS.')
        return info

    @staticmethod
    def _local_identity(info):
        return (info.st_size, info.st_mtime_ns, getattr(info, 'st_ino', 0), info.st_ctime_ns)

    def _show_pdf(self, path):
        document = view = None
        try:
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtPdfWidgets import QPdfView
            document = QPdfDocument(self)
            document.load(path)
            view = QPdfView()
            view.setDocument(document)
            self.pdf_document = document
            self.pdf_view = view
            self._temporary_preview = path
            self.stack.addWidget(view)
            self.stack.setCurrentWidget(view)
            def update_pdf_status(status):
                if status == QPdfDocument.Status.Ready:
                    self.status.hide()
                elif status == QPdfDocument.Status.Error:
                    self.status.setText('Không mở được PDF.')
            document.statusChanged.connect(update_pdf_status)
            update_pdf_status(document.status())
        except Exception:
            if view is not None:
                try:
                    view.setDocument(None)
                except RuntimeError:
                    pass
            if document is not None:
                try:
                    document.close()
                    import shiboken6
                    shiboken6.delete(document)
                except RuntimeError:
                    pass
            try:
                os.unlink(path)
            except OSError:
                pass
            self.status.setText('Không mở được PDF trong giới hạn xem trước 100 MB.')

    def _toggle_play(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
            self.play_button.setText('Phát')
        else:
            self._player.play()
            self.play_button.setText('Tạm dừng')

    def _media_position(self, position):
        self.seek.setValue(position)
        self.media_time.setText(f'{self._clock(position)} / {self._clock(self._player.duration())}')

    def _media_duration(self, duration):
        self.seek.setRange(0, max(0, duration))
        self.media_time.setText(f'{self._clock(self._player.position())} / {self._clock(duration)}')

    @staticmethod
    def _clock(milliseconds):
        seconds = max(0, int(milliseconds) // 1000)
        return f'{seconds // 60}:{seconds % 60:02d}'

    def _media_error(self, message):
        from PySide6.QtMultimedia import QMediaPlayer
        error = self._player.error()
        # QMediaPlayer emits errorOccurred during backend state changes where
        # error() can already have reset to NoError. Treat that as a cleared
        # status, never as a generic playback failure.
        if error == QMediaPlayer.Error.NoError:
            self.status.clear()
            self.status.hide()
            return
        if error == QMediaPlayer.Error.FormatError:
            text = 'Windows chưa giải mã được định dạng này. Bạn có thể tải tệp xuống hoặc dùng bản video có định dạng tương thích.'
        elif error == QMediaPlayer.Error.NetworkError:
            text = 'Kết nối xem trước đã gián đoạn. Kiểm tra NAS và kết nối, rồi mở lại video.'
        else:
            text = 'Không đọc được tệp để phát. Làm mới danh sách hoặc kết nối lại NAS rồi thử lại.'
        self.status.setText(text)
        self.status.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._source_pixmap.isNull():
            self.image.setPixmap(self._source_pixmap.scaled(self.stack.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _request_stop_media(self):
        owner = self.parent() if isinstance(self.parent(), FilesWidget) else None
        job = _Job(lambda: self.client.call('stop_media', {}, timeout=5), owner)
        job.method = 'stop_media'
        if owner is not None:
            owner._register_job(job)
        job.start()

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        self._closed = True
        self._cancel_fetch.set()
        if self.media_widget:
            try:
                self._player.stop()
                self._player.setSource(QUrl())
                self._player.setVideoOutput(None)
            except RuntimeError:
                pass
        if self._media_stream:
            stream = self._media_stream
            try:
                stream.close()
                self._media_stream = None
            except Exception as exc:
                # Close is bounded and cancels the reader. If Windows is still
                # releasing a blocked SMB I/O, retain the object until its worker
                # finishes and make the status explicit instead of hiding it.
                self._media_close_error = type(exc).__name__
                self.status.setText('Đang hủy luồng video từ NAS. Windows sẽ hoàn tất khi lượt đọc đang dừng.')
        self.image.clear()
        if self._temporary_preview:
            document, self.pdf_document = self.pdf_document, None
            view, self.pdf_view = self.pdf_view, None
            if view is not None:
                try:
                    view.setDocument(None)
                except RuntimeError:
                    pass
            if document is not None:
                try:
                    document.close()
                    import shiboken6
                    shiboken6.delete(document)
                except RuntimeError:
                    pass
            try:
                os.unlink(self._temporary_preview)
            except OSError:
                pass
            self._temporary_preview = None
        self._request_stop_media()
        self._delete_if_finished()

    def _mark_exec_returned(self):
        self._exec_returned = True
        self._delete_if_finished()

    def _delete_if_finished(self):
        if (self._closed and self._exec_returned and self._pending_jobs == 0 and
                not self._delete_scheduled):
            self._delete_scheduled = True
            self.deleteLater()

    def accept(self):
        self._cleanup()
        super().accept()

    def reject(self):
        self._cleanup()
        super().reject()

    def done(self, result):
        self._cleanup()
        super().done(result)

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)


class FilesWidget(QWidget):
    """Share browser. All RPC calls run on child QThreads."""
    share_changed = Signal(str)

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.host = ''
        self._connection_epoch = ''
        self._cache_session = threading.Event()
        self._preview_cache = PreviewCache()
        self._image_prefetch_worker = None
        self._previews_shutdown = False
        self.shares = []
        self.share = ''
        self._mounted_share = ''
        self.path = ''
        self.history = []
        self.entries = []
        self._jobs = set()
        self._active_transfers = 0
        self._polling = False
        self._batch_opening = False
        self._batch_done = False
        self._transfer_current = None
        self._cancel_requested = False
        self._transfer_error = None
        self._refresh_callback = None
        self._preview_count = 0
        self.can_change_share = lambda: True
        self.can_start_transfer = lambda: True
        self.can_mutate = lambda: True
        self._transfer_timer = QTimer(self)
        self._transfer_timer.setInterval(700)
        self._transfer_timer.timeout.connect(self._poll_transfer)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)
        top = QHBoxLayout()
        self.share_box = QComboBox()
        self.share_box.setAccessibleName('Thư mục chia sẻ NAS')
        self.share_box.currentTextChanged.connect(self._share_changed)
        top.addWidget(QLabel('Chia sẻ:'))
        top.addWidget(self.share_box, 1)
        self.space = QLabel()
        top.addWidget(self.space)
        root.addLayout(top)
        bar = QHBoxLayout()
        self.back_button = QPushButton('←')
        self.back_button.setToolTip('Quay lại thư mục trước')
        self.up_button = QPushButton('↑')
        self.up_button.setToolTip('Lên một thư mục')
        self.refresh_button = QPushButton('↻')
        self.refresh_button.setToolTip('Làm mới')
        self.upload_button = QPushButton('Tải lên')
        self.download_button = QPushButton('Tải xuống')
        self.view_button = QToolButton()
        self.view_button.setText('☷')
        self.view_button.setToolTip('Đổi chế độ xem')
        self._grid_view = False
        self.more_button = QToolButton()
        self.more_button.setText('Thêm')
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more_button)
        self.new_action = QAction('Thư mục mới', self)
        self.rename_action = QAction('Đổi tên', self)
        self.delete_action = QAction('Xóa', self)
        self.info_action = QAction('Thông tin', self)
        for action in (self.new_action, self.rename_action, self.delete_action, self.info_action):
            menu.addAction(action)
        self.more_button.setMenu(menu)
        for button in (self.back_button, self.up_button, self.refresh_button):
            button.setFixedWidth(34)
            bar.addWidget(button)
        bar.addSpacing(6)
        bar.addWidget(self.upload_button)
        bar.addWidget(self.download_button)
        bar.addStretch(1)
        bar.addWidget(self.view_button)
        bar.addWidget(self.more_button)
        root.addLayout(bar)
        self.back_button.clicked.connect(self.go_back)
        self.up_button.clicked.connect(self.go_up)
        self.refresh_button.clicked.connect(self.refresh)
        self.new_action.triggered.connect(self.create_folder)
        self.rename_action.triggered.connect(self.rename_selected)
        self.upload_button.clicked.connect(self.upload)
        self.download_button.clicked.connect(self.download_selected)
        self.delete_action.triggered.connect(self.delete_selected)
        self.info_action.triggered.connect(self.file_info)
        self.view_button.clicked.connect(self.toggle_view)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Tìm trong thư mục hiện tại')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._render)
        root.addWidget(self.search)
        self.location = QLabel('Chưa kết nối')
        self.location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.location)
        self.items = QListWidget()
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.items.itemDoubleClicked.connect(self._activate)
        self.items.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.items.customContextMenuRequested.connect(self._context_menu)
        root.addWidget(self.items, 1)
        bottom = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setMaximumWidth(220)
        self.progress.hide()
        self.status = QLabel('Chưa kết nối')
        self.cancel_button = QPushButton('Hủy truyền')
        self.cancel_button.setEnabled(False)
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.cancel_transfer)
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.cancel_button)
        root.addLayout(bottom)
        self._set_actions(False)

    def set_connection(self, host, shares, preferred_share=''):
        if not self.can_change_share() or self.has_active_jobs():
            self.status.setText('Đợi tác vụ hiện tại kết thúc trước khi đổi kết nối NAS.')
            return
        old_share = self.share
        self._previews_shutdown = False
        self._cancel_image_prefetch()
        self._cache_session.clear()
        self.host = str(host or '')
        self._connection_epoch = uuid.uuid4().hex
        self._cache_session = threading.Event()
        self._cache_session.set()
        self._preview_cache.clear()
        self.shares = [str(x) for x in (shares or []) if str(x)]
        self.share_box.blockSignals(True)
        self.share_box.clear()
        self.share_box.addItems(self.shares)
        target = preferred_share if preferred_share in self.shares else old_share if old_share in self.shares else (self.shares[0] if self.shares else '')
        if target:
            self.share_box.setCurrentText(target)
        self.share_box.blockSignals(False)
        self.share = ''
        self._mounted_share = ''
        self._transfer_error = None
        self.path = ''
        self.history = []
        self.entries = []
        self._render()
        if target:
            self.open_share(target)
        else:
            self.status.setText('Chưa có thư mục chia sẻ')

    def disconnect_view(self):
        self._cancel_image_prefetch()
        self._cache_session.clear()
        self._preview_cache.clear()
        self._connection_epoch = ''
        self.host = self.share = self.path = ''
        self._mounted_share = ''
        self._transfer_error = None
        self.history = []
        self.shares = self.entries = []
        self.share_box.blockSignals(True)
        self.share_box.clear()
        self.share_box.blockSignals(False)
        self.space.clear()
        self.location.setText('Chưa kết nối')
        self.status.setText('Chưa kết nối')
        self.items.clear()
        self._set_actions(False)

    def has_active_jobs(self):
        return bool(self._jobs or self._active_transfers or self._preview_count)

    def set_busy_guard(self, callback):
        self.can_change_share = callback if callable(callback) else (lambda: True)
        self._set_actions(bool(self.share and not self._jobs and not self._active_transfers))

    def set_operation_guards(self, can_start_transfer=None, can_mutate=None, can_change_share=None):
        if callable(can_start_transfer):
            self.can_start_transfer = can_start_transfer
        if callable(can_mutate):
            self.can_mutate = can_mutate
        if callable(can_change_share):
            self.can_change_share = can_change_share
        self._set_actions(bool(self.share and not self._jobs and not self._active_transfers))

    def _blocked(self, operation):
        if operation == 'transfer' and not self.can_start_transfer():
            self.status.setText('Sao lưu đang chạy. Hãy đợi hoặc dừng trước khi truyền tệp.')
            return True
        if operation == 'mutate' and not self.can_mutate():
            self.status.setText('Sao lưu đang chạy. Hãy đợi hoặc dừng trước khi sửa tệp.')
            return True
        return False

    def _set_actions(self, enabled):
        for button in (self.back_button, self.up_button, self.refresh_button, self.more_button):
            button.setEnabled(enabled)
        self.upload_button.setEnabled(enabled and self.can_start_transfer())
        self.download_button.setEnabled(enabled and self.can_start_transfer())
        self.new_action.setEnabled(enabled and self.can_mutate())
        self.rename_action.setEnabled(enabled and self.can_mutate())
        self.delete_action.setEnabled(enabled and self.can_mutate())
        self.info_action.setEnabled(enabled)
        self.share_box.setEnabled(bool(self.shares and enabled and self.can_change_share()))

    def toggle_view(self):
        self._grid_view = not self._grid_view
        if self._grid_view:
            self.items.setViewMode(QListView.ViewMode.IconMode)
            self.items.setGridSize(QSize(132, 76))
            self.items.setIconSize(QSize(40, 40))
            self.view_button.setText('☰')
            self.view_button.setToolTip('Chuyển sang danh sách')
        else:
            self.items.setViewMode(QListView.ViewMode.ListMode)
            self.items.setGridSize(QSize())
            self.items.setIconSize(QSize(16, 16))
            self.view_button.setText('☷')
            self.view_button.setToolTip('Chuyển sang biểu tượng')

    def _register_job(self, job):
        self._jobs.add(job)
        job.done.connect(self._job_done)
        job.finished.connect(self._job_finished)

    @Slot()
    def _job_finished(self):
        job = self.sender()
        if isinstance(job, _Job):
            job._thread_finished = True
            self._release_job(job)

    def _release_job(self, job):
        if job._thread_finished and job._result_handled:
            self._jobs.discard(job)
            job.deleteLater()
            if not self._jobs and not self._active_transfers:
                self._set_actions(bool(self.share))

    def _call(self, method, params=None, *, success=None, status='Đang xử lý…', timeout=30):
        if not self.host:
            return
        if method in ('mkdir', 'rename', 'remove') and self._blocked('mutate'):
            return
        self.status.setText(status)
        self._set_actions(False)
        job = _Job(lambda: self.client.call(method, params or {}, timeout=timeout), self)
        job.method = method
        job.params = dict(params or {})
        job.connection_epoch = self._connection_epoch
        job.callback = success
        self._register_job(job)
        job.start()

    @Slot(object, object, object)
    def _job_done(self, job, result, error):
        try:
            if job.done_handler:
                handler, job.done_handler = job.done_handler, None
                handler(job, result, error)
            elif error:
                self.status.setText(str(error)[:220])
                if job.method == 'list':
                    self._refresh_callback = None
            elif job.method in ('stop_media', 'cancel'):
                pass
            elif job.callback:
                if job.method in ('mkdir', 'rename', 'remove'):
                    self._invalidate_cache_for_mutation(job)
                callback, job.callback = job.callback, None
                self.status.setText('Đã xong')
                callback(result)
        finally:
            job._result_handled = True
            self._release_job(job)

    def _share_changed(self, share):
        if share:
            if share != self.share and not self.can_change_share():
                self._restore_share_choice()
                QMessageBox.information(self, 'MyNas', 'Hãy đợi tác vụ sao lưu kết thúc trước khi đổi thư mục chia sẻ.')
                return
            self.open_share(share)

    def _restore_share_choice(self):
        self.share_box.blockSignals(True)
        if self.share in self.shares:
            self.share_box.setCurrentText(self.share)
        self.share_box.blockSignals(False)

    def open_share(self, name):
        if name not in self.shares:
            return
        if self._jobs or self._active_transfers or self._preview_count:
            self.status.setText('Chờ thao tác hiện tại hoàn tất trước khi mở chia sẻ khác.')
            self._restore_share_choice()
            return
        if not self.can_change_share() or self._active_transfers:
            if name == self.share and self._mounted_share == name:
                self.path = ''
                self.history = []
                self.refresh()
                return
            self.status.setText('Hãy đợi tác vụ sao lưu kết thúc trước khi đổi thư mục chia sẻ.')
            self._restore_share_choice()
            return
        if self.has_active_jobs():
            self.status.setText('Đợi tác vụ tệp hiện tại kết thúc trước khi đổi thư mục chia sẻ.')
            self._restore_share_choice()
            return
        self._cancel_image_prefetch()
        if name != self.share:
            self._cache_session.clear()
            self._cache_session = threading.Event()
            self._cache_session.set()
            self._connection_epoch = uuid.uuid4().hex
            self._preview_cache.clear()
        self.share, self.path = name, ''
        self.history = []
        self.entries = []
        self._render()
        self._call('mount', {'share': name}, success=self._mounted, status='Đang mở thư mục chia sẻ…', timeout=45)

    def refresh(self, after=None):
        if self.share:
            self._refresh_callback = after
            self._call('list', {'path': self.path}, success=self._listed, status='Đang tải danh sách…', timeout=30)

    def _mounted(self, result):
        self._loaded(result, mounted=True)

    def _listed(self, result):
        self._loaded(result, mounted=False)
        callback, self._refresh_callback = self._refresh_callback, None
        if callback:
            callback()

    def _loaded(self, result, mounted=False):
        data = _object(result)
        self.entries = []
        for row in data.get('entries', []):
            if not isinstance(row, dict):
                continue
            try:
                _safe_name(row.get('name'))
            except ValueError:
                continue
            self.entries.append(row)
        total, available = data.get('total'), data.get('available')
        self.space.setText(f'{_size(available)} trống / {_size(total)}' if total is not None and available is not None else '')
        self._render()
        self.status.setText(f'{len(self.entries)} mục')
        if mounted:
            actual_share = str(data.get('share') or self.share)
            changed = actual_share != self._mounted_share
            if changed:
                self._preview_cache.clear()
            self.share = self._mounted_share = actual_share
            if changed:
                self.share_changed.emit(actual_share)

    def _render(self, *_):
        self.items.clear()
        query = self.search.text().casefold()
        shown = [x for x in self.entries if query in str(x.get('name', '')).casefold()]
        for entry in shown:
            name = str(entry.get('name', ''))
            directory = bool(entry.get('directory', False))
            label = name
            if not directory:
                label += f'   {_size(entry.get("size", 0))}'
            item = QListWidgetItem(label)
            standard_icon = QApplication.style().standardIcon(
                QStyle.StandardPixmap.SP_DirIcon if directory else QStyle.StandardPixmap.SP_FileIcon
            )
            item.setIcon(standard_icon)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.items.addItem(item)
        location = self.share or '—'
        if self.path:
            location += '\\' + self.path
        self.location.setText(location)
        self._set_actions(bool(self.share and not self._jobs and not self._active_transfers))

    def _preview_cache_key(self, path, entry, info=None):
        """Only cache with server metadata so external edits naturally miss."""
        if not self._connection_epoch or not self.share:
            return None
        size = info.st_size if info is not None else entry.get('size')
        modified = _Preview._local_identity(info) if info is not None else entry.get('modified')
        if size is None or modified is None:
            return None
        normalized = str(path).replace('/', '\\').strip('\\').casefold()
        return (self._connection_epoch, self.share, normalized, int(size), modified)

    def _cache_key_current(self, key):
        return bool(key and self._connection_epoch and key[0] == self._connection_epoch and
                    key[1] == self.share and self.host and self._cache_session.is_set())

    def shutdown_previews(self, timeout=3.0):
        """Stop background media prefetch before the shared SMB client closes."""
        self._previews_shutdown = True
        self._cache_session.clear()
        self._connection_epoch = ''
        self._preview_cache.clear()
        worker = self._image_prefetch_worker
        stopped = worker.close(timeout=timeout) if worker else True
        # A canceled reader cannot repopulate the cache because its session
        # event is revoked; clear again after join for an orderly shutdown.
        self._preview_cache.clear()
        return stopped

    def _cancel_image_prefetch(self):
        if self._image_prefetch_worker:
            self._image_prefetch_worker.cancel()

    def _schedule_adjacent_image_prefetch(self, current_path):
        from windows_smb import RoutedClient
        if (self._previews_shutdown or not self._cache_session.is_set() or
                not isinstance(self.client, RoutedClient) or not self.client.native_active):
            return
        current = str(current_path).replace('/', '\\').casefold()
        rows = self.entries
        index = next((i for i, row in enumerate(rows)
                      if _child(self.path, str(row.get('name', ''))).casefold() == current), None)
        if index is None:
            return
        for row in rows[index + 1:]:
            if row.get('directory'):
                continue
            if Path(str(row.get('name', ''))).suffix.casefold() not in _IMAGE_SUFFIXES:
                continue
            try:
                remote = _child(self.path, row.get('name'))
            except ValueError:
                return
            if self._image_prefetch_worker is None or (
                    self._image_prefetch_worker._stopping and
                    (self._image_prefetch_worker._thread is None or
                     not self._image_prefetch_worker._thread.is_alive())):
                self._image_prefetch_worker = _ImagePrefetchWorker(self.client, self._preview_cache)
            self._image_prefetch_worker.submit(remote, row, self._connection_epoch,
                                               self.share, self._cache_session)
            return

    def closeEvent(self, event):
        if not self.shutdown_previews(timeout=3.0):
            self.status.setText('Đang hủy tác vụ xem trước ảnh; ứng dụng sẽ hoàn tất khi Windows dừng lượt đọc NAS.')
        super().closeEvent(event)

    def _invalidate_cache_for_mutation(self, job):
        if job.connection_epoch != self._connection_epoch:
            return
        params = getattr(job, 'params', {})
        paths = []
        if job.method == 'rename':
            paths.extend((params.get('from'), params.get('to')))
        else:
            paths.append(params.get('path'))
        for path in paths:
            if path:
                self._preview_cache.invalidate_path(self._connection_epoch, self.share, path)

    def _selected(self):
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.items.selectedItems()]

    def _activate(self, item):
        if self._jobs or self._active_transfers or self._preview_count:
            self.status.setText('Đang xử lý. Chờ một chút rồi mở mục này.')
            return
        entry = item.data(Qt.ItemDataRole.UserRole)
        self._cancel_image_prefetch()
        path = _child(self.path, entry['name'])
        if entry.get('directory'):
            self.history.append(self.path)
            self.path = path
            self.search.clear()
            self.refresh()
        else:
            preview = self._new_preview(path, entry)
            try:
                preview.exec()
            finally:
                preview._mark_exec_returned()

    def _new_preview(self, path, entry):
        preview = _Preview(self.client, path, entry, self)
        self._preview_count += 1
        preview.finished.connect(self._preview_finished)
        return preview

    @Slot(int)
    def _preview_finished(self, _result):
        self._preview_count = max(0, self._preview_count - 1)

    def go_back(self):
        if self.history:
            self.path = self.history.pop()
            self.search.clear()
            self.refresh()

    def go_up(self):
        if not self.path:
            return
        self.history.append(self.path)
        self.path = self.path.rpartition('\\')[0]
        self.search.clear()
        self.refresh()

    def _context_menu(self, point):
        if not self.share or self._jobs or self._active_transfers:
            return
        item = self.items.itemAt(point)
        if item and item not in self.items.selectedItems():
            self.items.clearSelection()
            item.setSelected(True)
        menu = QMenu(self)
        if item:
            menu.addAction('Mở', lambda: self._activate(item))
            if self.can_start_transfer():
                menu.addAction('Tải xuống', self.download_selected)
            if self.can_mutate():
                menu.addAction('Đổi tên', self.rename_selected)
                menu.addAction('Xóa', self.delete_selected)
        menu.addAction('Làm mới', self.refresh)
        menu.exec(self.items.mapToGlobal(point))

    def create_folder(self):
        if self._blocked('mutate'):
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, 'Thư mục mới', 'Tên thư mục:')
        if ok and name.strip():
            try:
                path = _child(self.path, name)
            except ValueError as exc:
                QMessageBox.warning(self, 'MyNas', str(exc)); return
            self._call('mkdir', {'path': path}, success=lambda _: self.refresh(), status='Đang tạo thư mục…')

    def file_info(self):
        selected = self._selected()
        if len(selected) != 1:
            QMessageBox.information(self, 'Thông tin', 'Chọn một tệp hoặc thư mục.')
            return
        entry = selected[0]
        path = _child(self.path, entry['name'])
        def show(result):
            data = _object(result)
            modified = data.get('modified', entry.get('modified'))
            try:
                stamp = float(modified)
                if stamp > 100_000_000_000:
                    stamp /= 1000
                modified_text = datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M:%S')
            except (TypeError, ValueError, OSError, OverflowError):
                modified_text = '—'
            detail = (f"Tên: {entry.get('name', '')}\n"
                      f"Loại: {'Thư mục' if entry.get('directory') else 'Tệp'}\n"
                      f"Kích thước: {_size(data.get('size', entry.get('size', 0)))}\n"
                      f"Đã sửa đổi: {modified_text}")
            QMessageBox.information(self, 'Thông tin tệp', detail)
        self._call('media_info', {'path': path}, success=show, status='Đang đọc thông tin…', timeout=15)

    def rename_selected(self):
        if self._blocked('mutate'):
            return
        selected = self._selected()
        if len(selected) != 1:
            QMessageBox.information(self, 'MyNas', 'Chọn một tệp hoặc thư mục để đổi tên.'); return
        from PySide6.QtWidgets import QInputDialog
        entry = selected[0]
        name, ok = QInputDialog.getText(self, 'Đổi tên', 'Tên mới:', text=str(entry.get('name', '')))
        if not ok or not name.strip() or name == entry.get('name'):
            return
        try:
            old, new = _child(self.path, entry['name']), _child(self.path, name)
        except ValueError as exc:
            QMessageBox.warning(self, 'MyNas', str(exc)); return
        self._call('rename', {'from': old, 'to': new}, success=lambda _: self.refresh(), status='Đang đổi tên…')

    def delete_selected(self):
        if self._blocked('mutate'):
            return
        selected = self._selected()
        if not selected:
            return
        names = ', '.join(str(x.get('name', '')) for x in selected[:3])
        if len(selected) > 3:
            names += f' và {len(selected) - 3} mục khác'
        answer = QMessageBox.warning(self, 'Xác nhận xóa', f'Xóa {names}? Thư mục chỉ xóa được khi đang rỗng.', QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._delete_next([_child(self.path, row['name']) for row in selected])

    def _delete_next(self, paths):
        if not paths:
            self.refresh(); return
        current, rest = paths[0], paths[1:]
        self._call('remove', {'path': current}, success=lambda _: self._delete_next(rest), status=f'Đang xóa… ({len(paths)})')

    def upload(self):
        if self._blocked('transfer'):
            return
        sources, _ = QFileDialog.getOpenFileNames(self, 'Chọn tệp tải lên')
        if sources:
            transfers = []
            existing = {str(entry.get('name', '')).casefold() for entry in self.entries}
            collisions = [Path(source).name for source in sources if Path(source).name.casefold() in existing]
            if collisions:
                QMessageBox.information(self, 'Tệp đã tồn tại', 'NAS chưa hỗ trợ ghi đè khi tải lên. Đổi tên tệp trên Windows hoặc xóa tệp NAS trước khi tải lên.')
                return
            try:
                transfers = [('upload', source, _child(self.path, Path(source).name), None) for source in sources]
            except ValueError as exc:
                QMessageBox.warning(self, 'MyNas', str(exc)); return
            self._prepare_transfers(transfers)

    def download_selected(self):
        if self._blocked('transfer'):
            return
        selected = self._selected()
        if not selected:
            return
        if len(selected) > 1:
            folder = QFileDialog.getExistingDirectory(self, 'Chọn thư mục lưu')
            if not folder:
                return
            transfers = []
            for entry in selected:
                if entry.get('directory'):
                    QMessageBox.information(self, 'MyNas', 'Tải xuống nhiều tệp chỉ hỗ trợ tệp.'); return
                target = str(Path(folder) / entry['name'])
                transfers.append(('download', _child(self.path, entry['name']), target, target if Path(target).exists() else None))
            self._prepare_transfers(transfers)
            return
        entry = selected[0]
        if entry.get('directory'):
            QMessageBox.information(self, 'MyNas', 'Hãy mở thư mục cần tải xuống trước.'); return
        destination, _ = QFileDialog.getSaveFileName(self, 'Lưu tệp', entry.get('name', ''))
        if destination:
            self._prepare_transfers([('download', _child(self.path, entry['name']), destination, destination if Path(destination).exists() else None)])

    def _prepare_transfers(self, transfers):
        # Never overwrite silently. Upload is deliberately refused on collision;
        # downloads use a temporary local file and atomically replace if confirmed.
        if self._blocked('transfer') or not transfers:
            return
        for kind, source_or_remote, remote_or_local, replace_target in transfers:
            if kind == 'download' and replace_target:
                if QMessageBox.question(self, 'Ghi đè tệp?', f'Ghi đè {Path(remote_or_local).name}?') != QMessageBox.StandardButton.Yes:
                    return
        self._transfer_queue = list(transfers)
        self._transfer_error = None
        self._active_transfers = len(transfers)
        self._batch_opening = True
        self._batch_done = False
        self._transfer_current = None
        self._cancel_requested = False
        self.progress.setRange(0, 0)
        self.progress.show()
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self._set_actions(False)
        self._transfer_id = None
        self._begin_batch()

    def _begin_batch(self):
        job = _Job(lambda: self.client.call('batch_begin', {}, timeout=10), self)
        job.done_handler = self._batch_started
        self._register_job(job)
        job.start()

    @Slot(object, object, object)
    def _batch_started(self, job, result, error):
        self._batch_opening = False
        if error:
            self._transfer_error = error
            self._transfer_queue.clear()
        else:
            self._transfer_id = _object(result).get('id')
        if self._transfer_queue and not error and not self._cancel_requested:
            self._run_next_transfer()
        else:
            self._end_batch()

    def _run_next_transfer(self):
        if not self._transfer_queue or self._cancel_requested:
            self._end_batch(); return
        kind, a, b, replace_target = self._transfer_queue.pop(0)
        transfer_destination = b + '.mynas-' + uuid.uuid4().hex + '.part' if kind == 'download' else b
        params = {'source': a, 'remote_path': b} if kind == 'upload' else {'remote_path': a, 'destination': transfer_destination}
        label = 'Đang tải lên…' if kind == 'upload' else 'Đang tải xuống…'
        self.status.setText(label)
        job = _Job(lambda: self.client.call(kind, params, timeout=3600), self)
        job.kind, job.transfer_destination, job.final_destination = kind, transfer_destination, b
        job.remote_path = b if kind == 'upload' else a
        job.connection_epoch = self._connection_epoch
        job.replace_approved = bool(replace_target)
        job.done_handler = self._transfer_done
        self._register_job(job)
        self._transfer_current = job
        self._transfer_timer.start()
        job.start()

    @Slot(object, object, object)
    def _transfer_done(self, job, _result, error):
        self._transfer_current = None
        if not error and job.kind == 'download':
            try:
                if Path(job.final_destination).exists() and not job.replace_approved:
                    raise FileExistsError('Tệp đích vừa được tạo. Hãy kiểm tra trước khi ghi đè.')
                os.replace(job.transfer_destination, job.final_destination)
            except OSError as exc:
                error = exc
        if error:
            if job.kind == 'download':
                try:
                    Path(job.transfer_destination).unlink(missing_ok=True)
                except OSError:
                    pass
            self.status.setText(str(error)[:220])
            self._transfer_error = error
            self._transfer_queue.clear()
            self._end_batch()
        else:
            if job.kind == 'upload':
                if job.connection_epoch == self._connection_epoch:
                    self._preview_cache.invalidate_path(self._connection_epoch, self.share, job.remote_path)
            self.status.setText('Đã xong')
            self._run_next_transfer()

    def _poll_transfer(self):
        if self._polling or not self._active_transfers:
            return
        self._polling = True
        job = _Job(lambda: _object(self.client.call('transfer', {}, timeout=5)), self)
        job.done_handler = self._transfer_state
        self._register_job(job)
        job.start()

    @Slot(object, object, object)
    def _transfer_state(self, job, data, error):
        self._polling = False
        if error:
            return
        data = _object(data)
        total, done = int(data.get('total', 0)), int(data.get('done', 0))
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(min(100, int(done * 100 / total)))
        else:
            self.progress.setRange(0, 0)
        if data.get('speed'):
            self.status.setText(f'{_size(done)} / {_size(total)} · {_size(data["speed"])}/s')

    def _end_batch(self):
        if self._batch_done or self._batch_opening or self._transfer_current is not None:
            return
        self._batch_done = True
        self._transfer_timer.stop()
        self.progress.setRange(0, 100); self.progress.setValue(0 if self._transfer_error else 100)
        transfer_id = self._transfer_id
        self._active_transfers = 0
        self.cancel_button.setEnabled(False)
        self._set_actions(bool(self.share and not self._jobs))
        if transfer_id:
            job = _Job(lambda: self.client.call('batch_end', {'id': transfer_id}, timeout=10), self)
            job.done_handler = self._batch_end_done
            self._register_job(job)
            self.status.setText('Đang hoàn tất…')
            job.start()
        else:
            self._after_transfers()

    @Slot(object, object, object)
    def _batch_end_done(self, _job, _result, error):
        if error and not self._transfer_error:
            self._transfer_error = error
        self._after_transfers()

    def _after_transfers(self):
        self.progress.hide()
        self.cancel_button.hide()
        if self._transfer_error:
            self.progress.setValue(0)
        if self.share:
            self.refresh(after=self._show_transfer_result)
        else:
            self._show_transfer_result()

    def _show_transfer_result(self):
        if self._transfer_error:
            self.status.setText('Truyền tệp chưa hoàn tất: ' + str(self._transfer_error)[:160])
        else:
            self.status.setText('Đã hoàn tất truyền tệp')
        self._transfer_error = None

    def cancel_transfer(self):
        self._transfer_queue.clear()
        self._cancel_requested = True
        self.status.setText('Đang hủy truyền…')
        job = _Job(lambda: self.client.call('cancel', {}, timeout=10), self)
        self._register_job(job)
        job.start()
        if not self._batch_opening and self._transfer_current is None:
            self._end_batch()

