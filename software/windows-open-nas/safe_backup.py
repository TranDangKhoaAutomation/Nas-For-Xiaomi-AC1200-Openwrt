"""Conservative Windows NAS folder transfer; no destructive options."""
import ipaddress
import json
import os
import subprocess
import urllib.request
from pathlib import Path

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

def backup_args(source, destination, threads, log):
    if threads not in (1, 2, 4):
        raise ValueError('Use 1, 2 or 4 threads')
    source, destination = str(source), str(destination)
    if not source or not destination.startswith('\\\\') or source.startswith('\\\\'):
        raise ValueError('Select a local source and an SMB UNC destination')
    if not Path(source).is_absolute():
        raise ValueError('Source must be absolute')
    return ['robocopy.exe', source, destination, '/E', '/Z', f'/MT:{threads}',
            '/R:2', '/W:2', '/COPY:DAT', '/DCOPY:DT', '/FFT', '/XJ', '/SL',
            '/XC', '/XN', '/XO', '/NP', '/V', '/FP', '/BYTES',
            '/XD', '$RECYCLE.BIN', 'System Volume Information', f'/UNILOG:{log}']

def existing_robocopy():
    r = subprocess.run(['tasklist.exe', '/FI', 'IMAGENAME eq robocopy.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True, timeout=8, creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError('Cannot check active Robocopy')
    return b'"robocopy.exe"' in r.stdout.lower()

def overloaded(load, ram):
    return load >= 4 or ram < 15

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError('Unexpected NAS redirect')

def verify_tailnet_peer(host):
    # Only send the LuCI credential over the active Tailscale peer route.
    r = subprocess.run(['tailscale.exe', 'status', '--json'], capture_output=True,
                       timeout=8, creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError('Tailscale unavailable')
    state = json.loads(r.stdout)
    if state.get('BackendState') != 'Running' or not any(
        host in (v.get('TailscaleIPs') or []) and v.get('Online')
        for v in (state.get('Peer') or {}).values()
    ):
        raise RuntimeError('NAS is not an online Tailscale peer')

def source_disk_number(source):
    drive = Path(source).drive
    if len(drive) != 2 or drive[1] != ':':
        raise ValueError('Select a local Windows drive')
    env = dict(os.environ, KHOANAS_SRC_LETTER=drive[0])
    r = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
        '$ErrorActionPreference="Stop"; (Get-Partition -DriveLetter $env:KHOANAS_SRC_LETTER).DiskNumber'],
        env=env,capture_output=True,timeout=8,creationflags=NO_WINDOW)
    if r.returncode or not r.stdout.strip().isdigit():
        raise RuntimeError('Could not identify source disk for safety monitoring')
    return int(r.stdout.strip())

def source_disk_error(number, since):
    env = dict(os.environ, KHOANAS_DISK=str(number), KHOANAS_SINCE=since)
    script = r"""$n=[int]$env:KHOANAS_DISK
$start=[datetime]::Parse($env:KHOANAS_SINCE)
try {
 $events=Get-WinEvent -FilterHashtable @{LogName='System';StartTime=$start;Id=7,11,51,129,153,157} -ErrorAction Stop
} catch { if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { exit 0 }; exit 3 }
$pattern='Disk '+$n+'\b|Harddisk'+$n+'\\'
if ($events | Where-Object {($_.ProviderName -eq 'disk' -and $_.Message -match $pattern) -or $_.ProviderName -eq 'UASPStor'}) {exit 2}
exit 0"""
    r = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                       env=env,capture_output=True,timeout=10,creationflags=NO_WINDOW)
    if r.returncode not in (0,2):
        raise RuntimeError('Source disk telemetry unavailable')
    return r.returncode == 2

class NasHealth:
    """Use authenticated OpenWrt ubus over Tailscale; no persisted credentials."""
    def __init__(self, host, user, password):
        ip = ipaddress.ip_address(host)
        if ip.version != 4 or ip not in ipaddress.ip_network('100.64.0.0/10'):
            raise ValueError('NAS health requires the trusted Tailscale IPv4')
        verify_tailnet_peer(host)
        self.url = f'http://{host}/ubus'
        self.token = '0' * 32
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.token = self.call('session', 'login', {'username':user, 'password':password, 'timeout':600})['ubus_rpc_session']

    def call(self, obj, method, args):
        body = json.dumps({'jsonrpc':'2.0','id':1,'method':'call',
                           'params':[self.token,obj,method,args]}).encode()
        req = urllib.request.Request(self.url, body, {'Content-Type':'application/json'})
        with self.opener.open(req, timeout=5) as response:
            result = json.load(response).get('result')
        if not isinstance(result,list) or len(result)<2 or result[0]!=0:
            raise RuntimeError('NAS health permission or RPC failure')
        return result[1]

    def sample(self):
        info = self.call('system','info',{})
        mem = info['memory']
        if mem.get('available') is None or not mem['total']:
            raise RuntimeError('NAS available RAM not reported')
        return float(info['load'][0])/65536, 100.0*mem['available']/mem['total']
