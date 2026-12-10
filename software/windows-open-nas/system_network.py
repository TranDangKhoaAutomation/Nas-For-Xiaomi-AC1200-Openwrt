"""MyNas-owned system VPN. No calls to the installed Tailscale application."""
import ctypes
import hashlib
import ipaddress
import json
import os
import re
import socket
import stat
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

import independent_network as net

TAILNET = ipaddress.ip_network('100.64.0.0/10')
cli_path = net.cli_path
dependency_ready = net.dependency_ready
_elevated_action = net.elevated_action
verify_bundle = net.verify_bundle
_cli = net.cli

def is_tailnet_ip(host):
    try:
        return ipaddress.ip_address(host) in TAILNET
    except ValueError:
        return False

def login_url(value):
    try:
        p = urlsplit(str(value))
        return str(value) if p.scheme == 'https' and p.hostname in (
            'login.tailscale.com', 'controlplane.tailscale.com') and not p.username and not p.password and p.port in (None,443) else ''
    except ValueError:
        return ''

def parse_status(data):
    if not isinstance(data, dict):
        raise ValueError('Trạng thái VPN không hợp lệ.')
    state = str(data.get('BackendState') or 'Unknown')
    self_info = data.get('Self') or {}
    tailnet = data.get('CurrentTailnet') or {}
    ident = [str(self_info.get('ID') or ''), str(self_info.get('UserID') or ''),
             str(tailnet.get('Name') or ''), str(tailnet.get('MagicDNSSuffix') or '')]
    scope = hashlib.sha256(('mynas-private-system-v2|'+'|'.join(ident)).encode()).hexdigest() if state == 'Running' and ident[0] and (ident[2] or ident[3]) else ''
    peers = []
    for peer in (data.get('Peer') or {}).values():
        if not isinstance(peer,dict):
            continue
        for ip in peer.get('TailscaleIPs') or []:
            if isinstance(ip,str) and is_tailnet_ip(ip):
                peers.append({'ip':ip,'name':str(peer.get('HostName') or ip)[:100],
                              'online':bool(peer.get('Online'))})
    return {'state':state,'scope':scope,'ips':[ip for ip in (data.get('TailscaleIPs') or []) if isinstance(ip,str) and is_tailnet_ip(ip)],
            'peers':peers,'url':login_url(data.get('AuthURL',''))}


def empty(state):
    return {'state':state,'scope':'','ips':[],'peers':[],'url':''}

def status():
    try:
        if not dependency_ready():
            return empty('Missing')
        if net.legacy_active():
            return empty('Conflict')
        state=net.service_state(net.SERVICE)
        if state==1:
            return empty('Stopped')
        if state!=4:
            return empty('Starting')
        result=_cli(['status','--json'])
        return parse_status(json.loads(result.stdout))
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired, TypeError, AttributeError):
        return empty('Unavailable')

def connect(allow_switch=False):
    current=status()
    if current['state']=='Missing':
        raise RuntimeError('Chưa cài MyNas Network Service.')
    if current['state']=='Conflict' and not allow_switch:
        raise RuntimeError('Tailscale cũ đang chạy. Xác nhận chuyển sang mạng riêng MyNas.')
    if net.service_state(net.SERVICE)!=4 or net.legacy_active():
        _elevated_action('activate' if allow_switch else 'start')
        end=time.monotonic()+45
        while time.monotonic()<end:
            current=status()
            if current['state'] not in ('Starting','Unavailable'):
                break
            time.sleep(1)
        if current['state'] in ('Starting','Unavailable','Conflict','Missing'):
            raise RuntimeError('Dịch vụ mạng MyNas chưa sẵn sàng. Kiểm tra trạng thái hoặc quay lại mạng cũ.')
    if current['state']=='Running':
        return current
    hostname='mynas-'+re.sub(r'[^a-z0-9-]','-',os.environ.get('COMPUTERNAME','windows').lower()).strip('-')[:50]
    args=['up','--unattended=true','--accept-dns=false','--accept-routes=false',
          '--shields-up=true','--hostname='+hostname]
    output=''
    try:
        result=_cli(args,timeout=25)
        output=(result.stdout or '')+'\n'+(result.stderr or '')
    except subprocess.TimeoutExpired as error:
        def decode(value):
            return value.decode('utf-8','replace') if isinstance(value,bytes) else value or ''
        output=decode(error.stdout)+'\n'+decode(error.stderr)
    state=status()
    if state['state']!='Running' and not state['url']:
        for candidate in re.findall(r'https://[^\s<>"]+',output):
            if login_url(candidate):
                state['url']=login_url(candidate)
                break
    if state['state'] not in ('Running','Starting','NeedsLogin','NeedsMachineAuth') and not state['url']:
        raise RuntimeError('MyNas Network chưa kết nối ('+str(state['state'])+'). Không tự đặt lại cấu hình hoặc chuyển sang Tailscale cũ.')
    return state

def disconnect():
    result=_cli(['down'])
    if result.returncode:
        raise RuntimeError('Chưa ngắt được VPN MyNas.')
    return status()

def rollback():
    _elevated_action('rollback')
    return status()

def install(progress=None):
    net.install_component(progress)
    state=status()
    if state['state']=='Missing':
        raise RuntimeError('Cài đặt chưa tạo đủ thành phần mạng MyNas.')
    return state

