"""Exercise shutdown/start ordering using the real functions and mocked I/O."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent
MANAGER = ROOT / 'router/luci-disk-manager/nas-disks-manager'
INIT = ROOT / 'router/luci-disk-manager/nas-disks.init'
HEADER = r'''
test_root="$(mktemp -d /tmp/mynas-shutdown-test.XXXXXX)" || exit 1
cleanup() { case "$test_root" in /tmp/mynas-shutdown-test.*) rm -rf -- "$test_root";; esac; }
trap cleanup EXIT HUP INT TERM
STATE="$test_root/state"; BASE="$test_root/keys"
mkdir -p "$STATE" "$BASE"
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
logger() { :; }
config_load() { :; }
config_foreach() { "$1" v_fixture; }
'''


def programs():
    text = MANAGER.read_text(encoding='utf-8')
    functions = text[text.index('load_volume()'):text.index('case "${1:-}" in')]
    functions = functions.replace('/usr/sbin/nas-disks-manager', 'fixture_manager')
    common = HEADER + functions
    inhibited = common + r'''
fixture_manager() {
    [ -e "$STATE/stopping" ] || fail 'unmount began without inhibiting cron'
    [ "$1" = unmount ] && [ "$2" = v_fixture ] || fail 'unexpected operation'
}
stop_all || fail 'stop-all failed'
[ -e "$STATE/stopping" ] || fail 'stop did not retain inhibition'
load_volume() { fail 'mount attempted after stopping'; }
if mount_volume v_fixture; then fail 'direct mount accepted while stopping'; fi
auto_volume v_fixture || fail 'cron should skip stopped storage'
config_foreach() { fail 'reconcile ran during shutdown'; }
'''
    dispatch = text[text.index('case "${1:-}" in'):].replace('/usr/sbin/nas-disks-manager', 'fixture_manager')
    inhibited += 'set -- reconcile\n' + dispatch + "\nprintf 'PASS shutdown inhibits direct mounts, cron and hotplug reconciliation\\n'\n"
    waiting = common + r'''
tries=0; sleeps=0
fixture_manager() {
    [ -e "$STATE/stopping" ] || fail 'missing shutdown inhibition'
    [ "$1" = unmount ] || fail 'unexpected operation'
    tries=$((tries + 1))
    [ "$tries" -gt 2 ] || return 3
}
sleep() { sleeps=$((sleeps + 1)); }
stop_all || fail 'did not wait for an in-progress mount'
[ "$tries" = 3 ] && [ "$sleeps" = 2 ] || fail 'unexpected lock retry'
printf 'PASS shutdown waits for existing mount lock before unmounting\n'
'''
    busy = common + r'''
tries=0
fixture_manager() { tries=$((tries + 1)); return 1; }
sleep() { fail 'busy filesystem must not be repeatedly forced'; }
if stop_all; then fail 'busy unmount failure was hidden'; fi
[ "$tries" = 1 ] && [ -e "$STATE/stopping" ] || fail 'busy stop lost inhibition'
printf 'PASS busy filesystem stays inhibited and failure is reported\n'
'''
    bounded = common + r'''
tries=0; sleeps=0
fixture_manager() { tries=$((tries + 1)); return 3; }
sleep() { sleeps=$((sleeps + 1)); }
if stop_all; then fail 'permanent mount lock reported success'; fi
[ "$tries" = 16 ] && [ "$sleeps" = 15 ] || fail 'unbounded lock wait'
printf 'PASS shutdown lock wait is bounded without force unmount\n'
'''
    init = INIT.read_text(encoding='utf-8')
    start_function = init[init.index('start()'):init.index('stop()')]
    start_function = start_function.replace('/tmp/nas-disks/stopping', '$STATE/stopping')
    start_function = start_function.replace('/usr/sbin/nas-disks-manager', 'fixture_manager')
    start_function = start_function.replace('/usr/sbin/nas-disks-scan', 'fixture_scan')
    resumed = HEADER + start_function + r'''
: > "$STATE/stopping"
fixture_manager() {
    [ ! -e "$STATE/stopping" ] || fail 'start did not clear stop inhibition'
    [ "$1" = reconcile ] || fail 'start skipped reconcile'
    printf manager >> "$test_root/trace"
}
fixture_scan() { printf scan >> "$test_root/trace"; }
start; wait
[ "$(cat "$test_root/trace")" = managerscan ] || fail 'startup scan order'
printf 'PASS service start resumes reconciliation before scanning\n'
'''
    return dict(inhibited=inhibited, waiting=waiting, busy=busy, bounded=bounded, resumed=resumed)


@unittest.skipUnless(shutil.which('sh'), 'POSIX shell required; also run on OpenWrt ash')
class StorageShutdownTest(unittest.TestCase):
    def run_program(self, name):
        result = subprocess.run(['sh'], input=programs()[name], text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_inhibited(self): self.run_program('inhibited')
    def test_waiting(self): self.run_program('waiting')
    def test_busy(self): self.run_program('busy')
    def test_bounded(self): self.run_program('bounded')
    def test_resumed(self): self.run_program('resumed')


if __name__ == '__main__': unittest.main()
