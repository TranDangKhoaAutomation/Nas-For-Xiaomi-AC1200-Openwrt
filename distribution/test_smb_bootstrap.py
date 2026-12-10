"""Host fixture tests for the fresh-only SMB backend bootstrap policy."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "distribution" / "smb-bootstrap.sh"
USERS_SMB = REPO / "router" / "luci-disk-manager" / "nas-smb-userspace.sh"
BASH = Path(r"C:\Program Files\Git\bin\bash.exe")


class SmbBootstrapTests(unittest.TestCase):
    def setUp(self) -> None:
        if not BASH.is_file():
            self.skipTest("Git Bash is required to run the POSIX helper fixtures")
        self.temp = tempfile.TemporaryDirectory(prefix="mynas-smb-bootstrap-")
        self.root = Path(self.temp.name)
        for path in ("etc/config", "etc/ksmbd", "etc/samba", "sys/module", "proc/net", "root", "tmp", "etc/rc.d"):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        (self.root / "etc/group").write_text("root:x:0:\n", encoding="utf-8")
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\n", encoding="utf-8"
        )
        (self.root / "etc/shadow").write_text("root:*:0:0:99999:7:::\n", encoding="utf-8")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "uci-state"
        self.state.write_text("", encoding="utf-8")
        self._write_exe(
            "uci",
            """#!/bin/sh
if [ \"$1\" = -q ]; then shift; fi
config= save=
while [ $# -gt 0 ]; do
  case \"$1\" in
    -c) config=$2; shift 2 ;;
    -t) save=$2; shift 2 ;;
    *) break ;;
  esac
done
cmd=$1; shift || true
case \"$cmd\" in
  get)
    key=$1
    [ -r \"$NAS_SMB_TEST_UCI\" ] || exit 1
    awk -F= -v key=\"$key\" '$1==key {sub(/^[^=]*=/, \"\"); print; found=1} END {if (!found) exit 1}' \"$NAS_SMB_TEST_UCI\"
    ;;
  show)
    case \"$1\" in
      ksmbd) [ -r \"$NAS_SMB_TEST_SHOW\" ] && cat \"$NAS_SMB_TEST_SHOW\" ;;
      samba4) [ -r \"$NAS_SMB_TEST_SAMBA_SHOW\" ] && cat \"$NAS_SMB_TEST_SAMBA_SHOW\" ;;
    esac
    ;;
  changes)
    [ ! -e \"$NAS_SMB_TEST_PENDING_CHANGES\" ] || cat \"$NAS_SMB_TEST_PENDING_CHANGES\"
    ;;
  set)
    pkg=${1%%.*}
    [ -f \"$config/$pkg\" ] || { echo 'Entry not found' >&2; exit 1; }
    printf '%s\\n' \"$1\" >> \"$save/$pkg\"
    printf '%s\\n' \"$1\" >> \"$NAS_SMB_TEST_WRITES\"
    ;;
  commit)
    [ \"${NAS_SMB_UCI_FAIL_COMMIT:-0}\" = 0 ] || exit 1
    cat \"$save/$1\" >> \"$config/$1\"
    ;;
  *) exit 2 ;;
esac
""",
        )
        self._write_exe(
            "groupadd",
            """#!/bin/sh
printf '%s\\n' \"$*\" >> \"$NAS_SMB_TEST_GROUPADD\"
printf 'khoanas_data:x:1000:\\n' >> \"$NAS_SMB_TEST_ROOT/etc/group\"
""",
        )
        self._write_exe(
            "useradd",
            """#!/bin/sh
printf '%s\\n' \"$*\" >> \"$NAS_SMB_TEST_USERADD\"
printf 'mynas_data:x:1000:1000:My Nas data owner:/var/empty:/bin/false\\n' >> \"$NAS_SMB_TEST_ROOT/etc/passwd\"
printf 'mynas_data:*:0:0:99999:7:::\\n' >> \"$NAS_SMB_TEST_ROOT/etc/shadow\"
""",
        )
        self._write_exe(
            "pidof",
            """#!/bin/sh
case \"$1\" in
  ksmbd.mountd) [ -e \"$NAS_SMB_TEST_ROOT/proc/ksmbd.mountd\" ] ;;
  smbd) [ -e \"$NAS_SMB_TEST_ROOT/proc/smbd\" ] ;;
  *) exit 1 ;;
