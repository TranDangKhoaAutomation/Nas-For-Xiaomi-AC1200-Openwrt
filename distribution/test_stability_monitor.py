"""Portable fixture checks for the read-only NAS stability observer."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "router/luci-disk-manager/tests/stability-monitor.sh"
SHELL = shutil.which("sh") or shutil.which("bash") or r"C:\Program Files\Git\bin\bash.exe"


class StabilityMonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="nas-monitor-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.write("boot", "01234567-89ab-cdef-0123-456789abcdef\n")
        self.write("uptime", "7200.00 1.00\n")
        self.write("modules", "ext4 1 0 - Live 0\n")
        self.write("logs", "normal boot completed\n")
        self.write("mounts", "/dev/sda1 /mnt/dangkhoa ext4 rw,relatime 0 0\n/dev/sdb1 /mnt/bitlocker ntfs3 rw,relatime 0 0\n")

    def write(self, name, value):
        path = self.root / name
        path.write_text(value, encoding="utf-8")
        return path

    def sample(self):
        env = os.environ.copy()
        env.update({
            "NAS_STABILITY_MONITOR_LIBRARY": "1",
            "NAS_MON_BOOT_ID": str(self.root / "boot"),
            "NAS_MON_UPTIME": str(self.root / "uptime"),
            "NAS_MON_MODULES": str(self.root / "modules"),
            "NAS_MON_LOG_FILE": str(self.root / "logs"),
            "NAS_MON_MOUNTS": str(self.root / "mounts"),
        })
        # Replace only external service probes; the observer's checks remain under test.
        code = '. "$1"; nas_monitor_service_state(){ echo "${FIX_SERVICE:-running}"; }; nas_monitor_guard_state(){ echo "${FIX_BINDING:-ready}"; }; nas_monitor_sample 01234567-89ab-cdef-0123-456789abcdef "/mnt/dangkhoa /mnt/bitlocker"'
        result = subprocess.run([SHELL, "-c", code, "fixture", str(MONITOR)], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip().split("\t")

    def test_healthy_snapshot(self):
        row = self.sample()
        self.assertEqual(row[2:6], ["running", "ready", "absent", "clear"])
        self.assertEqual(row[6], "OK")

    def test_forbidden_kernel_module(self):
        self.write("modules", "ksmbd 10 0 - Live 0\n")
        self.assertIn("FORBIDDEN_MODULES", self.sample()[6])

    def test_kernel_stall_log(self):
        self.write("logs", "rcu: INFO: rcu_sched detected stalls on CPUs/tasks\n")
        self.assertIn("KERNEL_KERNEL_ERROR", self.sample()[6])

    def test_storage_and_timer_error_log_variants(self):
        examples = (
            "usb 2-1: reset high-speed USB device number 3 using xhci-mtk",
            "rcu: rcu_preempt kthread starved for 12345 jiffies",
            "rcu: INFO: rcu_preempt kthread timer wakeup didn't happen for 2100 jiffies",
            "sd 0:0:0:0: [sda] Critical medium error, dev sda",
            "device offline error, dev sda",
            "ntfs3: failed to read boot sector, err -5",
        )
        for line in examples:
            with self.subTest(line=line):
                self.write("logs", line + "\n")
                self.assertIn("KERNEL_KERNEL_ERROR", self.sample()[6])

    def test_mount_read_only_and_missing(self):
        self.write("mounts", "/dev/sda1 /mnt/dangkhoa ext4 ro,relatime 0 0\n")
        reason = self.sample()[6]
        self.assertIn("MOUNT_mnt/dangkhoa_ro", reason)
        self.assertIn("MOUNT_mnt/bitlocker_missing", reason)

    def test_boot_and_service_and_binding_failures(self):
        env = os.environ.copy()
        env["FIX_SERVICE"] = "stopped"
        env["FIX_BINDING"] = "missing"
        # Reuse helper setup and run with probe overrides through subprocess environment.
        env.update({"NAS_STABILITY_MONITOR_LIBRARY": "1", "NAS_MON_BOOT_ID": str(self.root / "boot"),
                    "NAS_MON_UPTIME": str(self.root / "uptime"), "NAS_MON_MODULES": str(self.root / "modules"),
                    "NAS_MON_LOG_FILE": str(self.root / "logs"), "NAS_MON_MOUNTS": str(self.root / "mounts")})
        code = '. "$1"; nas_monitor_service_state(){ echo "$FIX_SERVICE"; }; nas_monitor_guard_state(){ echo "$FIX_BINDING"; }; nas_monitor_sample deadbeef-0000-0000-0000-000000000000 "/mnt/dangkhoa /mnt/bitlocker"'
        result = subprocess.run([SHELL, "-c", code, "fixture", str(MONITOR)], env=env, text=True, capture_output=True, check=True)
        reason = result.stdout.strip().split("\t")[6]
        for expected in ("BOOT_ID_MISMATCH", "SMB_stopped", "TS_BINDING_missing"):
            self.assertIn(expected, reason)

    def run_monitor(self, *, duration=4, interval=2, tick=2, boot=None, mounts=None, make_status_dir=False, set_clock=None):
        out = self.root / "output"
        out.mkdir()
        self.write("clock", "100\n")
        if boot is not None:
            self.write("boot", boot + "\n")
        if mounts is not None:
            self.write("mounts", mounts)
        env = os.environ.copy()
        env.update({
            "NAS_STABILITY_MONITOR_LIBRARY": "1",
            "NAS_MON_BOOT_ID": str(self.root / "boot"),
            "NAS_MON_MODULES": str(self.root / "modules"),
            "NAS_MON_LOG_FILE": str(self.root / "logs"),
            "NAS_MON_MOUNTS": str(self.root / "mounts"),
            "FIX_CLOCK": str(self.root / "clock"),
            "FIX_TICK": str(tick),
            "FIX_OUT": str(out),
        })
        code = r'''
. "$1"
nas_monitor_uptime(){ cat "$FIX_CLOCK"; }
nas_monitor_service_state(){ echo running; }
nas_monitor_guard_state(){ echo ready; }
sleep(){ if [ -n "$FIX_SET_CLOCK" ]; then echo "$FIX_SET_CLOCK" > "$FIX_CLOCK"; else n=$(cat "$FIX_CLOCK"); echo $((n+FIX_TICK)) > "$FIX_CLOCK"; fi; }
if [ "$FIX_STATUS_DIR" = 1 ]; then
  nas_monitor_sample(){ mkdir "$FIX_OUT/status.txt"; printf '%s\t01234567-89ab-cdef-0123-456789abcdef\trunning\tready\tabsent\tclear\tOK\n' "$(cat "$FIX_CLOCK")"; }
fi
nas_monitor_run "$FIX_DURATION" "$FIX_INTERVAL" "$FIX_OUT" 01234567-89ab-cdef-0123-456789abcdef "/mnt/dangkhoa /mnt/bitlocker"
'''
        env.update({"FIX_DURATION": str(duration), "FIX_INTERVAL": str(interval), "FIX_STATUS_DIR": "1" if make_status_dir else "0",
                    "FIX_SET_CLOCK": "" if set_clock is None else str(set_clock)})
        result = subprocess.run([SHELL, "-c", code, "fixture", str(MONITOR)], env=env, text=True, capture_output=True)
        status_path = out / "status.txt"
        status = {}
        if status_path.is_file():
            status = dict(line.split("=", 1) for line in status_path.read_text(encoding="utf-8").splitlines())
        return result, status

    def test_run_loop_passes_after_requested_duration(self):
        result, status = self.run_monitor()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(status["status"], "PASS")
        self.assertEqual(status["reason"], "COMPLETE")
        self.assertEqual(status["observed_seconds"], "4")
        self.assertEqual(status["max_sample_gap_seconds"], "2")
        self.assertEqual(len((self.root / "output/samples.tsv").read_text().splitlines()), 4)

    def test_run_loop_fails_on_boot_change(self):
        result, status = self.run_monitor(boot="deadbeef-0000-0000-0000-000000000000")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(status["status"], "FAIL")
        self.assertIn("BOOT_ID_MISMATCH", status["reason"])

    def test_run_loop_fails_on_read_only_mount(self):
        result, status = self.run_monitor(mounts="/dev/sda1 /mnt/dangkhoa ext4 ro,relatime 0 0\n/dev/sdb1 /mnt/bitlocker ntfs3 rw 0 0\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MOUNT_mnt/dangkhoa_ro", status["reason"])

    def test_run_loop_fails_when_sample_gap_exceeds_interval_plus_120(self):
        result, status = self.run_monitor(duration=1000, interval=3, tick=124)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(status["reason"], "SAMPLE_GAP_EXCEEDED")
        self.assertEqual(status["max_sample_gap_seconds"], "124")

    def test_run_loop_fails_on_uptime_reversal(self):
        result, status = self.run_monitor(duration=50, set_clock=99)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(status["reason"], "UPTIME_REVERSED")

    def test_run_loop_reports_status_write_failure(self):
        result, _ = self.run_monitor(duration=1, make_status_dir=True)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
