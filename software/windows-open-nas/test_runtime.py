"""Exercise real per-user IPC/locking in isolated processes, without touching Run."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import desktop_runtime
import open_nas
from setup_ui import application


def fixture(root, probe=False):
    os.environ['LOCALAPPDATA'] = root
    directory = open_nas.install_dir()
    directory.mkdir(exist_ok=True)
    app = application(open_nas.asset('mynas.ico'))
    app.setQuitOnLastWindowClosed(False)
    runtime = desktop_runtime.DesktopRuntime(app)
    started = runtime.start()
    print(json.dumps({'started': started}), flush=True)
    if probe:
        if started: runtime.cleanup()
        return
    if not started: raise RuntimeError('fixture lock unavailable')
    events = directory/'events.jsonl'
    def record(value):
        with events.open('a',encoding='utf8') as file:file.write(json.dumps(value)+'\n')
    from types import SimpleNamespace
    def settings():
        record('settings')
        runtime.window = SimpleNamespace(
            open_nas_link=lambda link: record({'link': link, 'inside_app': True}),
            has_active_jobs=lambda: False, isVisible=lambda: False)
    runtime.settings = settings
    from PySide6.QtCore import QTimer
    QTimer.singleShot(15000,app.quit)
    app.exec()


class RuntimeTests(unittest.TestCase):
    def test_real_ipc_has_one_owner_and_revalidates_links(self):
        app = application(open_nas.asset('mynas.ico'))
        with tempfile.TemporaryDirectory(prefix='khoanas-ipc-') as root, patch.dict(os.environ,LOCALAPPDATA=root):
            directory=open_nas.install_dir();directory.mkdir()
            (directory/'allowed-hosts.json').write_text(json.dumps(['192.168.1.1']))
            process=subprocess.Popen([sys.executable,__file__,'--fixture',root],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertEqual(json.loads(process.stdout.readline()),{'started':True})
                probe=subprocess.run([sys.executable,__file__,'--probe',root],capture_output=True,text=True,timeout=5,check=True)
                self.assertEqual(json.loads(probe.stdout),{'started':False})
                self.assertEqual(desktop_runtime.relay({'action':'background'}),{'ok':True})
                status = desktop_runtime.relay({'action':'status'})
                self.assertEqual(status, {'ok':True,'status':{'version':open_nas.APP_VERSION,
                    'connected':False,'mounted':False,'tailnet':None}})
                self.assertFalse((directory/'events.jsonl').exists())
                self.assertEqual(desktop_runtime.relay({'action':'settings'}),{'ok':True})
                self.assertEqual(desktop_runtime.relay({'action':'open','link':'mynas://open?host=8.8.8.8&share=bad'}),{'ok':False})
                self.assertEqual(desktop_runtime.relay({'action':'execute','link':'calc.exe'}),{'ok':False})
                self.assertEqual(desktop_runtime.relay({'action':'open','link':'mynas://open?host=192.168.1.1&share=Photos'}),{'ok':True})
                records=[json.loads(line) for line in (directory/'events.jsonl').read_text().splitlines()]
                self.assertEqual(records,['settings','settings',
                    {'link':'mynas://open?host=192.168.1.1&share=Photos','inside_app':True}])
                self.assertEqual(desktop_runtime.relay({'action':'quit-for-update'}),{'ok':True})
                self.assertEqual(process.wait(timeout=5),0)
            finally:
                if process.poll() is None:process.terminate();process.wait(timeout=5)
                process.stdout.close();process.stderr.close()
        app.processEvents()

    def test_downloaded_build_installs_network_before_copy_and_launch(self):
        app=application(open_nas.asset('mynas.ico'))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'Download.exe'
            source.write_bytes(b'test')
            installed=root/'installed'
            installed.mkdir()
            events=[]
            with patch.object(sys,'frozen',True,create=True), patch.object(sys,'executable',str(source)), patch.object(open_nas,'install_dir',return_value=installed), patch.object(open_nas,'registered_startup_directory',return_value=None), patch.object(open_nas,'legacy_data_directory',return_value=None), patch.object(open_nas,'load_hosts',return_value=[]), patch.object(desktop_runtime,'relay',return_value=None), patch.object(desktop_runtime,'ensure_network_component',side_effect=lambda:events.append('network')), patch.object(open_nas,'copy_installed_files',side_effect=lambda:events.append('app')), patch.object(open_nas,'register_shortcut',side_effect=lambda:events.append('shortcut')), patch.object(desktop_runtime.subprocess,'Popen',side_effect=lambda *a,**k:events.append('launch')):
                self.assertTrue(desktop_runtime.relocate(None,False))
            self.assertEqual(events,['network','app','shortcut','launch'])

    def test_disabled_startup_exits_without_installing_or_showing_settings(self):
        with patch.object(open_nas,'startup_enabled',return_value=False), patch.object(desktop_runtime,'relocate') as relocate, patch.object(desktop_runtime,'DesktopRuntime') as runtime:
            self.assertEqual(desktop_runtime.run(background=True),0)
            relocate.assert_not_called();runtime.assert_not_called()


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1] in ('--fixture','--probe'):
        fixture(sys.argv[2],probe=sys.argv[1]=='--probe')
    else: unittest.main()
