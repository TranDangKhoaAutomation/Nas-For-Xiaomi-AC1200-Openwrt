"""Fixture tests for the fresh-only, staged NAS crypto profile helper."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('crypto-profile.sh')
MODULES_CONF = '# examples:\n# options mod1 option=val\n# blacklist mod2\n'


class CryptoProfileTests(unittest.TestCase):
    def setUp(self):
        self.shell = shutil.which('bash') or ('C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else None)
        if not self.shell:
            self.skipTest('bash unavailable')
        self.tmp = tempfile.TemporaryDirectory(prefix='mynas-crypto-profile-')
        self.root = Path(self.tmp.name)
        self.modules = self.root / 'modules.d'
        self.sys = self.root / 'sys-module'
        self.backups = self.root / 'root'
        self.proc = self.root / 'proc-modules'
        for directory in (self.modules, self.sys, self.backups):
            directory.mkdir(parents=True)
        self.eip = self.modules / '09-crypto-hw-eip93'
        self.eip.write_text('crypto-hw-eip93\n', newline='\n')
        self.ksmbd = self.modules / '41-fs-ksmbd'
        self.ksmbd.write_text('ksmbd\n', newline='\n')
        self.proc.write_text('', newline='\n')
        self.modules_conf = self.root / 'modules.conf'
        self.modules_conf.write_text(MODULES_CONF, newline='\n')
        self.config = self.root / 'nas_disks'

    def tearDown(self):
        self.tmp.cleanup()

    def run_helper(self, mode, extra_env=None):
        env = os.environ.copy()
        env.update({
            'NAS_CONFIG': str(self.config),
            'NAS_MODULES_DIR': str(self.modules),
            'NAS_MODULES_CONF': str(self.modules_conf),
            'NAS_SYS_MODULE_DIR': str(self.sys),
            'NAS_PROC_MODULES': str(self.proc),
            'NAS_PROFILE_BACKUP_ROOT': str(self.backups),
        })
        env.update(extra_env or {})
        return subprocess.run([self.shell, str(SCRIPT), mode], env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_active_module_stages_atomic_files_and_preserves_original_bytes(self):
        loaded = self.sys / 'crypto_hw_eip93'
        loaded.mkdir()
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn('REBOOT_REQUIRED', result.stdout)
        self.assertIn('# My Nas software-AES profile: crypto-hw-eip93', self.eip.read_text())
        self.assertIn('# My Nas software-AES profile: ksmbd', self.ksmbd.read_text())
        self.assertIn('blacklist crypto_hw_eip93', self.modules_conf.read_text())
        self.assertIn('blacklist ksmbd', self.modules_conf.read_text())
        backups = list(self.backups.glob('mynas-crypto-profile.*'))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / '09-crypto-hw-eip93').read_bytes(), b'crypto-hw-eip93\n')
        self.assertEqual((backups[0] / '41-fs-ksmbd').read_bytes(), b'ksmbd\n')
        self.assertEqual((backups[0] / 'modules.conf').read_bytes(), MODULES_CONF.encode())
        self.assertTrue(loaded.is_dir(), 'helper must not unload active modules')
        self.assertEqual(list(self.modules.glob('*.mynas-new.*')), [])
        rerun = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(rerun.returncode, 3)
        self.assertEqual(len(list(self.backups.glob('mynas-crypto-profile.*'))), 1)

    def test_check_only_reports_plan_without_mutation(self):
        (self.sys / 'ksmbd').mkdir()
        result = self.run_helper('--check-only')
        self.assertEqual(result.returncode, 3)
        self.assertIn('PROFILE_STAGE_REQUIRED', result.stdout)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\n')
        self.assertEqual(self.ksmbd.read_text(), 'ksmbd\n')
        self.assertEqual(self.modules_conf.read_text(), MODULES_CONF)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_proc_modules_detects_canonical_underscore_name(self):
        self.proc.write_text('crypto_hw_eip93 123 0 - Live 0\n', newline='\n')
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn('REBOOT_REQUIRED', result.stdout)
        self.assertIn('blacklist crypto_hw_eip93', self.modules_conf.read_text())

    def test_existing_nas_configuration_preserves_any_profile_and_files(self):
        self.config.write_text("config smb 'smb'\n\toption backend 'ksmbd'\n", newline='\n')
        (self.sys / 'crypto_hw_eip93').mkdir()
        original = (self.eip.read_bytes(), self.ksmbd.read_bytes(), self.modules_conf.read_bytes())
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 0)
        self.assertIn('PROFILE_PRESERVED', result.stdout)
        self.assertEqual((self.eip.read_bytes(), self.ksmbd.read_bytes(), self.modules_conf.read_bytes()), original)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_unknown_autoload_and_symlink_fail_closed(self):
        self.eip.write_text('crypto-hw-eip93\nunrelated-module\n', newline='\n')
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\nunrelated-module\n')
        self.eip.unlink()
        self.eip.symlink_to(self.ksmbd)
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.modules_conf.read_text(), MODULES_CONF)

    def test_existing_modules_conf_is_preserved_and_repeated_stage_is_idempotent(self):
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.modules_conf.read_text().startswith(MODULES_CONF))
        first = self.modules_conf.read_bytes()
        again = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(again.returncode, 0)
        self.assertEqual(self.modules_conf.read_bytes(), first)
        self.assertEqual(len(list(self.backups.glob('mynas-crypto-profile.*'))), 1)

    def test_malformed_managed_block_refuses_mutation(self):
        original = '# BEGIN My Nas software-AES profile\nblacklist other_module\n'
        self.modules_conf.write_text(original, newline='\n')
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\n')
        self.assertEqual(self.modules_conf.read_text(), original)

    def test_stage_requires_explicit_pristine_smb_confirmation(self):
        result = self.run_helper('--stage-fresh')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\n')
        self.assertEqual(self.modules_conf.read_text(), MODULES_CONF)

    def test_stale_temp_symlink_is_not_followed_and_failed_rename_cleans_temp(self):
        sentinel = self.root / 'sentinel'
        sentinel.write_text('keep\n', newline='\n')
        stale = Path(str(self.eip) + '.mynas-new.AAAAAA')
        stale.symlink_to(sentinel)
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(stale.is_symlink())
        self.assertEqual(sentinel.read_text(), 'keep\n')
        self.assertEqual(list(self.modules.glob('*.mynas-new.*')), [stale])

        self.eip.write_text('crypto-hw-eip93\n', newline='\n')
        fakebin = self.root / 'fakebin'
        fakebin.mkdir()
        bash_env = fakebin / 'bash_env'
        bash_env.write_text('mv() { return 1; }\n', newline='\n')
        env = {'BASH_ENV': str(bash_env)}
        failed = self.run_helper('--stage-fresh-confirmed', env)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\n')
        self.assertEqual(list(self.modules.glob('*.mynas-new.*')), [stale])

    def test_symlink_backup_root_refuses_without_touching_modules(self):
        other = self.root / 'outside'
        other.mkdir()
        self.backups.rmdir()
        self.backups.symlink_to(other, target_is_directory=True)
        result = self.run_helper('--stage-fresh-confirmed')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.eip.read_text(), 'crypto-hw-eip93\n')
        self.assertEqual(self.modules_conf.read_text(), MODULES_CONF)


if __name__ == '__main__':
    unittest.main()
