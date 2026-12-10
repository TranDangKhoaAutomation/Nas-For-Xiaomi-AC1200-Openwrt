import io
import tarfile
import unittest
import zipfile
from unittest.mock import patch
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import json
import hashlib
import build as builder
import re
from build import make_tar, make_zip, validate_tar, router_payload

class PackageTests(unittest.TestCase):
    def test_router_download_catalog_uses_real_release_asset_names_and_versions(self):
        source = (builder.CORE/'nas-connect.js').read_text(encoding='utf-8')
        names = set(re.findall(r'/releases/latest/download/([^\s\x27\x22]+)', source))
        current_names = {name for _,name in builder.APP_ASSETS}
        self.assertTrue(current_names.issubset(names), (current_names, names))
        self.assertTrue(names.issubset(current_names | set(builder.LEGACY_ASSETS) |
                                      {'Cai-NAS.cmd', 'KhoaNAS-Router.tar.gz', 'SHA256SUMS.txt'}), names)
        config = json.loads((builder.HERE/'release.json').read_text(encoding='utf-8'))
        self.assertIn('v' + config['windows_version'], source)
        self.assertIn('v' + config['android_version'], source)

    def test_release_aliases_match_current_apps_without_duplicate_installers_in_zip(self):
        with tempfile.TemporaryDirectory(prefix='mynas-release-test-') as temporary:
            root = Path(temporary)
            fixtures = {
                'distribution/BAT-DAU.txt': b'MyNas quick start\n',
                'distribution/Cai-NAS.cmd.in': b'@@ROUTER_SHA@@\n',
                'software/android/assets/native-licenses.txt': b'Android notices\n',
                'software/windows-open-nas/assets/THIRD-PARTY-NOTICES.md': b'Windows notices\n',
                'releases/windows-open-nas/native-licenses.txt': b'Native notices\n',
            }
            config = {'version': 'test', 'sha256': {}}
            for field,name in builder.APP_ASSETS:
                relative = 'releases/fixture/' + name
                data = ('fixture-' + field).encode()
                fixtures[relative] = data
                config[field] = relative
                config['sha256'][field] = hashlib.sha256(data).hexdigest()
            fixtures['distribution/release.json'] = json.dumps(config).encode()
            for relative,data in fixtures.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            output = root / 'output'
            with patch.object(builder, 'ROOT', root), patch.object(builder, 'HERE', root/'distribution'), \
                    patch.object(builder, 'router_payload', return_value={'VERSION': b'test\n'}):
                builder.build(output)
            for old,current in builder.LEGACY_ASSETS.items():
                self.assertEqual((output/old).read_bytes(), (output/current).read_bytes())
            with zipfile.ZipFile(output/'MyNas-Ready.zip') as archive:
                names = {Path(name).name for name in archive.namelist()}
                self.assertIn('MyNas.exe', names)
                self.assertIn('MyNas-Android.apk', names)
                self.assertNotIn('KhoaNAS-Open.exe', names)
                self.assertNotIn('KhoaNAS-Android.apk', names)
                self.assertNotIn('MyNas-Android-x86_64.apk', names)
            sums = (output/'SHA256SUMS.txt').read_text().splitlines()
            self.assertEqual(len(sums), len(list(output.iterdir())) - 1)
            for line in sums:
                expected,name = line.split('  ', 1)
                self.assertEqual(hashlib.sha256((output/name).read_bytes()).hexdigest(), expected)

    def test_zip_matches_with_windows_and_unix_host_defaults(self):
        original = zipfile.ZipInfo
        payload = {'BAT-DAU.txt': 'Tiếng Việt'.encode(), 'sample.apk': bytes(range(256))}
        archives = []
        for host in [0, 3]:
            class HostZipInfo(original):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    self.create_system = host
            with patch('zipfile.ZipInfo', HostZipInfo):
                archives.append(make_zip(payload))
        self.assertEqual(archives[0], archives[1])
        with zipfile.ZipFile(io.BytesIO(archives[0])) as archive:
            self.assertEqual({name.removeprefix('MyNas-Ready/'): archive.read(name)
                              for name in archive.namelist()}, payload)

    def test_running_tailnet_is_not_started_again(self):
        shell = shutil.which('bash') or ('C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else None)
        if not shell: self.skipTest('bash unavailable')
        helper=Path(__file__).with_name('service-helper.sh').read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for process,service,expected in [(0,1,'enable\n'),(1,0,'enable\nstatus\n'),(1,1,'enable\nstatus\nstart\n')]:
                (root/'test.sh').write_text(helper+f'''
pidof() {{ return {process}; }}
service() {{ echo "$1" >> trace; if [ "$1" = status ]; then return {service}; fi; }}
nas_start_if_stopped service tailscaled
''',newline='\n')
                trace=root/'trace'
                if trace.exists(): trace.unlink()
                subprocess.run([shell,'test.sh'],cwd=root,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.assertEqual(trace.read_text(),expected)
    def test_payload_has_no_device_state(self):
        payload=router_payload({'version':'test'})
        self.assertIn('payload/luci/nas-smb.uc',payload)
        self.assertIn('payload/luci/nas-accounts.js',payload)
        self.assertIn('payload/luci/nas-service-guard',payload)
        self.assertIn('payload/luci/nas-smb-userspace.uc',payload)
        self.assertIn('payload/luci/nas-smb-userspace.sh',payload)
        self.assertIn('payload/luci/patch-smb-userspace.uc',payload)
        self.assertIn('crypto-profile.sh',payload)
        for name in payload:
            self.assertFalse(any(bad in name for bad in ('/keys/','ksmbdpwd.db','tailscaled.state','etc/config','id_ed25519')))

    def test_remote_smb_io_profile_preserves_limits_and_repeated_install(self):
        shell = shutil.which('bash') or ('C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else None)
        if not shell: self.skipTest('bash unavailable')
        helper = Path(__file__).with_name('service-helper.sh').read_text()
        profile = r'''config_get_ram() {
    ramsize="$1"
    if [ "$ramsize" -lt 134073 ];then
        printf 'smb2 max read = 128K\nsmb2 max write = 128K\nsmb2 max trans = 128K\n'
    elif [ "$ramsize" -lt 262146 ];then
        printf 'smb2 max read = 1M\n'
        printf 'smb2 max write = 1M\n'
        printf 'smb2 max trans = 1M\n'
    fi
    printf 'server signing = auto\n'
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            init = root/'ksmbd.init'
            init.write_text(profile, newline='\n')
            script = helper + r'''
set -eu
nas_tune_ksmbd_remote_io ksmbd.init
[ "$NAS_KSMBD_IO_CHANGED" = 1 ]
. ./ksmbd.init
config_get_ram 131072 > low
config_get_ram 248560 > remote
nas_tune_ksmbd_remote_io ksmbd.init
[ "$NAS_KSMBD_IO_CHANGED" = 0 ]
'''
            (root/'test.sh').write_text(script, newline='\n')
            subprocess.run([shell,'test.sh'],cwd=root,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertEqual((root/'low').read_text(), 'smb2 max read = 128K\nsmb2 max write = 128K\nsmb2 max trans = 128K\nserver signing = auto\n')
            self.assertEqual((root/'remote').read_text(), 'smb2 max read = 256K\nsmb2 max write = 256K\nsmb2 max trans = 1M\nserver signing = auto\n')
            for fixture, expected_code in [(profile.replace('= 1M', '= 2M'), 0), ('if broken\n'+profile, 1)]:
                init.write_text(fixture, newline='\n')
                (root/'test.sh').write_text(helper+'\nnas_tune_ksmbd_remote_io ksmbd.init\n', newline='\n')
                completed = subprocess.run([shell,'test.sh'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.assertEqual(completed.returncode, expected_code)
                self.assertEqual(init.read_text(), fixture)
                self.assertEqual(list(root.glob('*.mynas-io.*')), [])

    def test_archive_roundtrip_is_deterministic(self):
        data={'install.sh':b'echo ok\n','payload/a':b'test'}
        blob=make_tar(data)
        self.assertEqual(blob,make_tar(dict(reversed(list(data.items())))))
        validate_tar(blob,data)
        with self.assertRaises(ValueError): validate_tar(blob,{'install.sh':b'other'})

    def test_archive_rejects_links_and_path_traversal(self):
        for name,kind in [('KhoaNAS-Router/../../etc/passwd',tarfile.REGTYPE),('KhoaNAS-Router/a',tarfile.SYMTYPE)]:
            buffer=io.BytesIO()
            with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
                item=tarfile.TarInfo(name); item.type=kind; item.linkname='/etc/passwd'
                archive.addfile(item,io.BytesIO())
            with self.assertRaises(ValueError): validate_tar(buffer.getvalue(),{})

if __name__ == '__main__': unittest.main()
