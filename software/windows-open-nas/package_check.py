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
            app = application(backend.asset('mynas.ico'))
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
            report['checks']['seven_integrated_pages'] = window.tabs.count() == 7
            report['checks']['first_use_connection_page'] = window.tabs.currentIndex() == 2
            for row in range(7):
                window.navigation.setCurrentRow(row)
                app.processEvents()
            report['checks']['sidebar_navigation'] = window.tabs.currentIndex() == 3
            window.navigation.setCurrentRow(0)
            window.show()
            app.processEvents()
            deadline = time.monotonic() + 0.22
            while time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            screen = window.screen()
            report['checks']['window_bounds_guard_installed'] = (
                getattr(app, '_mynas_window_bounds_guard', None) is not None)
            report['checks']['window_inside_available_geometry'] = (
                screen is not None and
                screen.availableGeometry().contains(window.frameGeometry()))
            report['checks']['window_header_controls_visible'] = (
                window.connect_button.isVisible() and window.navigation.isVisible() and
                window.content_scroll.viewport().height() > 0)
            report['checks']['modern_dashboard_render'] = not window.grab().isNull() and window.workspace_title.text() == 'Tổng quan'
            report['checks']['empty_states'] = window.control_center.drive_stack.currentIndex() == 0 and window.control_center.sync_stack.currentIndex() == 0
            report['checks']['sidebar_icons'] = all(not window.navigation.item(i).icon().isNull() for i in range(7))
            from system_network import parse_status, verify_bundle
            missing = {'state':'Missing','scope':'','ips':[],'peers':[]}
            window.apply_system_state(missing)
            report['checks']['system_vpn_bootstrap_ui'] = window.mode.count() == 3 and window.system_install.isEnabled() and window.system_connect.isEnabled()
            report['checks']['automatic_alias_ui'] = backend.valid_host('mynas') == backend.NAS_ALIAS_IP and hasattr(window, 'alias_status') and not hasattr(window, 'windows_alias')
            parsed = parse_status({'BackendState':'Stopped','TailscaleIPs':None})
            report['checks']['system_vpn_status_parser'] = parsed['state']=='Stopped' and not parsed['scope']
            report['checks']['independent_network_payload'] = verify_bundle().name == 'MyNasNetworkSetup.exe'
            import system_network as vpn
            from setup_ui import ensure_network_component
            original_ready, original_install = vpn.dependency_ready, vpn.install
            bootstrap_calls = []
            def fake_install(progress):
                bootstrap_calls.append('install')
                progress('Package verification')
                return {'state':'Stopped','restart_required':False}
            try:
                vpn.dependency_ready = lambda: False
                vpn.install = fake_install
                ensure_network_component()
                report['checks']['mandatory_dependency_bootstrap'] = bootstrap_calls == ['install']
                vpn.dependency_ready = lambda: True
                ensure_network_component()
                report['checks']['existing_dependency_not_reinstalled'] = bootstrap_calls == ['install']
            finally:
                vpn.dependency_ready, vpn.install = original_ready, original_install
            from folder_sync import sync_pair
            local, remote = root/'sync-local', root/'sync-remote'
            local.mkdir(); remote.mkdir()
            (local/'example.txt').write_text('sample', encoding='utf-8')
            synced = sync_pair(local, remote, root/'sync-state.json')
            report['checks']['sync_module'] = synced['files'] == 1 and (remote/'example.txt').read_text(encoding='utf-8') == 'sample'
            from windows_smb import WindowsSMB
            smb = WindowsSMB()
            smb.host, smb.shares = '192.168.1.1', ['fixture']
            smb._root = lambda: remote
            mounted = smb.call('mount', {'share':'fixture'})
            batch = smb.call('batch_begin')
            smb.call('upload', {'source':str(local/'example.txt'),'remote_path':'upload.txt'})
            smb.call('download', {'remote_path':'upload.txt','destination':str(local/'download.txt')})
            smb.call('batch_end', batch)
            smb.call('remove', {'path':'upload.txt'})
            smb.disconnect()
            report['checks']['native_windows_smb_operations'] = (
                mounted['entries'][0]['name'] == 'example.txt' and
                (local/'download.txt').read_text(encoding='utf-8') == 'sample' and
                not (remote/'upload.txt').exists())
            pdf = root/'sample.pdf'
            writer = QPdfWriter(str(pdf))
            painter = QPainter(writer)
            painter.drawText(40, 80, 'MyNas package verification')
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
            from media_cache import PreviewCache
            cache = PreviewCache(max_bytes=7, max_item_bytes=4)
            cache.put(('session', 'share', 'a', 4, 1), b'abcd')
            cache.put(('session', 'share', 'b', 4, 1), b'efgh')
            report['checks']['bounded_image_preview_cache'] = (
                cache.byte_count == 4 and
                cache.get(('session', 'share', 'a', 4, 1)) is None and
                cache.get(('session', 'share', 'b', 4, 1)) == b'efgh')
            from media_stream import BufferedMedia, read_small_file
            original_audio = audio_file.read_bytes()
            report['checks']['cancellable_native_preview_reader'] = (
                read_small_file(audio_file, 2 * 1024 * 1024, lambda: True) == original_audio)
            from http.client import HTTPConnection
            from urllib.parse import urlsplit
            stream = BufferedMedia(audio_file, lambda: True).start()
            try:
                endpoint = urlsplit(stream.wait_ready(5))
                connection = HTTPConnection(endpoint.hostname, endpoint.port, timeout=5)
                try:
                    connection.request('GET', endpoint.path, headers={'Range': 'bytes=4-29'})
                    response = connection.getresponse()
                    report['checks']['buffered_media_exact_range'] = (
                        response.status == 206 and response.read() == original_audio[4:30])
                finally:
                    connection.close()
                player.setSource(QUrl(stream.url))
                player.play()
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and player.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia:
                    app.processEvents(); time.sleep(0.02)
                report['checks']['qt_buffered_media_playback'] = (
                    player.error() == QMediaPlayer.Error.NoError and player.duration() >= 200)
                player.stop(); player.setSource(QUrl())
            finally:
                stream.close()
            stream_state = stream.stats()
            report['checks']['buffered_media_clean_shutdown'] = (
                stream_state['closed'] and not stream_state['active_nas_reads'] and
                stream_state['cache_bytes'] == 0)
            from windows_directory import enumerate_directory
            metadata = enumerate_directory(root)
            audio_metadata = dict(metadata or []).get(audio_file.name)
            exact_audio = audio_file.lstat()
            report['checks']['batched_directory_file_identity'] = bool(audio_metadata and
                (audio_metadata.st_size, audio_metadata.st_mtime_ns, audio_metadata.st_ino) ==
                (exact_audio.st_size, exact_audio.st_mtime_ns, exact_audio.st_ino))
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
