"""Use the Windows SMB redirector for system VPN/LAN; keep the embedded
Tailscale transport separate. No credential export, global policy changes,
or disconnection of other Windows applications' SMB sessions.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import shutil
import stat
import threading
import time
import uuid

from desktop_client import EngineError
from network_drives import NETRESOURCE
from open_nas import valid_host, NAS_ALIAS, NAS_ALIAS_IP
import system_network as vpn

def component(value):
    if not isinstance(value, str) or not value or value in ('.','..') or value.endswith((' ','.')):
        raise ValueError('Tên chia sẻ hoặc tệp SMB không hợp lệ.')
    if any(ord(c)<32 or c in '\\/:*?"<>|' for c in value):
        raise ValueError('Tên chia sẻ hoặc tệp SMB không hợp lệ.')
    if value.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        raise ValueError('Tên thiết bị Windows không được dùng làm đường dẫn NAS.')
    return value

def relative_parts(value):
    if not isinstance(value,str):
        raise ValueError('Đường dẫn NAS không hợp lệ.')
    return [component(p) for p in value.replace('/','\\').split('\\')] if value else []

def native_error(code):
    messages = {5:'Không có quyền SMB.', 53:'Không tìm thấy NAS.', 67:'Không tìm thấy chia sẻ SMB.',
        86:'Sai tài khoản hoặc mật khẩu SMB.', 1219:'Windows đang dùng tài khoản SMB khác cho NAS. Kiểm tra phiên hiện tại; MyNas không tự ngắt các kết nối đó.',
        1326:'Đăng nhập SMB thất bại.', 64:'NAS đã ngắt kết nối.', 1231:'Không có đường mạng tới NAS.'}
    return EngineError('SMB Windows ('+str(code)+'): '+messages.get(code,'Không thực hiện được yêu cầu. Kiểm tra mạng và quyền NAS.'))

class USE_INFO_1(ctypes.Structure):
    _fields_ = [('local',wintypes.LPWSTR),('remote',wintypes.LPWSTR),
        ('_unused_password',ctypes.c_void_p),('status',wintypes.DWORD),
        ('kind',wintypes.DWORD),('refs',wintypes.DWORD),('uses',wintypes.DWORD)]

def list_network_uses():
    """Read connection metadata, never dereference the password field."""
    lib=ctypes.WinDLL('netapi32',use_last_error=True)
    fn=lib.NetUseEnum
    fn.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),
        wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD)]
    fn.restype=wintypes.DWORD
    free=lib.NetApiBufferFree
    free.argtypes=[ctypes.c_void_p]
    resume=wintypes.DWORD()
    rows=[]
    for _ in range(32):
        ptr=ctypes.c_void_p()
        count,total=wintypes.DWORD(),wintypes.DWORD()
        try:
            code=fn(None,1,ctypes.byref(ptr),65536,ctypes.byref(count),ctypes.byref(total),ctypes.byref(resume))
            if code not in (0,234):
                raise native_error(code)
            entries=ctypes.cast(ptr,ctypes.POINTER(USE_INFO_1))
            for i in range(count.value):
                e=entries[i]
                rows.append((e.local or '',e.remote or '',int(e.status),int(e.refs)))
        finally:
            if ptr.value:
                free(ptr)
        if code==0:
            return rows
    raise EngineError('Không kiểm tra được toàn bộ phiên SMB hiện có.')

def cancel_unused_connection(remote):
    fn=ctypes.WinDLL('mpr',use_last_error=True).WNetCancelConnection2W
    fn.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.BOOL]
    fn.restype=wintypes.DWORD
    # Do not change persistent mappings or force closure of open files.
    return fn(remote,0,False)

def recover_stale_sessions(host):
    canonical=valid_host(host)
    host=NAS_ALIAS if isinstance(host,str) and host.casefold()==NAS_ALIAS else canonical
    prefix=chr(92)*2+host.casefold()+chr(92)
    rows=list_network_uses()
    candidates={remote for local,remote,status,refs in rows
                if not local and remote.casefold().startswith(prefix)
                and status==2 and refs==0}
    # A remote name can have multiple uses. Never cancel a target with
    # any live, mapped, or referenced connection in the same snapshot.
    protected={remote.casefold() for local,remote,status,refs in rows
               if local or status!=2 or refs!=0}
    removed=[]
    for remote in sorted(candidates):
        if remote.casefold() not in protected:
            if cancel_unused_connection(remote)==0:
                removed.append(remote)
    return removed

def authenticate(path, user, password):
    if not user.strip():
        raise ValueError('Nhập tài khoản SMB.')
    lib = ctypes.WinDLL('mpr',use_last_error=True)
    fn = lib.WNetAddConnection2W
    fn.argtypes = [ctypes.POINTER(NETRESOURCE),wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD]
    fn.restype = wintypes.DWORD
    resource = NETRESOURCE(0,1,0,0,None,path,None,None)
    code = fn(ctypes.byref(resource),password,user,0)
    if code==1219:
        # Repair one time, restricted to disconnected deviceless sessions
        # on the exact NAS IP. Never cancel an existing active drive.
        host=path[2:].split(chr(92),1)[0]
        try:
            recovered=recover_stale_sessions(host)
        except (OSError,EngineError,ValueError):
            recovered=[]
        if recovered:
            code=fn(ctypes.byref(resource),password,user,0)
    if code:
        raise native_error(code)

class SHARE_INFO_1(ctypes.Structure):
    _fields_ = [('name',wintypes.LPWSTR),('type',wintypes.DWORD),('remark',wintypes.LPWSTR)]

def enumerate_shares(host):
    lib = ctypes.WinDLL('netapi32',use_last_error=True)
    fn = lib.NetShareEnum
    fn.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),
        wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD)]
    fn.restype = wintypes.DWORD
    free = lib.NetApiBufferFree
    free.argtypes = [ctypes.c_void_p]
    resume = wintypes.DWORD(0)
    out = set()
    for _ in range(32):
        pointer=ctypes.c_void_p()
        count,total=wintypes.DWORD(),wintypes.DWORD()
        try:
            code=fn('\\\\'+host,1,ctypes.byref(pointer),65536,ctypes.byref(count),ctypes.byref(total),ctypes.byref(resume))
            if code not in (0,234):
                raise native_error(code)
            entries=ctypes.cast(pointer,ctypes.POINTER(SHARE_INFO_1))
            for i in range(count.value):
                item=entries[i]
                if item.type==0 and item.name and not item.name.endswith('$'):
                    try:
                        out.add(component(item.name))
                    except ValueError:
                        pass
        finally:
            if pointer.value:
                free(pointer)
        if code==0:
            return sorted(out,key=str.casefold)
    raise EngineError('Danh sách chia sẻ SMB quá lớn. Nhập tên chia sẻ cụ thể.')

def is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&0x400)

class WindowsSMB:
    def __init__(self):
        self.host = ''
        self.scope = ''
        self.shares = []
        self.share = ''
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._batch = None
        self._active = 0
        self._done = self._total = 0
        self._started = 0.
        self._route_time = 0.

    def connect(self, params):
        self.disconnect()
        host = valid_host(params['host'])
        scope = params.get('system_scope','')
        if vpn.is_tailnet_ip(host):
            vpn.require_peer(host,scope)
        elif scope:
            raise EngineError('Địa chỉ LAN không khớp chế độ VPN.')
        self._route_time=time.monotonic()
        user=params.get('user','').strip()
        password=params.get('password','')
        if not user:
            raise ValueError('Nhập tài khoản SMB.')
        hint=params.get('share_hint','').strip()
        if hint:
            hint=component(hint)
            if hint.endswith('$'):
                raise ValueError('Chọn thư mục chia sẻ dữ liệu, không phải chia sẻ quản trị.')
        # Always discover all shares. A saved selection is a preference, not a filter.
        shares=[]
        warning=''
        try:
            authenticate('\\\\'+host+'\\IPC$',user,password)
            shares=enumerate_shares(host)
        except (OSError,EngineError) as exc:
            if not hint:
                raise EngineError('Chưa liệt kê được chia sẻ SMB. '+str(exc)) from None
            warning='NAS không cho liệt kê chia sẻ; đang dùng thư mục ưu tiên.'
        if not shares:
            if not hint:
                raise EngineError('NAS không trả về chia sẻ dữ liệu. Nhập tên chia sẻ SMB ở trang Kết nối.')
            target='\\\\'+host+'\\'+hint
            authenticate(target,user,password)
            with os.scandir(target) as scan:
                next(scan,None)
            shares=[hint]
            warning=warning or 'NAS không trả về danh sách; đang dùng thư mục ưu tiên.'
        self.host,self.scope,self.shares=host,scope,shares
        result={'shares':shares,'route':'windows-smb','share_warning':warning}
        if host == NAS_ALIAS_IP and scope:
            # Establish Windows name resolution and a separate deviceless SMB
            # session for Explorer, without exporting credentials or changing mappings.
            try:
                vpn.enable_windows_alias(scope)
                if not vpn.windows_alias_ready():
                    raise RuntimeError('Tên mynas chưa trỏ đúng NAS.')
                vpn.require_peer(host,scope)
                authenticate('\\\\'+NAS_ALIAS+'\\IPC$',user,password)
                result['alias_ready']=True
            except (OSError,RuntimeError,ValueError):
                result['alias_ready']=False
                result['alias_warning']='Chưa tự kết nối được đường dẫn mynas trong Explorer. NAS qua IP vẫn hoạt động.'
        return result

    def disconnect(self):
        with self._lock:
            if self._active:
                raise EngineError('Chờ tác vụ truyền tệp hoàn tất.')
            self.host=self.share=self.scope=''
            self.shares=[]
            self._batch=None
            self._cancel.set()
        # Windows owns the SMB session; never cancel existing drive mappings.

    def check_route(self):
        if not self.host:
            raise EngineError('Chưa kết nối NAS.')
        if self.scope and time.monotonic()-self._route_time>=3:
            vpn.require_peer(self.host,self.scope)
            self._route_time=time.monotonic()

    def _root(self):
        return Path('\\\\'+self.host+'\\'+self.share)

    def path(self, rel, missing=False, root_allowed=False):
        self.check_route()
        if not self.share:
            raise EngineError('Chưa chọn thư mục chia sẻ.')
        parts=relative_parts(rel)
        if not parts and not root_allowed:
            raise ValueError('Không thao tác trên gốc thư mục chia sẻ.')
        p=self._root()
        for i,name in enumerate(parts):
            p=p/name
            try:
                st=p.lstat()
            except FileNotFoundError:
                if missing and i==len(parts)-1:
                    return p
                raise
            if is_link(st):
                raise ValueError('Không truy cập liên kết hoặc junction trên NAS.')
        return p

    @staticmethod
    def entry(p,st):
        return {'name':p.name,'directory':stat.S_ISDIR(st.st_mode),'size':st.st_size,'modified':st.st_mtime}

    def listing(self, rel=''):
        p=self.path(rel,root_allowed=True)
        entries=[]
        with os.scandir(p) as scan:
            for item in scan:
                try:
                    st=item.stat(follow_symlinks=False)
                    if not is_link(st):
                        entries.append(self.entry(Path(item.name),st))
                except FileNotFoundError:
                    continue
        entries.sort(key=lambda x:(not x['directory'],x['name'].casefold()))
        result={'share':self.share,'entries':entries}
        try:
            disk=shutil.disk_usage(self._root())
            result.update(total=disk.total,available=disk.free)
        except OSError:
            pass
        return result

    def copy(self, source, destination, upload):
        size=source.stat().st_size
        with self._lock:
            if not self._batch and not self._active:
                self._cancel.clear()
                self._total=self._done=0
                self._started=time.monotonic()
            if self._cancel.is_set():
                raise InterruptedError('Đã hủy truyền tệp.')
            self._active+=1
            self._total+=size
        tmp=destination.with_name('.mynas-'+uuid.uuid4().hex+'.part') if upload else destination
        created=False
        try:
            if destination.exists():
                raise FileExistsError('Đích đã tồn tại; không tự ghi đè.')
            if not source.is_file():
                raise ValueError('Chỉ truyền tệp thông thường.')
            with source.open('rb') as src:
                with tmp.open('xb') as dst:
                    created=True
                    while True:
                        if self._cancel.is_set():
                            raise InterruptedError('Đã hủy truyền tệp.')
                        self.check_route()
                        chunk=src.read(1024*1024)
                        if not chunk:
                            break
                        dst.write(chunk)
                        with self._lock:
                            self._done+=len(chunk)
            if self._cancel.is_set():
                raise InterruptedError('Đã hủy truyền tệp.')
            if upload:
                # Windows rename fails atomically if another file already exists.
                os.rename(tmp,destination)
            created=False
            return {'bytes':size}
        finally:
            if created:
                try:
                    tmp.unlink()
                except OSError:
                    pass
            with self._lock:
                self._active-=1

    def call(self,method,params=None,timeout=30):
        p=params or {}
        if method=='disconnect':
            self.disconnect()
            return {}
        if method=='cancel':
            self._cancel.set()
            return {}
        if method=='transfer':
            with self._lock:
                return {'done':self._done,'total':self._total,'speed':int(self._done/max(.001,time.monotonic()-self._started))}
        if method=='stop_media':
            return {}
        self.check_route()
        if method=='batch_begin':
            with self._lock:
                if self._active or self._batch:
                    raise EngineError('Đã có tác vụ truyền tệp.')
                self._cancel.clear()
                self._batch=uuid.uuid4().hex
                self._total=self._done=0
                self._started=time.monotonic()
                return {'id':self._batch}
        if method=='batch_end':
            with self._lock:
                if self._active or p.get('id')!=self._batch:
                    raise EngineError('Tác vụ truyền tệp chưa kết thúc.')
                self._batch=None
                return {}
        if method=='mount':
            name=component(p['share'])
            if name not in self.shares:
                raise EngineError('Chia sẻ không thuộc phiên NAS đã xác thực.')
            self.share=name
            try:
                return self.listing()
            except Exception:
                self.share=''
                raise
        if method=='list':
            return self.listing(p.get('path',''))
        if method=='mkdir':
            self.path(p['path'],missing=True).mkdir()
        elif method=='rename':
            source=self.path(p['from'])
            target=self.path(p['to'],missing=True)
            if target.exists():
                raise FileExistsError('Tên đích đã tồn tại.')
            source.rename(target)
        elif method=='remove':
            target=self.path(p['path'])
            if target.is_dir():
                target.rmdir()
            else:
                target.unlink()
        elif method=='media_info':
            target=self.path(p['path'])
            return self.entry(target,target.stat())
        elif method=='media':
            target=self.path(p['remote_path'])
            if not target.is_file():
                raise ValueError('Không phải tệp.')
            return {'local_file':str(target)}
        elif method=='upload':
            return self.copy(Path(p['source']),self.path(p['remote_path'],missing=True),True)
        elif method=='download':
            return self.copy(self.path(p['remote_path']),Path(p['destination']),False)
        else:
            raise EngineError('Thao tác SMB Windows chưa hỗ trợ: '+method)
        return {}

class RoutedClient:
    """One API shared by the file and backup views. Only embedded mode uses Go SMB."""
    def __init__(self,embedded=None,native=None):
        from desktop_client import DesktopClient
        self.embedded=embedded or DesktopClient()
        self.native=native or WindowsSMB()
        self.native_active=False

    def start(self):
        return self.embedded.start()

    def call(self,method,params=None,timeout=30):
        p=dict(params or {})
        if method=='connect':
            if p.get('remote'):
                self.native.disconnect()
                self.native_active=False
                p.pop('system_scope',None)
                p.pop('share_hint',None)
                return self.embedded.call(method,p,timeout=timeout)
            if not self.native_active and getattr(self.embedded,'_process',None):
                self.embedded.call('disconnect',timeout=8)
            self.native_active=False
            result=self.native.connect(p)
            self.native_active=True
            return result
        if method in ('state','login','discover','logout','router_request'):
            if method=='router_request' and self.native_active:
                self.native.check_route()
            return self.embedded.call(method,p,timeout=timeout)
        if self.native_active:
            result=self.native.call(method,p,timeout=timeout)
            if method=='disconnect':
                self.native_active=False
            return result
        return self.embedded.call(method,p,timeout=timeout)

    def close(self):
        try:
            self.native.disconnect()
        finally:
            self.embedded.close()
