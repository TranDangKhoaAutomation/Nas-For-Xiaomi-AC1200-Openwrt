"""Host fixtures for the actual distribution installer fresh-profile flow."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


DIST = Path(__file__).resolve().parent
INSTALLER = DIST / "install.sh"
SHELL = shutil.which("bash") or (r"C:\Program Files\Git\bin\bash.exe" if os.name == "nt" else None)


class InstallerProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        if not SHELL or not Path(SHELL).is_file():
            self.skipTest("Git Bash is required for installer flow fixtures")
        self.tmp = tempfile.TemporaryDirectory(prefix="mynas-installer-profile-")
        self.root = Path(self.tmp.name)
        self.root.mkdir(exist_ok=True)
        self.fakebin = self.root / "bin"
        self.dist = self.root / "distribution"
        self.dist.mkdir()
        for name in ("crypto-profile.sh", "smb-bootstrap.sh", "service-helper.sh", "tailnet-policy.uc"):
            shutil.copy2(DIST / name, self.dist / name)
        (self.dist / "payload").mkdir()
        (self.dist / "payload/kmod-dm-zero-6.12.112.6.12.112-r1.apk").write_bytes(b"fixture module")
        (self.dist / "payload/luci").mkdir()
        (self.dist / "payload/luci/install.sh").write_text("#!/bin/sh\necho luci-payload >> \"$FIXTURE_LOG\"\n", newline="\n")
        # Keep the production flow intact while redirecting its absolute device paths into this fixture.
        source = INSTALLER.read_text(encoding="utf-8")
        prefix = self.posix(self.root)
        for path in ("/etc", "/sys", "/var", "/root", "/usr/share", "/proc"):
            source = source.replace(path, prefix + path)
        fakebin_posix = self.posix(self.fakebin)
        # Git Bash may place its own /usr/bin ahead of the supplied PATH. Pin
        # device-specific commands in this sandboxed script to explicit stubs.
        for command in ("id", "uname", "sha256sum", "apk", "uci", "pidof", "groupadd", "useradd", "modprobe", "dmsetup", "ucode"):
            source = re.sub(rf"(?<![A-Za-z0-9_-]){re.escape(command)}(?=[ \t])", f"{fakebin_posix}/{command}", source)
        (self.dist / "install.sh").write_text(source, newline="\n")
        release = self.root / "etc/openwrt_release"
        release.parent.mkdir(parents=True)
        release.write_text("DISTRIB_RELEASE='25.12.6'\nDISTRIB_TARGET='ramips/mt7621'\n", newline="\n")
        self._mkdirs("etc/config", "etc/ksmbd", "etc/samba", "etc/rc.d", "etc/init.d", "etc/modules.d", "sys/module", "proc/net", "usr/share/luci/menu.d", "var/lock", "root", "tmp", "bin")
        self._write("proc/modules", "")
        self._write("etc/group", "root:x:0:\n")
        self._write("etc/passwd", "root:x:0:0:root:/root:/bin/ash\n")
        self._write("etc/ksmbd/ksmbd.conf.template", "[global]\ninterfaces = lo br-lan\n")
        self._write("etc/init.d/samba4", "#!/bin/sh\necho samba4-$* >> \"$FIXTURE_LOG\"\n")
        self._write("etc/init.d/ksmbd", "#!/bin/sh\necho ksmbd-$* >> \"$FIXTURE_LOG\"\nexit 0\n")
        self._write("etc/init.d/tailscale", "#!/bin/sh\necho tailscale-$* >> \"$FIXTURE_LOG\"\nexit 0\n")
        self._write("etc/init.d/firewall", "#!/bin/sh\necho firewall-$* >> \"$FIXTURE_LOG\"\n")
        self.log = self.root / "commands.log"
        self.fakebin = self.root / "bin"
        self._stubs()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    @staticmethod
    def posix(path: Path) -> str:
        value = path.resolve().as_posix()
        if len(value) > 1 and value[1] == ":":
            return "/" + value[0].lower() + value[2:]
        return value

    def _mkdirs(self, *relative: str) -> None:
        for item in relative:
            (self.root / item).mkdir(parents=True, exist_ok=True)

    def _write(self, relative: str, content: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, newline="\n")

    def _stubs(self) -> None:
        stubs = {
            "id": 'echo "${FIXTURE_UID:-0}"',
            "uname": 'echo "${FIXTURE_KERNEL:-6.12.112}"',
            "sha256sum": 'exit 0',
            "flock": 'exit 0',
            "apk": r'''printf 'apk %s\n' "$*" >> "$FIXTURE_LOG"
if [ "${FIXTURE_REQUIRE_STAGED:-0}" = 1 ] && { [ "$1" = update ] || [ "$1" = add ]; }; then
  grep -Fq '# BEGIN My Nas software-AES profile' "$FIXTURE_MODULES_CONF" || { echo 'fixture detected package work before crypto staging' >&2; exit 81; }
fi
if [ "$1" = info ]; then
  case " $FIXTURE_INSTALLED " in *" $3 "*) exit 0;; esac
  exit 1
fi
if [ "$1" = add ]; then
  case " $* " in *" samba4-server "*) :;; esac
  if [ "${FIXTURE_AUTOLOAD_ON_ADD:-0}" = 1 ]; then mkdir -p "$FIXTURE_SYS_MODULE/crypto_hw_eip93"; fi
  exit 0
fi
exit 0''',
            "uci": r'''printf 'uci %s\n' "$*" >> "$FIXTURE_LOG"
save=
while [ "$#" -gt 0 ]; do
  case "$1" in
    -q) shift;;
    -c) shift 2;;
    -t) save="$2"; shift 2;;
    *) break;;
  esac
done
action="${1:-}"; shift || true
case "$action" in
  get)
    case "${1:-}" in nas_disks.smb.backend)
      [ -n "${FIXTURE_BACKEND:-}" ] && { echo "$FIXTURE_BACKEND"; exit 0; }
      ;;
    esac
    exit 1;;
  show)
    case "${1:-}" in
      ksmbd) [ -f "$FIXTURE_KSMBD_SHOW" ] && cat "$FIXTURE_KSMBD_SHOW";;
      samba4) [ -f "$FIXTURE_SAMBA_SHOW" ] && cat "$FIXTURE_SAMBA_SHOW";;
    esac
    exit 0;;
  set)
    case "${1:-}" in nas_disks.*)
      [ -f "$FIXTURE_NAS_CONFIG" ] || exit 1
      [ -z "$save" ] || printf '%s\n' "$1" >> "$save"
      ;;
    esac
    exit 0;;
  commit)
    if [ "${1:-}" = nas_disks ] && [ -n "$save" ] && [ -f "$save" ]; then
      printf "config smb 'smb'\n" > "$FIXTURE_NAS_CONFIG"
    fi
    exit 0;;
esac
exit 0''',
            "pidof": 'exit 1',
            "groupadd": 'printf "groupadd %s\\n" "$*" >> "$FIXTURE_LOG"; exit 0',
            "useradd": 'printf "useradd %s\\n" "$*" >> "$FIXTURE_LOG"; exit 0',
            "modprobe": 'printf "modprobe %s\\n" "$*" >> "$FIXTURE_LOG"; exit 0',
            "dmsetup": 'echo "zero 0"',
            "ucode": 'exit 1',
            "mount": 'exit 0',
            "ls": r'''case "$1" in
-ldn) echo "drwx------ 2 0 0 0 fixture";;
-ln) echo "-rw------- 1 0 0 0 fixture";;
*) exec /usr/bin/ls "$@";;
esac''',
        }
        for name, body in stubs.items():
            path = self.fakebin / name
            path.write_text("#!/bin/sh\n" + body + "\n", newline="\n")
            path.chmod(0o755)
        (self.dist / "payload/luci/install.sh").chmod(0o755)
        for name in ("samba4", "ksmbd", "tailscale", "firewall"):
            (self.root / f"etc/init.d/{name}").chmod(0o755)

    def _env(self, **extra: str) -> dict[str, str]:
        env = os.environ.copy()
        env.update({
            "PATH": self.posix(self.fakebin) + ":" + env.get("PATH", ""),
            "FIXTURE_LOG": self.posix(self.log),
            "FIXTURE_SYS_MODULE": self.posix(self.root / "sys/module"),
            "FIXTURE_INSTALLED": "",
            "FIXTURE_MODULES_CONF": self.posix(self.root / "etc/modules.conf"),
            "NAS_SMB_BOOTSTRAP_ROOT": self.posix(self.root),
            "NAS_SMB_LS_BIN": self.posix(self.fakebin / "ls"),
            "NAS_CONFIG": self.posix(self.root / "etc/config/nas_disks"),
            "FIXTURE_NAS_CONFIG": self.posix(self.root / "etc/config/nas_disks"),
            "NAS_MODULES_DIR": self.posix(self.root / "etc/modules.d"),
            "NAS_MODULES_CONF": self.posix(self.root / "etc/modules.conf"),
            "NAS_SYS_MODULE_DIR": self.posix(self.root / "sys/module"),
            "NAS_PROC_MODULES": self.posix(self.root / "proc/modules"),
            "NAS_PROFILE_BACKUP_ROOT": self.posix(self.root / "root"),
            "FIXTURE_KERNEL": "6.12.112",
        })
        env.update(extra)
        return env

    def _run(self, mode: str = "", **extra: str) -> subprocess.CompletedProcess[str]:
        args = [SHELL, str(self.dist / "install.sh")]
        if mode:
            args.append(mode)
        return subprocess.run(args, cwd=self.dist, env=self._env(**extra), text=True, capture_output=True, timeout=30)

    def _log(self) -> str:
        return self.log.read_text() if self.log.exists() else ""

    def test_configured_samba_existing_state_is_not_restarted_if_unchanged(self) -> None:
        (self.root / "etc/config/nas_disks").write_text("config disks 'main'\n")
        (self.root / "etc/config/samba4").write_text("config samba 'main'\n")
        (self.root / "etc/config/nas_disks").write_text("config smb 'smb'\noption backend 'samba4'\n")
        result = self._run(FIXTURE_BACKEND="samba4", FIXTURE_INSTALLED="block-mount cryptsetup lvm2 jsonfilter rpcd-mod-ucode ucode-mod-digest shadow-useradd kmod-fs-ntfs3 kmod-usb-storage kmod-usb-xhci-hcd kmod-usb-xhci-mtk kmod-usb3 tailscale luci-app-tailscale-community luci-i18n-base-vi ksmbd-server luci-app-ksmbd kmod-fs-ksmbd luci-i18n-ksmbd-vi samba4-server kmod-dm-zero")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        log = self._log()
        self.assertNotIn("samba4-disable", log)
        self.assertNotIn("samba4-restart", log)
        self.assertNotIn("uci set nas_disks.smb", log)
        self.assertNotIn("ksmbd-start", log)
        self.assertNotIn("smb2 max", (self.root / "etc/init.d/ksmbd").read_text())

    def test_legacy_and_explicit_ksmbd_profiles_are_preserved(self) -> None:
        for backend in (None, "ksmbd"):
            with self.subTest(backend=backend):
                self.log.unlink(missing_ok=True)
                cfg = "config smb 'smb'\n" + (f"option backend '{backend}'\n" if backend else "")
                (self.root / "etc/config/nas_disks").write_text(cfg)
                result = self._run("--check-only")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((self.root / "etc/config/nas_disks").read_text(), cfg)
                self.assertNotIn("uci set", self._log())

    def test_fresh_inactive_stages_crypto_before_packages_then_applies_pending(self) -> None:
        (self.root / "etc/modules.d/09-crypto-hw-eip93").write_text("crypto-hw-eip93\n")
        (self.root / "etc/modules.d/41-fs-ksmbd").write_text("ksmbd\n")
        result = self._run(FIXTURE_REQUIRE_STAGED="1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        log = self._log()
        first_apk = log.index("apk update")
        self.assertLess(log.index("apk add --no-scripts ksmbd-server"), first_apk + len(log))
        self.assertIn("nas_disks.smb.setup_pending=1", log)
        self.assertIn("nas_disks.smb.backend=samba4", log)
        self.assertNotIn("nas_disks.smb.user=", log)
        self.assertNotIn("nas_disks.smb.password=", log)
        self.assertIn("samba4-disable", log)

    def test_fresh_active_module_exits_three_before_package_or_uci_changes(self) -> None:
        (self.root / "sys/module/ksmbd").mkdir()
        (self.root / "etc/rc.d/S50ksmbd").symlink_to("../init.d/ksmbd")
        result = self._run()
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("REBOOT_REQUIRED", result.stdout)
        self.assertIn("STAGE_REBOOT_READY", result.stdout)
        log = self._log()
        self.assertNotIn("apk add", log)
        self.assertNotIn("apk update", log)
        self.assertNotIn("uci set", log)
        self.assertFalse((self.root / "etc/config/nas_disks").exists())
        self.assertTrue((self.root / "sys/module/ksmbd").is_dir())

    def test_check_only_is_read_only_for_fresh_and_active_fresh_states(self) -> None:
        before = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p != self.log}
        result = self._run("--check-only")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p != self.log}
        self.assertEqual(after, before)
        self.assertNotIn("uci set", self._log())
        (self.root / "sys/module/ksmbd").mkdir()
        before = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p != self.log}
        result = self._run("--check-only")
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        after = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p != self.log}
        self.assertEqual(after, before)
        self.assertNotIn("apk add", self._log())
        self.assertNotIn("uci set", self._log())

    def test_unexpected_package_autoload_of_active_module_stops_before_nas_config(self) -> None:
        env = self._env(FIXTURE_AUTOLOAD_ON_ADD="1", FIXTURE_REQUIRE_STAGED="1")
        # Invoke the actual installer with the same isolated fixture environment.
        result = subprocess.run([SHELL, str(self.dist / "install.sh")], cwd=self.dist, env=env, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("REBOOT_REQUIRED", result.stdout)
        self.assertIn("apk add", self._log())
        self.assertNotIn("uci set nas_disks.smb", self._log())
        self.assertFalse((self.root / "etc/config/nas_disks").exists())

    def test_unknown_smb_preflight_state_fails_before_any_writes(self) -> None:
        (self.root / "etc/ksmbd/ksmbdpwd.db").write_text("unknown fixture account\n")
        before = (self.root / "etc/ksmbd/ksmbdpwd.db").read_bytes()
        result = self._run()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("apk add", self._log())
        self.assertNotIn("uci set", self._log())
        self.assertEqual((self.root / "etc/ksmbd/ksmbdpwd.db").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
