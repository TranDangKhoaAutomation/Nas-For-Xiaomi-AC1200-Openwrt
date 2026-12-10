"""System network component owned by MyNas, independent of the Tailscale MSI."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import winreg

SERVICE = 'MyNasNetwork'
LEGACY_SERVICE = 'Tailscale'
PIPE = r'\\.\pipe\ProtectedPrefix\Administrators\MyNasNetwork\daemon'
NO_WINDOW = getattr(subprocess,'CREATE_NO_WINDOW',0)
REQUIRED_FILES = ('MyNasNetwork.exe','MyNasNetCtl.exe','wintun.dll',
                  'NETWORK-LICENSES.txt','WINTUN-LICENSE.txt')

def component_dir():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
        r'SOFTWARE\Microsoft\Windows\CurrentVersion',0,
        winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as key:
        base,kind=winreg.QueryValueEx(key,'ProgramFilesDir')
    if kind!=winreg.REG_SZ or not Path(base).is_absolute():
        raise RuntimeError('Không xác định được thư mục Program Files an toàn.')
    return Path(base)/SERVICE

def service_state(name):
    if name not in (SERVICE,LEGACY_SERVICE):
        raise ValueError('Unknown service')
    class SERVICE_STATUS(ctypes.Structure):
        _fields_=[(key,wintypes.DWORD) for key in ('type','state','accepted','exit',
            'specific','checkpoint','wait_hint')]
    api=ctypes.WinDLL('advapi32',use_last_error=True)
    api.OpenSCManagerW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenSCManagerW.restype=wintypes.HANDLE
    api.OpenServiceW.argtypes=[wintypes.HANDLE,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenServiceW.restype=wintypes.HANDLE
    api.QueryServiceStatus.argtypes=[wintypes.HANDLE,ctypes.POINTER(SERVICE_STATUS)]
    api.QueryServiceStatus.restype=wintypes.BOOL
    api.CloseServiceHandle.argtypes=[wintypes.HANDLE]
    manager=api.OpenSCManagerW(None,None,1)
    if not manager:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        handle=api.OpenServiceW(manager,name,4)
        if not handle:
            error=ctypes.get_last_error()
            if error==1060:
                return None
            raise ctypes.WinError(error)
        try:
            state=SERVICE_STATUS()
            if not api.QueryServiceStatus(handle,ctypes.byref(state)):
                raise ctypes.WinError(ctypes.get_last_error())
            return int(state.state)
        finally:
            api.CloseServiceHandle(handle)
    finally:
        api.CloseServiceHandle(manager)

def legacy_active():
    return service_state(LEGACY_SERVICE) not in (None,1)

def cli_path():
    directory=component_dir()
    p=directory/'MyNasNetCtl.exe'
    return p if p.is_file() else None

def dependency_ready():
    if service_state(SERVICE) is None:
        return False
    directory=component_dir()
    if not all((directory/name).is_file() for name in REQUIRED_FILES):
        return False
    # Verify the installed service refers to the protected component path,
    # not the previous official service or a user-writable copy.
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
        r'SYSTEM\CurrentControlSet\Services\MyNasNetwork') as key:
        image,_=winreg.QueryValueEx(key,'ImagePath')
    target=str(directory/'MyNasNetwork.exe')
    if str(image).strip().casefold() not in (target.casefold(),('"'+target+'"').casefold()):
        raise RuntimeError('Dịch vụ MyNas trỏ đến EXE không hợp lệ.')
    return True

def bundle_dir():
    return Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'network'

def verify_bundle(directory=None):
    directory=Path(directory) if directory is not None else bundle_dir()
    manifest=json.loads((directory/'bundle.json').read_text(encoding='utf-8'))
    if manifest.get('service')!=SERVICE or manifest.get('socket')!=PIPE:
        raise RuntimeError('Bộ cài mạng không đúng danh tính MyNas.')
    installer=directory/'MyNasNetworkSetup.exe'
    rec=manifest.get('installer') or {}
    if not re.fullmatch(r'[0-9a-f]{64}',str(rec.get('sha256',''))):
        raise RuntimeError('Thiếu SHA-256 của thành phần mạng.')
    if installer.stat().st_size!=rec.get('bytes'):
        raise RuntimeError('Kích thước bộ cài mạng không đúng.')
    digest=hashlib.sha256()
    with installer.open('rb') as stream:
        for data in iter(lambda:stream.read(1024*1024),b''):
            digest.update(data)
    if digest.hexdigest()!=rec['sha256']:
        raise RuntimeError('SHA-256 thành phần mạng MyNas không khớp.')
    return installer

def elevated_action(action):
    if action not in ('install','start','activate','rollback'):
        raise ValueError('Invalid MyNas network action')
    installer=verify_bundle()
    return _run_elevated(installer, action)

def elevated_windows_alias():
    if not getattr(sys, 'frozen', False):
        raise RuntimeError('Cần bản cài MyNas để bật tên truy cập Windows.')
    return _run_elevated(Path(sys.executable).resolve(), '--configure-windows-alias')

def _run_elevated(installer, action):
    # The helper has no caller-controlled executable paths. Its payload is
    # embedded and it verifies hashes before registering the service.
    class SHELLEXECUTEINFO(ctypes.Structure):
        _fields_=[('cbSize',wintypes.DWORD),('fMask',wintypes.ULONG),('hwnd',wintypes.HWND),
            ('lpVerb',wintypes.LPCWSTR),('lpFile',wintypes.LPCWSTR),('lpParameters',wintypes.LPCWSTR),
            ('lpDirectory',wintypes.LPCWSTR),('nShow',ctypes.c_int),('hInstApp',wintypes.HINSTANCE),
            ('lpIDList',ctypes.c_void_p),('lpClass',wintypes.LPCWSTR),('hkeyClass',wintypes.HKEY),
            ('dwHotKey',wintypes.DWORD),('hIcon',wintypes.HANDLE),('hProcess',wintypes.HANDLE)]
    info=SHELLEXECUTEINFO()
    info.cbSize=ctypes.sizeof(info)
    info.fMask=0x40|0x100
    info.lpVerb='runas'
    info.lpFile=str(installer)
    info.lpParameters=action
    info.lpDirectory=str(installer.parent)
    info.nShow=0
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    shell.ShellExecuteExW.argtypes=[ctypes.POINTER(SHELLEXECUTEINFO)]
    shell.ShellExecuteExW.restype=wintypes.BOOL
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise RuntimeError('Windows từ chối quyền quản trị hoặc UAC bị hủy.')
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    try:
        result=kernel.WaitForSingleObject(info.hProcess,0xffffffff)
        code=wintypes.DWORD()
        if result!=0 or not kernel.GetExitCodeProcess(info.hProcess,ctypes.byref(code)):
            raise RuntimeError('Không xác minh được kết quả bộ cài mạng MyNas.')
        if code.value:
            raise RuntimeError('Thành phần mạng MyNas chưa hoàn tất (mã '+str(code.value)+'). Kiểm tra dịch vụ và thử lại.')
    finally:
        kernel.CloseHandle(info.hProcess)

def cli(args,timeout=12):
    exe=cli_path()
    if exe is None:
        raise RuntimeError('Chưa cài MyNas Network Service.')
    return subprocess.run([str(exe),'--socket='+PIPE,*args],
        capture_output=True,text=True,encoding='utf-8',errors='replace',
        timeout=timeout,creationflags=NO_WINDOW)

def install_component(progress=None):
    progress=progress or (lambda _:None)
    if dependency_ready():
        return
    progress('Đang kiểm tra thành phần mạng được nhúng trong MyNas…')
    verify_bundle()
    progress('Chấp thuận UAC để cài MyNas Network Service và adapter riêng.')
    elevated_action('install')
    if not dependency_ready():
        raise RuntimeError('MyNas Network Service chưa được đăng ký đầy đủ.')