def require_peer(host, expected_scope):
    state = status()
    if state['state'] != 'Running' or not expected_scope or state['scope'] != expected_scope:
        raise RuntimeError('VPN Windows chưa kết nối hoặc tài khoản đã thay đổi. Kiểm tra lại kết nối.')
    if not is_tailnet_ip(host) or not any(p['ip']==host for p in state['peers']):
        raise RuntimeError('IP NAS không thuộc danh sách thiết bị Tailscale của phiên Windows hiện tại.')
    # UDP connect selects the OS route/source without sending an SMB packet.
    # Fail closed if Windows would use another interface for the tailnet IP.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((host,445))
            source = probe.getsockname()[0]
    except OSError:
        raise RuntimeError('Windows chưa có đường mạng đến NAS.') from None
    if source not in state.get('ips', []):
        raise RuntimeError('Đường mạng Windows đến NAS không đi qua VPN đã xác thực.')
    return state

def _alias_addresses():
    from open_nas import NAS_ALIAS
    try:
        return {entry[4][0] for entry in socket.getaddrinfo(NAS_ALIAS, 445, type=socket.SOCK_STREAM)}
    except socket.gaierror:
        return set()


def windows_alias_ready():
    from open_nas import NAS_ALIAS_IP
    return _alias_addresses() == {NAS_ALIAS_IP}


def alias_hosts_append(raw):
    """Return an idempotent, fixed hosts entry without modifying other entries."""
    from open_nas import NAS_ALIAS, NAS_ALIAS_IP
    if b'\x00' in raw:
        raise ValueError('Định dạng hosts không được hỗ trợ; không sửa tệp.')
    alias = NAS_ALIAS.encode('ascii')
    target = NAS_ALIAS_IP.encode('ascii')
    found = set()
    for line in raw.splitlines():
        parts = line.split(b'#', 1)[0].split()
        if len(parts) > 1 and alias in [part.lower().rstrip(b'.') for part in parts[1:]]:
            found.add(parts[0])
    if found and found != {target}:
        raise ValueError('Tên mynas đã được sử dụng bởi địa chỉ khác; không ghi đè.')
    if found:
        return b''
    newline = b'' if not raw or raw.endswith((b'\r', b'\n')) else b'\r\n'
    return newline + target + b' ' + alias + b' # MyNas managed alias\r\n'


def _hosts_file():
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not length or length >= len(buffer):
        raise RuntimeError('Không xác định được thư mục hệ thống Windows.')
    return Path(buffer.value) / 'drivers' / 'etc' / 'hosts'


def _check_alias_conflict():
    from open_nas import NAS_ALIAS_IP
    addresses = _alias_addresses()
    if addresses and addresses != {NAS_ALIAS_IP}:
        raise RuntimeError('Tên mynas đang trỏ đến máy khác; không tự đổi DNS.')
    path = _hosts_file()
    if not path.is_file() or path.is_symlink() or getattr(path.stat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError('Tệp hosts Windows không hợp lệ.')
    if path.stat().st_size > 1024 * 1024:
        raise RuntimeError('Tệp hosts quá lớn; không tự thay đổi.')
    alias_hosts_append(path.read_bytes())
    return path


def configure_windows_alias():
    """Only this fixed, explicitly elevated operation can append the alias."""
    from open_nas import NAS_ALIAS_IP
    state = status()
    require_peer(NAS_ALIAS_IP, state.get('scope', ''))
    path = _check_alias_conflict()
    with path.open('r+b') as stream:
        raw = stream.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise RuntimeError('Tệp hosts quá lớn; không tự thay đổi.')
        extra = alias_hosts_append(raw)
        if extra:
            try:
                stream.seek(0, os.SEEK_END)
                stream.write(extra)
                stream.flush()
                os.fsync(stream.fileno())
            except OSError:
                stream.seek(len(raw))
                stream.truncate()
                raise
    subprocess.run([str(path.parents[2] / 'ipconfig.exe'), '/flushdns'],
                   capture_output=True, timeout=10, creationflags=net.NO_WINDOW, check=False)
    if not windows_alias_ready():
        raise RuntimeError('Windows chưa phân giải được mynas tới đúng NAS.')


def enable_windows_alias(expected_scope):
    from open_nas import NAS_ALIAS_IP
    require_peer(NAS_ALIAS_IP, expected_scope)
    _check_alias_conflict()
    if not windows_alias_ready():
        net.elevated_windows_alias()
    if not windows_alias_ready():
        raise RuntimeError('Windows chưa phân giải được mynas tới đúng NAS.')
    require_peer(NAS_ALIAS_IP, expected_scope)
    return True


def unc_scope(path, state):
    host = path[2:].split(chr(92),1)[0]
    if not is_tailnet_ip(host):
        return ''
    scope = state.get('scope','')
    if state.get('state') != 'Running' or not scope or not any(p.get('ip') == host for p in state.get('peers',[])):
        raise ValueError('Bật MyNas Network và chọn thiết bị NAS đã xác thực trước khi thêm đường dẫn từ xa.')
    return scope

def check_unc(path, scope):
    host = path[2:].split(chr(92),1)[0]
    if is_tailnet_ip(host):
        if not scope:
            raise RuntimeError('Cấu hình từ xa cũ chưa gắn danh tính VPN. Thêm lại cấu hình khi VPN Windows kết nối.')
        require_peer(host, scope)
    return path