esac
""",
        )
        self._write_exe(
            "ls",
            """#!/bin/sh
case \"$1:$2\" in
  -idn:*) echo '123 -rw------- 1 0 0 0 Jan 1 00:00 fixture' ;;
  -ldn:*) echo 'drwx------ 2 0 0 0 Jan 1 00:00 fixture' ;;
  -ln:*) echo '-rw------- 1 0 0 0 Jan 1 00:00 fixture' ;;
  *) exit 2 ;;
esac
""",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_exe(self, name: str, content: str) -> None:
        path = self.bin / name
        path.write_text(content, encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def _uci(self, content: str) -> None:
        self.state.write_text(content, encoding="utf-8")

    def _nas_config(self, present: bool = True) -> None:
        path = self.root / "etc/config/nas_disks"
        if present:
            path.write_text("config service 'smb'\n", encoding="utf-8")
        else:
            path.unlink(missing_ok=True)

    def _run(self, command: str, extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        root_posix = "/" + self.root.drive[0].lower() + self.root.as_posix()[2:]
        env = os.environ.copy()
        env.update(
            {
                "NAS_SMB_BOOTSTRAP_ROOT": root_posix,
                "NAS_SMB_TEST_ROOT": root_posix,
                "NAS_SMB_TEST_UCI": root_posix + "/uci-state",
                "NAS_SMB_TEST_CONFIG": root_posix + "/etc/config",
                "NAS_SMB_TEST_SAVE": root_posix + "/uci-save",
                "NAS_SMB_TEST_PENDING_CHANGES": root_posix + "/pending-changes",
                "NAS_SMB_TEST_SHOW": root_posix + "/uci-show",
                "NAS_SMB_TEST_SAMBA_SHOW": root_posix + "/uci-samba-show",
                "NAS_SMB_TEST_WRITES": root_posix + "/uci-writes",
                "NAS_SMB_TEST_GROUPADD": root_posix + "/groupadd.log",
                "NAS_SMB_TEST_USERADD": root_posix + "/useradd.log",
                "NAS_SMB_LS_BIN": root_posix + "/bin/ls",
                "PATH": root_posix + "/bin:" + env.get("PATH", ""),
            }
        )
        if extra:
            env.update(extra)
        if not (self.root / "uci-show").exists():
            (self.root / "uci-show").write_text("", encoding="utf-8")
        if not (self.root / "uci-samba-show").exists():
            (self.root / "uci-samba-show").write_text("", encoding="utf-8")
        result = subprocess.run(
            [str(BASH), str(SCRIPT), command],
            cwd=str(REPO),
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
        )
        return result

    def test_pristine_plan_is_read_only_and_selects_samba(self) -> None:
        self._nas_config(False)
        result = self._run("plan")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "fresh-samba"))
        self.assertFalse((self.root / "uci-writes").exists())
        self.assertEqual((self.root / "etc/passwd").read_text(), "root:x:0:0:root:/root:/bin/ash\n")

    def test_existing_config_preserves_explicit_and_unset_backend(self) -> None:
        for value, expected in (("ksmbd", "configured-ksmbd"), ("samba4", "configured-samba"), (None, "legacy-ksmbd")):
            with self.subTest(value=value):
                self._nas_config(True)
                self._uci("" if value is None else f"nas_disks.smb.backend={value}\n")
                result = self._run("plan")
                self.assertEqual((result.returncode, result.stdout.strip()), (0, expected))

    def test_unknown_existing_backend_is_rejected(self) -> None:
        self._nas_config(True)
        self._uci("nas_disks.smb.backend=unexpected\n")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown configured SMB backend", result.stderr)

    def test_broken_symlink_or_directory_nas_config_is_rejected(self) -> None:
        cfg = self.root / "etc/config/nas_disks"
        try:
            cfg.symlink_to(self.root / "missing-target")
        except OSError as exc:
            self.skipTest(f"symlinks unavailable for fixture: {exc}")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nas_disks config is a symlink", result.stderr)
        cfg.unlink()
        cfg.mkdir()
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a regular file", result.stderr)

    def test_missing_config_with_staged_uci_changes_is_rejected(self) -> None:
        self._nas_config(False)
        (self.root / "pending-changes").write_text("nas_disks.smb.backend=samba4\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("staged nas_disks UCI changes", result.stderr)

    def test_unconfigured_existing_accounts_or_enabled_shares_refuse_migration(self) -> None:
        self._nas_config(False)
        db = self.root / "etc/ksmbd/ksmbdpwd.db"
        db.write_text("media:synthetichash\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("refusing automatic migration", result.stderr)
        db.unlink()
        (self.root / "uci-show").write_text("ksmbd.media=share\n", encoding="utf-8")
        # The test UCI stub returns enabled=yes for this share.
        self._uci("ksmbd.media.enabled=yes\n")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("refusing automatic migration", result.stderr)

    def test_unconfigured_existing_samba_process_share_and_database_refuse_migration(self) -> None:
        self._nas_config(False)
        (self.root / "proc/smbd").write_text("active", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("pre-existing SMB", result.stderr)
        (self.root / "proc/smbd").unlink()

        (self.root / "uci-samba-show").write_text("samba4.media=sambashare\n", encoding="utf-8")
        self._uci("samba4.media.enabled=yes\n")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("pre-existing SMB", result.stderr)
        (self.root / "uci-show").write_text("", encoding="utf-8")
        self._uci("")

        private = self.root / "etc/samba/private"
        private.mkdir(exist_ok=True)
        (private / "passdb.tdb").write_bytes(b"synthetic-account")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("pre-existing SMB", result.stderr)

    def test_custom_samba_config_only_rejects_share_sections(self) -> None:
        self._nas_config(False)
        config = self.root / "etc/samba/smb.conf"
        config.write_text("[global]\nworkgroup = HOME\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "fresh-samba"))
        config.write_text("[global]\nworkgroup = HOME\n[media]\npath = /mnt/media\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("pre-existing SMB", result.stderr)

    def test_unidentified_port_445_listener_refuses_fresh_classification(self) -> None:
        self._nas_config(False)
        (self.root / "proc/net/tcp").write_text(
            "  sl local_address rem_address   st\n"
            "   0: 00000000:01BD 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 0\n",
            encoding="utf-8",
        )
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("port 445", result.stderr)

    def test_active_kernel_smb_is_a_nonmutating_reboot_stage(self) -> None:
        self._nas_config(False)
        (self.root / "sys/module/ksmbd").mkdir()
        (self.root / "proc/net/tcp").write_text(
            "  sl local_address rem_address   st\n"
            "   0: 00000000:01BD 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 0\n",
            encoding="utf-8",
        )
        result = self._run("plan")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout.strip(), "fresh-samba")
        self.assertIn("STAGE_REBOOT", result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())
        self.assertFalse((self.root / "etc/config/nas_disks").exists())

    def test_active_kernel_smb_daemon_is_a_nonmutating_reboot_stage(self) -> None:
        self._nas_config(False)
        (self.root / "proc/ksmbd.mountd").write_text("active", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 3)
        self.assertIn("STAGE_REBOOT", result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())

    def test_fresh_apply_creates_only_locked_data_owner_and_profile(self) -> None:
        self._nas_config(False)
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = (self.root / "useradd.log").read_text()
        self.assertIn("-u 1000 -g 1000", args)
        self.assertIn("-s /bin/false -p *", args)
        self.assertIn("mynas_data", args)
        writes = (self.root / "uci-writes").read_text()
        self.assertIn("nas_disks.smb.backend=samba4", writes)
        self.assertIn("nas_disks.smb.data_user=mynas_data", writes)
        self.assertIn("nas_disks.smb.crypto_profile=software-aes", writes)
        self.assertNotIn("nas_disks.smb.user=", writes)
        db = self.root / "etc/ksmbd/ksmbdpwd.db"
        self.assertTrue(db.is_file())
        self.assertFalse(db.is_symlink())
        self.assertEqual(db.read_bytes(), b"")

    def test_fresh_apply_rolls_back_only_new_config_when_isolated_uci_fails(self) -> None:
        self._nas_config(False)
        result = self._run("apply-fresh", {"NAS_SMB_UCI_FAIL_COMMIT": "1"})
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "etc/config/nas_disks").exists())
        self.assertIn("isolated UCI update failed", result.stderr)
        self.assertFalse(list((self.root / "tmp").glob("mynas-smb-uci.*")))

    def test_apply_refuses_nonempty_or_symlink_account_database(self) -> None:
        self._nas_config(False)
        db = self.root / "etc/ksmbd/ksmbdpwd.db"
        db.write_text("unknown:old-account\n", encoding="utf-8")
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "useradd.log").exists())
        db.unlink()
        outside = self.root / "outside-db"
        outside.write_text("", encoding="utf-8")
        try:
            db.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"symlinks unavailable for fixture: {exc}")
        plan = self._run("plan")
        self.assertEqual(plan.returncode, 2)
        self.assertIn("pre-existing SMB", plan.stderr)
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "useradd.log").exists())

    def test_stage_boot_removes_only_owned_link_without_stopping_service(self) -> None:
        (self.root / "sys/module/ksmbd").mkdir()
        link = self.root / "etc/rc.d/S50ksmbd"
        try:
            link.symlink_to("../init.d/ksmbd")
        except OSError as exc:
            self.skipTest(f"symlinks unavailable for fixture: {exc}")
        result = self._run("stage-boot")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertFalse(link.exists())
        self.assertIn("STAGE_REBOOT_READY", result.stdout)
        backups = list((self.root / "root").glob("mynas-smb-bootstrap-*"))
        self.assertEqual(len(backups), 1)
        manifest = (backups[0] / "rc-links.tsv").read_text()
        self.assertIn("S50ksmbd", manifest)
        self.assertIn("../init.d/ksmbd", manifest)
        self.assertTrue((self.root / "sys/module/ksmbd").is_dir())

    def test_stage_boot_cleans_fresh_inactive_link_before_crypto_reboot(self) -> None:
        link = self.root / "etc/rc.d/S50ksmbd"
        try:
            link.symlink_to("../init.d/ksmbd")
        except OSError as exc:
            self.skipTest(f"symlinks unavailable for fixture: {exc}")
        result = self._run("stage-boot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(link.exists())
        self.assertIn("STAGE_REBOOT_READY", result.stdout)
        backups = list((self.root / "root").glob("mynas-smb-bootstrap-*"))
        self.assertEqual(len(backups), 1)
        self.assertIn("S50ksmbd", (backups[0] / "rc-links.tsv").read_text())
        self.assertFalse((self.root / "sys/module/ksmbd").exists())

    def test_fresh_apply_refuses_uid_and_name_conflicts_without_writes(self) -> None:
        self._nas_config(False)
        (self.root / "etc/group").write_text("root:x:0:\nother:x:1000:\n", encoding="utf-8")
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrelated account or group", result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())
        self.assertFalse((self.root / "useradd.log").exists())

    def test_existing_named_owner_with_conflicting_identity_is_never_reused(self) -> None:
        self._nas_config(False)
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:x:1000:1000:existing:/home/x:/bin/false\n",
            encoding="utf-8",
        )
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unexpected identity attributes", result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:x:1001:1000:existing:/var/empty:/bin/false\n",
            encoding="utf-8",
        )
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unexpected identity attributes", result.stderr)

    def test_exact_owner_with_unlocked_shadow_entry_is_rejected_preflight(self) -> None:
        self._nas_config(False)
        (self.root / "etc/group").write_text("root:x:0:\nkhoanas_data:x:1000:\n", encoding="utf-8")
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:x:1000:1000:My Nas data owner:/var/empty:/bin/false\n",
            encoding="utf-8",
        )
        (self.root / "etc/shadow").write_text("root:*:0:0:99999:7:::\nmynas_data:valid-hash:0:0:99999:7:::\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not known to be locked", result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())
        (self.root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/ash\n", encoding="utf-8")
        (self.root / "etc/shadow").write_text("root:*:0:0:99999:7:::\nmynas_data:*:0:0:99999:7:::\n", encoding="utf-8")
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("shadow entry without a passwd identity", result.stderr)

    def test_owner_without_shadow_must_have_locked_passwd_marker(self) -> None:
        self._nas_config(False)
        (self.root / "etc/group").write_text("root:x:0:\nkhoanas_data:x:1000:\n", encoding="utf-8")
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:x:1000:1000:My Nas data owner:/var/empty:/bin/false\n",
            encoding="utf-8",
        )
        (self.root / "etc/shadow").unlink()
        result = self._run("plan")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot prove existing mynas_data is locked", result.stderr)
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:*:1000:1000:My Nas data owner:/var/empty:/bin/false\n",
            encoding="utf-8",
        )
        result = self._run("plan")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "fresh-samba"))

    def test_exact_partial_owner_is_resumed_without_recreating_identity(self) -> None:
        self._nas_config(False)
        (self.root / "etc/group").write_text("root:x:0:\nkhoanas_data:x:1000:\n", encoding="utf-8")
        (self.root / "etc/passwd").write_text(
            "root:x:0:0:root:/root:/bin/ash\nmynas_data:x:1000:1000:My Nas data owner:/var/empty:/bin/false\n",
            encoding="utf-8",
        )
        (self.root / "etc/shadow").write_text("root:*:0:0:99999:7:::\nmynas_data:*:0:0:99999:7:::\n", encoding="utf-8")
        result = self._run("apply-fresh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "useradd.log").exists())
        self.assertIn("nas_disks.smb.setup_pending=1", (self.root / "uci-writes").read_text())

    def test_fresh_pending_service_stays_empty_until_share_and_account_exist(self) -> None:
        self._uci("nas_disks.smb.setup_pending=1\nnas_disks.smb.data_user=mynas_data\n")
        account_db = self.root / "empty-accounts"
        account_db.write_text("", encoding="utf-8")
        root_posix = "/" + self.root.drive[0].lower() + self.root.as_posix()[2:]
        env = os.environ.copy()
        env.update(
            {
                "NAS_SMB_PASSWORD_DB": root_posix + "/empty-accounts",
                "PATH": root_posix + "/bin:" + env.get("PATH", ""),
                "NAS_SMB_TEST_UCI": root_posix + "/uci-state",
            }
        )
        source_and_call = (
            "source \"$NAS_SMB_USERS_SCRIPT\"; "
            "config_load(){ :; }; config_foreach(){ :; }; config_get(){ :; }; "
            "nas_smb_start_userspace"
        )
        env["NAS_SMB_USERS_SCRIPT"] = str(USERS_SMB).replace("\\", "/")
        result = subprocess.run(
            [str(BASH), "-c", source_and_call],
            cwd=str(REPO),
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "uci-writes").exists())

    def test_pending_readiness_accepts_share_then_account_without_existing_users(self) -> None:
        self._uci("nas_disks.smb.setup_pending=1\nnas_disks.smb.data_user=mynas_data\n")
        account_db = self.root / "accounts"
        account_db.write_text("", encoding="utf-8")
        root_posix = "/" + self.root.drive[0].lower() + self.root.as_posix()[2:]
        env = os.environ.copy()
        env.update(
            {
                "NAS_SMB_PASSWORD_DB": root_posix + "/accounts",
                "NAS_SMB_TEST_UCI": root_posix + "/uci-state",
                "NAS_SMB_TEST_SHARE": root_posix + "/share-configured",
                "PATH": root_posix + "/bin:" + env.get("PATH", ""),
            }
        )
        env["NAS_SMB_USERS_SCRIPT"] = str(USERS_SMB).replace("\\", "/")
        source_and_probe = (
            "source \"$NAS_SMB_USERS_SCRIPT\"; config_load(){ :; }; "
            "config_get(){ eval \"$1=1\"; }; "
            "config_foreach(){ [ -e \"$NAS_SMB_TEST_SHARE\" ] && \"$1\" unassigned_private_share; }; "
            "nas_smb_setup_ready"
        )
        no_share = subprocess.run(
            [str(BASH), "-c", source_and_probe], cwd=str(REPO), env=env,
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(no_share.returncode, 1)
        (self.root / "share-configured").write_text("private share with empty users ACL", encoding="utf-8")
        has_share = subprocess.run(
            [str(BASH), "-c", source_and_probe], cwd=str(REPO), env=env,
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(has_share.returncode, 1)
        account_db.write_text("first_user:synthetic_nt_hash\n", encoding="utf-8")
        ready = subprocess.run(
            [str(BASH), "-c", source_and_probe], cwd=str(REPO), env=env,
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(ready.returncode, 0, ready.stderr)


if __name__ == "__main__":
    unittest.main()
