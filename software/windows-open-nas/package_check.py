"""Opt-in package verification in a disposable directory, without user accounts."""
import hashlib
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import time
import wave


@contextmanager
def owned_workspace(cleanup):
    with tempfile.TemporaryDirectory(prefix='mynas-package-check-') as directory:
        try:
            yield directory
        finally:
            cleanup()


def verify(destination):
    report = {'schema': 1, 'checks': {}, 'passed': False}
    import open_nas as backend
    saved_functions = (backend.install_dir, backend.startup_enabled, backend.load_hosts)
    names = ('LOCALAPPDATA', 'APPDATA', 'QT_QPA_PLATFORM')
    environment = {name: os.environ.get(name) for name in names}
    window = client = player = document = painter = writer = app = view = None
    def cleanup():
        nonlocal writer, painter, player, document
        if player is not None:
            try:
                from PySide6.QtCore import QUrl
                player.stop()
                player.setSource(QUrl())
                player.deleteLater()
            except Exception: pass
            player = None
        if document is not None:
            try:
                import shiboken6
                if view is not None:
                    view.setDocument(None)
                document.close()
                shiboken6.delete(document)
            except Exception: pass
            document = None
        if painter is not None and painter.isActive():
            painter.end()
        painter = writer = None
        if window is not None:
            window.shutdown()
            for job in list(window.jobs):
                job.wait(1000)
        if client is not None:
            client.close()
        if app is not None:
            from PySide6.QtCore import QCoreApplication, QEvent
            for _ in range(10):
                app.processEvents()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                time.sleep(0.02)
    try:
        with owned_workspace(cleanup) as temporary:
            root = Path(temporary)
            (root/'helpers.json').write_text(json.dumps({'kind':'owned package check',
                'files':['silent.wav','sample.pdf','tailnet']}), encoding='utf-8')
            os.environ.update(LOCALAPPDATA=str(root), APPDATA=str(root), QT_QPA_PLATFORM='offscreen')
            backend.install_dir = lambda: root
            backend.startup_enabled = lambda: False
            backend.load_hosts = lambda: []
            from desktop_client import DesktopClient, engine_path
            from main_window import MainWindow
            from setup_ui import application
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QPainter, QPdfWriter
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtPdfWidgets import QPdfView
            app = application(backend.asset('khoa-nas.ico'))
            client = DesktopClient(state_dir=root/'tailnet')
            window = MainWindow(client=client)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                app.processEvents()
                if window.engine_started and not window.jobs:
                    break
                time.sleep(0.02)
            state = client.call('state', timeout=8)
            report['checks']['native_engine'] = state.get('state') == 'NeedsLogin'
            report['checks']['engine_sha256'] = hashlib.sha256(engine_path().read_bytes()).hexdigest()
            report['checks']['four_integrated_pages'] = window.tabs.count() == 4
            report['checks']['first_use_connection_page'] = window.tabs.currentIndex() == 2
            for index in range(4):
                window.tabs.setCurrentIndex(index)
                app.processEvents()
            pdf = root/'sample.pdf'
            writer = QPdfWriter(str(pdf))
            painter = QPainter(writer)
            painter.drawText(40, 80, 'My Nas package verification')
            painter.end()
            writer = None
            document = QPdfDocument(window)
            document.load(str(pdf))
            view = QPdfView(window)
            view.setDocument(document)
            report['checks']['pdf_renderer'] = document.status() == QPdfDocument.Status.Ready and document.pageCount() == 1
            audio_file = root/'silent.wav'
            with wave.open(str(audio_file), 'wb') as audio:
                audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
                audio.writeframes(b'\0\0' * 2400)
            player = QMediaPlayer(window)
            output = QAudioOutput(window); output.setMuted(True)
            player.setAudioOutput(output)
            video = QVideoWidget(window)
            player.setVideoOutput(video)
            player.setSource(QUrl.fromLocalFile(str(audio_file)))
            player.play()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and player.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia:
                app.processEvents(); time.sleep(0.02)
            report['checks']['qt_multimedia'] = player.error() == QMediaPlayer.Error.NoError and player.duration() >= 200
            player.stop(); document.close()
            window.poll.stop()
            # All network calls are on the private fresh node; no login or NAS I/O.
            window.shutdown()
            report['checks']['private_engine_clean_exit'] = client._process.poll() == 0
            for _ in range(10):
                app.processEvents(); time.sleep(0.01)
            report['passed'] = all(value is True for key,value in report['checks'].items() if key != 'engine_sha256')
    except Exception as error:
        # Do not serialize exception text: native errors can contain local URLs.
        report['failure_type'] = type(error).__name__
        report['passed'] = False
    finally:
        if client is not None:
            client.close()
        backend.install_dir, backend.startup_enabled, backend.load_hosts = saved_functions
        for name,value in environment.items():
            if value is None: os.environ.pop(name, None)
            else: os.environ[name] = value
        Path(destination).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['passed'] else 1
