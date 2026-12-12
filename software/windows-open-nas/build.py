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
bundle_group = parser.add_mutually_exclusive_group(required=True)
bundle_group.add_argument('--network-bundle', type=Path, help='Verified MyNas Network build output')
bundle_group.add_argument('--reuse-network-from', type=Path, help='Reuse the unchanged verified network bundle from a trusted release EXE')
parser.add_argument('--reuse-engine-from', type=Path, help='Reuse the unchanged native engine from a trusted installed MyNas package instead of compiling Go.')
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
if args.reuse_engine_from:
    from PyInstaller.archive.readers import CArchiveReader
    old = CArchiveReader(str(args.reuse_engine_from.resolve()))
    native.parent.mkdir(parents=True, exist_ok=True)
    for relative, target in (('native/mynas-network.exe', native), ('assets/native-licenses.txt', notices)):
        matching = [name for name in old.toc if name.replace(chr(92), '/') == relative]
        if len(matching) != 1:
            raise RuntimeError('Missing native resource in trusted package: ' + relative)
        target.write_bytes(old.extract(matching[0]))
    native_info = {'sha256': hashlib.sha256(native.read_bytes()).hexdigest(), 'bytes': native.stat().st_size, 'reused': True}
else:
    native_info = build_engine(native, notices, args.go)
(args.work / 'native-build-info.json').write_text(json.dumps(native_info, ensure_ascii=False, indent=2), encoding='utf-8')
from independent_network import verify_bundle
if args.reuse_network_from:
    from PyInstaller.archive.readers import CArchiveReader
    previous = CArchiveReader(str(args.reuse_network_from.resolve()))
    network = args.work.resolve()/'network'
    network.mkdir(parents=True, exist_ok=True)
    for name, folder in [('MyNasNetworkSetup.exe','network'),('bundle.json','network'),
                         ('NETWORK-LICENSES.txt','assets'),('WINTUN-LICENSE.txt','assets')]:
        matches = [key for key in previous.toc if key.replace(chr(92),'/') == folder+'/'+name]
        if len(matches)!=1:
            raise RuntimeError('Missing independent network resource: '+name)
        (network/name).write_bytes(previous.extract(matches[0]))
else:
    network = args.network_bundle.resolve()
verify_bundle(network)
network_files = [(str(network / name), 'network') for name in ('MyNasNetworkSetup.exe','bundle.json')]
network_files += [(str(network / name), 'assets') for name in ('NETWORK-LICENSES.txt','WINTUN-LICENSE.txt')]
spec = args.work / 'MyNas.spec'
spec.write_text(f'''
from pathlib import PureWindowsPath
from PyInstaller.utils.win32.versioninfo import VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
a = Analysis([{str(source / 'open_nas.py')!r}], pathex=[{str(source)!r}],
    binaries=[], datas=[({str(source / 'assets')!r}, 'assets'),
        ({str(native)!r}, 'native'), ({str(notices)!r}, 'assets')] + {network_files!r},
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
        StringStruct('FileDescription', 'MyNas'),
        StringStruct('FileVersion', {version!r}),
        StringStruct('ProductName', 'MyNas'),
        StringStruct('ProductVersion', {version!r}),
        StringStruct('LegalCopyright', '© Trần Đăng Khoa.'),
        StringStruct('OriginalFilename', 'MyNas.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033,1200])])])
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='MyNas',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, icon={str(source / 'assets' / 'mynas.ico')!r}, version=version_info)
''', encoding='utf-8')
environment = dict(os.environ, PYINSTALLER_CONFIG_DIR=str((args.work / 'cache').resolve()))
subprocess.run([sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', str(spec),
    '--distpath', str(args.output.resolve()), '--workpath', str((args.work / 'build').resolve())],
    env=environment, check=True)

# Verify actual bundled code, rather than trusting an EXE version resource or
# a successful incremental build that may have reused an old PYZ code cache.
from PyInstaller.archive.readers import CArchiveReader
archive = CArchiveReader(str(args.output / 'MyNas.exe'))
embedded = archive.open_embedded_archive('PYZ.pyz')
def constant_signature(value):
    if isinstance(value, types.CodeType):
        return fingerprint(value)
    if isinstance(value, tuple):
        return ('tuple', tuple(map(constant_signature, value)))
    if isinstance(value, frozenset):
        return ('frozenset', frozenset(map(constant_signature, value)))
    return (type(value).__name__, repr(value))

def fingerprint(code):
    # Compare normalized code semantics, not marshal's reference-sharing flags:
    # equivalent source and deserialized PYZ code can marshal differently.
    return (code.co_code, code.co_names, code.co_varnames, code.co_freevars,
            code.co_cellvars, code.co_argcount, code.co_posonlyargcount,
            code.co_kwonlyargcount, code.co_flags, code.co_stacksize,
            code.co_nlocals, code.co_exceptiontable,
            tuple(map(constant_signature, code.co_consts)))
for name in ('open_nas', 'setup_ui', 'desktop_runtime', 'transfer_ui', 'safe_backup',
             'desktop_client', 'main_window', 'files_ui', 'backup_ui', 'package_check',
             'control_center', 'folder_sync', 'network_drives', 'modern_theme', 'system_network',
             'independent_network', 'windows_smb', 'window_bounds', 'media_cache', 'media_stream', 'windows_directory'):
    current = compile((source / (name + '.py')).read_text(encoding='utf-8'), name + '.py', 'exec')
    if fingerprint(embedded.extract(name)) != fingerprint(current):
        raise RuntimeError('Bundled code differs from source: ' + name)
for relative, original in (('native/mynas-network.exe', native), ('assets/native-licenses.txt', notices)):
    matching = [name for name in archive.toc if name.replace(chr(92), '/') == relative]
    if len(matching) != 1 or hashlib.sha256(archive.extract(matching[0])).digest() != hashlib.sha256(original.read_bytes()).digest():
        raise RuntimeError('Bundled native resource differs from build: ' + relative)
for original, folder in network_files:
    original = Path(original)
    relative = folder + '/' + original.name
    matching = [name for name in archive.toc if name.replace(chr(92), '/') == relative]
    if len(matching)!=1 or hashlib.sha256(archive.extract(matching[0])).digest()!=hashlib.sha256(original.read_bytes()).digest():
        raise RuntimeError('Bundled system network resource differs: '+relative)
print('Verified embedded application modules and independent network payload against current source: ' + version)
