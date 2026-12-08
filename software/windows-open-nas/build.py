"""Build the Qt 6 opener without shadowing Windows' native ICU library."""
import argparse
import ast
import hashlib
import json
import marshal
import os
import types
from pathlib import Path
import subprocess
import sys
from build_native import build_engine

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--work', type=Path, required=True)
parser.add_argument('--go', type=Path)
args = parser.parse_args()
source = Path(__file__).resolve().parent
tree = ast.parse((source / 'open_nas.py').read_text(encoding='utf-8'))
version = next(ast.literal_eval(node.value) for node in tree.body
               if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'APP_VERSION' for target in node.targets))
parts = tuple(int(part) for part in version.split('.')) + (0,)
args.output.mkdir(parents=True, exist_ok=True)
args.work.mkdir(parents=True, exist_ok=True)
native = args.work.resolve() / 'native' / 'mynas-network.exe'
notices = args.work.resolve() / 'native' / 'native-licenses.txt'
native_info = build_engine(native, notices, args.go)
(args.work / 'native-build-info.json').write_text(json.dumps(native_info, ensure_ascii=False, indent=2), encoding='utf-8')
spec = args.work / 'KhoaNAS-Open.spec'
spec.write_text(f'''
from pathlib import PureWindowsPath
from PyInstaller.utils.win32.versioninfo import VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
a = Analysis([{str(source / 'open_nas.py')!r}], pathex=[{str(source)!r}],
    binaries=[], datas=[({str(source / 'assets')!r}, 'assets'),
        ({str(native)!r}, 'native'), ({str(notices)!r}, 'assets')],
    hiddenimports=[], hookspath=[], runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtQml', 'PySide6.QtQuick'],
    noarchive=False)
# Qt on current Windows uses the OS ICU API. A developer PATH may contain
# an unrelated ICU build with versioned exports (for example ICU 78). Never
# bundle that library over Windows' unversioned icuuc.dll.
a.binaries = [item for item in a.binaries
    if PureWindowsPath(item[0]).name.lower() not in ('icuuc.dll', 'icudt78.dll')]
pyz = PYZ(a.pure)
version_info = VSVersionInfo(ffi=FixedFileInfo(filevers={parts!r}, prodvers={parts!r},
    mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)), kids=[
    StringFileInfo([StringTable('040904b0', [
        StringStruct('CompanyName', 'Trần Đăng Khoa'),
        StringStruct('FileDescription', 'My Nas'),
        StringStruct('FileVersion', {version!r}),
        StringStruct('ProductName', 'My Nas'),
        StringStruct('ProductVersion', {version!r}),
        StringStruct('LegalCopyright', '© Trần Đăng Khoa.'),
        StringStruct('OriginalFilename', 'KhoaNAS-Open.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033,1200])])])
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='KhoaNAS-Open',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, icon={str(source / 'assets' / 'khoa-nas.ico')!r}, version=version_info)
''', encoding='utf-8')
environment = dict(os.environ, PYINSTALLER_CONFIG_DIR=str((args.work / 'cache').resolve()))
subprocess.run([sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', str(spec),
    '--distpath', str(args.output.resolve()), '--workpath', str((args.work / 'build').resolve())],
    env=environment, check=True)

# Verify actual bundled code, rather than trusting an EXE version resource or
# a successful incremental build that may have reused an old PYZ code cache.
from PyInstaller.archive.readers import CArchiveReader
archive = CArchiveReader(str(args.output / 'KhoaNAS-Open.exe'))
embedded = archive.open_embedded_archive('PYZ.pyz')
def fingerprint(code):
    constants = tuple(fingerprint(value) if isinstance(value, types.CodeType) else value
                      for value in code.co_consts)
    return hashlib.sha256(marshal.dumps((code.co_code, code.co_names, code.co_varnames,
        code.co_freevars, code.co_cellvars, constants))).digest()
for name in ('open_nas', 'setup_ui', 'desktop_runtime', 'transfer_ui', 'safe_backup',
             'desktop_client', 'main_window', 'files_ui', 'backup_ui', 'package_check'):
    current = compile((source / (name + '.py')).read_text(encoding='utf-8'), name + '.py', 'exec')
    if fingerprint(embedded.extract(name)) != fingerprint(current):
        raise RuntimeError('Bundled code differs from source: ' + name)
for relative, original in (('native/mynas-network.exe', native), ('assets/native-licenses.txt', notices)):
    matching = [name for name in archive.toc if name.replace('\\', '/') == relative]
    if len(matching) != 1 or hashlib.sha256(archive.extract(matching[0])).digest() != hashlib.sha256(original.read_bytes()).digest():
        raise RuntimeError('Bundled native resource differs from build: ' + relative)
print('Verified embedded application modules against current source: ' + version)
