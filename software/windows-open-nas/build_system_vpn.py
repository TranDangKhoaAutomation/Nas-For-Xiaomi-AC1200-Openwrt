"""Reproducible source preparation for the independent MyNas Windows VPN.

Does not install a driver/service, alter the existing Tailscale installation,
or read any network identity. Source and toolchain downloads are verified.
Run with a new, disposable build directory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request
from urllib.parse import urlsplit
import zipfile

GO_VERSION = '1.27.5'
UPSTREAM = 'v1.106.4'
WINTUN_VERSION = '0.14.1'
WINTUN_SHA256 = '07c256185d6ee3652e09fa55c0b673e2624b565e02c4b9091c79ca7d2f24ef51'

def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def fetch(url, target, expected, allowed, max_bytes):
    target = Path(target)
    if target.is_file() and sha256(target) == expected:
        return
    partial = target.with_suffix(target.suffix+'.part')
    try:
        with urllib.request.urlopen(url,timeout=90) as response, partial.open('wb') as out:
            origin = urlsplit(response.geturl())
            if origin.scheme != 'https' or origin.hostname not in allowed:
                raise RuntimeError('Unexpected download origin')
            h=hashlib.sha256()
            size=0
            for chunk in iter(lambda:response.read(1024*1024),b''):
                size+=len(chunk)
                if size>max_bytes:
                    raise RuntimeError('Download size exceeds limit')
                h.update(chunk)
                out.write(chunk)
            if h.hexdigest()!=expected:
                raise RuntimeError('Download SHA-256 mismatch')
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)

def go_environment(work):
    # Use the authenticated public module mirror and checksum database.
    # Never inherit GOPRIVATE or GOPROXY settings that suppress verification.
    env=dict(os.environ, GOOS='windows',GOARCH='amd64',CGO_ENABLED='0',
        GOTOOLCHAIN='local',GOPROXY='https://proxy.golang.org',
        GOSUMDB='sum.golang.org',GOPRIVATE='',GONOSUMDB='',GONOPROXY='',
        GOFLAGS='',GOWORK='off',GOENV='off',GOCACHE=str(work/'gocache'))
    return env

def prepare(work):
    work=Path(work).resolve()
    work.mkdir(parents=True,exist_ok=True)
    go=work/'toolchain'/'go'/'bin'/'go.exe'
    filename='go'+GO_VERSION+'.windows-amd64.zip'
    if not go.is_file():
        print('Fetching official Go release manifest',flush=True)
        with urllib.request.urlopen('https://go.dev/dl/?mode=json&include=all',timeout=30) as resp:
            if urlsplit(resp.geturl()).hostname!='go.dev':
                raise RuntimeError('Unexpected Go manifest origin')
            manifest=json.load(resp)
        entry=next(f for v in manifest if v['version']=='go'+GO_VERSION
                   for f in v['files'] if f['filename']==filename)
        archive=work/filename
        print('Downloading and verifying Go '+GO_VERSION,flush=True)
        fetch('https://go.dev/dl/'+filename,archive,entry['sha256'],
              {'go.dev','dl.google.com','storage.googleapis.com'},160*1024*1024)
        with zipfile.ZipFile(archive) as z:
            z.extractall(work/'toolchain')
        archive.unlink()
    version=subprocess.check_output([str(go),'version'],text=True).strip()
    if 'go'+GO_VERSION+' ' not in version:
        raise RuntimeError('Wrong Go version')
    print(version,flush=True)
    source=work/'upstream'
    if not source.is_dir():
        print('Fetching authenticated Tailscale '+UPSTREAM+' source',flush=True)
        result=subprocess.check_output([str(go),'mod','download','-json','tailscale.com@'+UPSTREAM],
            cwd=work,env=go_environment(work),text=True,encoding='utf-8')
        module=json.loads(result)
        if module.get('Error') or not module.get('Sum','').startswith('h1:'):
            raise RuntimeError('Go module download failed')
        shutil.copytree(module['Dir'],source,copy_function=shutil.copyfile)
        (work/'upstream-module.json').write_text(json.dumps({'Path':module['Path'],
            'Version':module['Version'],'Sum':module['Sum'],'GoModSum':module['GoModSum']},indent=2),encoding='utf-8')
    driver=work/'driver'
    driver.mkdir(exist_ok=True)
    if not (driver/'wintun.dll').is_file():
        print('Downloading signed Wintun driver and redistribution license',flush=True)
        archive=work/'wintun.zip'
        fetch('https://www.wintun.net/builds/wintun-'+WINTUN_VERSION+'.zip',
              archive,WINTUN_SHA256,{'www.wintun.net','wintun.net'},16*1024*1024)
        with zipfile.ZipFile(archive) as z:
            dll='wintun/bin/amd64/wintun.dll'
            (driver/'wintun.dll').write_bytes(z.read(dll))
            notices=[n for n in z.namelist() if not n.endswith('/') and
                ('license' in Path(n).name.lower() or 'copying' in Path(n).name.lower())]
            if not notices:
                raise RuntimeError('Missing driver redistribution license')
            (driver/'WINTUN-LICENSE.txt').write_bytes(b'\n\n'.join(z.read(n) for n in notices))
        archive.unlink()
    print('Source and signed driver package prepared. No system changes.',flush=True)
    return source,go,driver


# Exact, version-pinned transformations; never edit the Go module cache.
# The adapter GUID and NRPT legacy identifier are unique to MyNas.
PATCHES = [
    ('cmd/tailscaled/tailscaled_windows.go',
     'const serviceName = "Tailscale"', 'const serviceName = "MyNasNetwork"', 1),
    ('cmd/tailscaled/tailscaled_windows.go',
     'func runWindowsService(pol *logpolicy.Policy) error {',
     'func runWindowsService(pol *logpolicy.Policy) error {\n\tif mynasLegacyVPNActive() { return errors.New("Original Tailscale service is active; MyNas will not start") }', 1),
    ('cmd/tailscaled/tailscaled_windows.go',
     'permitPolicyLocks()\n\n\tfor {',
     'permitPolicyLocks()\n\tmynasGuard := time.NewTicker(3*time.Second)\n\tdefer mynasGuard.Stop()\n\n\tfor {', 1),
    ('cmd/tailscaled/tailscaled_windows.go',
     'case <-doneCh:\n\t\t\treturn false, windows.NO_ERROR',
     'case <-mynasGuard.C:\n\t\t\tif mynasLegacyVPNActive() { mynasGuard.Stop(); changes <- svc.Status{State: svc.StopPending}; cancel() }\n\t\tcase <-doneCh:\n\t\t\treturn false, windows.NO_ERROR', 1),
    ('cmd/tailscaled/install_windows.go',
     'StartType:    mgr.StartAutomatic,', 'StartType:    mgr.StartManual,', 1),
    ('cmd/tailscaled/install_windows.go',
     'Connects this computer to others on the Tailscale network.',
     'MyNas private network service (Tailscale open-source engine).', 1),
    ('cmd/tailscaled/tailscaled.go',
     'return "Tailscale"', 'return "MyNas"', 1),
    ('cmd/tailscaled/tailscaled.go',
     'strings.EqualFold(filepath.Base(dir), "tailscale")',
     'strings.EqualFold(filepath.Base(dir), "mynasnetwork")', 1),
    ('cmd/tailscaled/tailscaled.go',
     'return 41641', 'return 0', 1),
    ('paths/paths.go', r'Tailscale\tailscaled', r'MyNasNetwork\daemon', 1),
    ('paths/paths.go', '"Tailscale", "server-state.conf"',
     '"MyNasNetwork", "server-state.conf"', 2),
    ('paths/paths_windows.go',
     'strings.ToLower(filepath.Base(dirPath)) != "tailscale"',
     'strings.ToLower(filepath.Base(dirPath)) != "mynasnetwork"', 1),
    ('cmd/tailscaled/syspolicy.go', '"Tailscale", "syspolicy.json"',
     '"MyNasNetwork", "syspolicy.json"', 1),
    ('util/winutil/winutil_windows.go',
     r'SOFTWARE\Tailscale IPN', r'SOFTWARE\MyNasNetwork', 1),
    ('util/winutil/winutil_windows.go',
     r'SOFTWARE\Policies\Tailscale', r'SOFTWARE\Policies\MyNasNetwork', 1),
    ('logpolicy/logpolicy.go', '"Tailscale"', '"MyNasNetwork"', 4),
    ('net/tstun/tun_windows.go',
     'tun.WintunTunnelType = "Tailscale"', 'tun.WintunTunnelType = "MyNas"', 1),
    ('tsconst/tsconst.go', '"Tailscale Tunnel"', '"MyNas Tunnel"', 1),
    ('tsconst/tsconst.go',
     '{37217669-42da-4657-a55b-0d995d328250}',
     '{d94cc573-492f-4dbf-a8b5-f55cd15f703a}', 1),
    ('net/netmon/state.go',
     'return name == "Tailscale" ||', 'return name == "MyNas" || name == "Tailscale" ||', 1),
    ('net/dns/nrpt_windows.go',
     '{5abe529b-675b-4486-8459-25a634dacc23}',
     '{18ceff9c-8d89-46d3-9f20-4a39ac0e5f54}', 1),
]
BUILD_TAGS = 'ts_omit_clientupdate,ts_omit_logtail,ts_omit_taildrop,ts_omit_serve,ts_omit_drive,ts_omit_webclient,ts_omit_ssh'

def patch_source(source):
    # Refuse to build a partially or incorrectly patched source tree.
    # Apply all replacements in memory first, and only then write the files.
    changed={}
    for relative, old, new, count in PATCHES:
        path=source/relative
        data=changed.get(relative,path.read_text(encoding='utf-8'))
        if data.count(old)!=count:
            raise RuntimeError('Upstream patch anchor mismatch: '+relative+' / '+old)
        changed[relative]=data.replace(old,new)
    for relative,data in changed.items():
        (source/relative).write_text(data,encoding='utf-8')

def collect_notices(go, source, work, dest):
    env=go_environment(work)
    raw=subprocess.check_output([str(go),'list','-m','-json','all'],
        cwd=source,env=env,text=True,encoding='utf-8')
    decoder=json.JSONDecoder()
    modules=[]
    while raw.strip():
        obj,end=decoder.raw_decode(raw.lstrip())
        modules.append(obj)
        raw=raw.lstrip()[end:]
    sections=['MyNas Network - modified Tailscale open-source engine '+UPSTREAM,
        '=== Tailscale upstream license ===\n'+(source/'LICENSE').read_text(encoding='utf-8'),
        '=== Go license ===\n'+(go.parent.parent/'LICENSE').read_text(encoding='utf-8')]
    for module in modules:
        if module.get('Main'):
            continue
        resolved=module.get('Replace') or module
        if not resolved.get('Dir'):
            continue
        folder=Path(resolved['Dir'])
        for file in sorted(folder.iterdir()):
            if file.is_file() and file.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE','PATENTS')):
                sections.append('=== '+module['Path']+' '+module.get('Version','')+' / '+file.name+' ===\n'+file.read_text(encoding='utf-8',errors='replace'))
    dest.write_text('\n\n'.join(sections),encoding='utf-8')

def build(work):
    work=Path(work).resolve()
    source,go,driver=prepare(work)
    patched=work/'patched'
    if patched.exists():
        raise RuntimeError('Use a clean patched source directory for each build.')
    shutil.copytree(source,patched)
    patch_source(patched)
    shutil.copyfile(Path(__file__).with_name('mynas_daemon_guard_windows.go'),patched/'cmd'/'tailscaled'/'mynas_guard_windows.go')
    output=work/'network'
    output.mkdir(exist_ok=False)
    env=go_environment(work)
    for name,package in [('MyNasNetwork.exe','./cmd/tailscaled'),('MyNasNetCtl.exe','./cmd/tailscale')]:
        print('Building '+name,flush=True)
        subprocess.run([str(go),'build','-mod=readonly','-trimpath','-buildvcs=false',
            '-tags',BUILD_TAGS,'-ldflags=-s -w -X tailscale.com/version.shortStamp='+UPSTREAM.removeprefix('v')+' -X tailscale.com/version.longStamp='+UPSTREAM.removeprefix('v')+'-mynas.1','-o',str(output/name),package],
            cwd=patched,env=env,check=True)
    for file in ('wintun.dll','WINTUN-LICENSE.txt'):
        shutil.copyfile(driver/file,output/file)
    collect_notices(go,patched,work,output/'NETWORK-LICENSES.txt')
    manifest={'engine':UPSTREAM,'go':GO_VERSION,
              'service':'MyNasNetwork','adapter':'MyNas',
              'socket':r'\\.\pipe\ProtectedPrefix\Administrators\MyNasNetwork\daemon',
              'files':{p.name:{'sha256':sha256(p),'bytes':p.stat().st_size}
                       for p in sorted(output.iterdir()) if p.is_file()}}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Network engine build complete; no Windows service installed.',flush=True)

def build_installer(work):
    work=Path(work).resolve()
    go=work/'toolchain'/'go'/'bin'/'go.exe'
    patched=work/'patched'
    output=work/'network'
    manifest=json.loads((output/'manifest.json').read_text(encoding='utf-8'))
    for name,record in manifest['files'].items():
        if sha256(output/name)!=record['sha256']:
            raise RuntimeError('Engine output checksum mismatch: '+name)
    package=patched/'cmd'/'mynas-network-setup'
    package.mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_name('network_installer_windows.go'),package/'main.go')
    payload=package/'payload'
    payload.mkdir(exist_ok=True)
    for name in (*manifest['files'],'manifest.json'):
        shutil.copyfile(output/name,payload/name)
    installer=output/'MyNasNetworkSetup.exe'
    subprocess.run([str(go),'build','-mod=readonly','-trimpath','-buildvcs=false',
        '-ldflags=-s -w','-o',str(installer),'./cmd/mynas-network-setup'],
        cwd=patched,env=go_environment(work),check=True)
    manifest['installer']={'sha256':sha256(installer),'bytes':installer.stat().st_size}
    # Outer manifest is separate from the embedded payload manifest.
    (output/'bundle.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Verified independent service installer built.',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--build',action='store_true')
    parser.add_argument('--installer',action='store_true')
    args=parser.parse_args()
    (build_installer if args.installer else build if args.build else prepare)(args.work)
