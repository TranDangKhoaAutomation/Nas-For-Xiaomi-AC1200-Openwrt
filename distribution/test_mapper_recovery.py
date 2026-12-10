"""Exercise the actual POSIX manager functions without real mounts or keys."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent
MANAGER = ROOT / 'router/luci-disk-manager/nas-disks-manager'

HEADER = r'''
test_root="$(mktemp -d /tmp/khoanas-dm-test.XXXXXX)" || exit 1
cleanup() { case "$test_root" in /tmp/khoanas-dm-test.*) rm -rf -- "$test_root";; esac; }
trap cleanup EXIT HUP INT TERM
mkdir -p "$test_root/state" "$test_root/keys" "$test_root/mount" "$test_root/sys/module"
printf fixture > "$test_root/keys/v_fixture"
STATE="$test_root/state"
BASE="$test_root/keys"
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
'''


def programs():
    text = MANAGER.read_text(encoding='utf-8')
    functions = text[text.index('source_signature()'):text.index('unmount_volume()')]
    # The real service is never invoked by these tests.
    flow_functions = functions.replace('/etc/init.d/ksmbd', 'fixture_service')
    flow_functions = flow_functions.replace('/sys/module/crypto_hw_eip93', '$test_root/sys/module/crypto_hw_eip93')
    flow = HEADER + flow_functions + r'''
load_volume() { id=v_fixture; uuid=fixture; mapper=nasd_v_fixture; kind=BitLocker;
    target="$test_root/mount"; key="$BASE/$id"; ro=0; }
source_device() { src=/dev/test-source; [ "$valid_source" = 1 ]; }
source_signature() { printf '8:19:44\n'; }
mapper_matches_source() { [ "$matching" = 1 ]; }
is_mounted() { [ "$mounted" = 1 ]; }
mount_source() { printf '%s\n' "$current_source"; }
dmsetup() { printf 'zero v1.0.0\n'; }
cryptsetup() {
    case "$1" in
        status) [ "$active" = 1 ]; return $?;;
        close) [ "$mounted" = 0 ] || fail 'close before unmount'; events="$events close"; active=0;;
        open) events="$events open"; active=1; matching=1; open_ro=0;
            case " $* " in *' --readonly '*) open_ro=1;; esac;;
        *) fail 'unexpected cryptsetup command';;
    esac
}
umount() {
    [ "$#" = 1 ] && [ "$1" = "$target" ] || fail 'forced/foreign unmount';
    events="$events umount"
    [ "$busy" = 0 ] || return 1
    mounted=0
}
mount() { events="$events mount"; mounted=1; current_source="/dev/mapper/$mapper"; mount_ro=0;
    case " $* " in *' ro,'*) mount_ro=1;; esac; }
blkid() { printf 'ntfs\n'; }
awk() { if [ "$mount_ro" = 1 ]; then printf 'ro\n'; else printf 'rw\n'; fi; }
config_load() { :; }
config_foreach() { :; }
uci() {
    if [ "$1" = -q ] && [ "$2" = get ] && [ "$3" = nas_disks.smb.crypto_profile ]; then
        printf '%s\n' "$crypto_profile"
    fi
}
logger() { :; }
fixture_service() { fail 'unnecessary service restart'; }
reset_case() { active=1; matching=1; mounted=1; busy=0; valid_source=1;
    events=; open_ro=0; mount_ro=0; current_source=/dev/mapper/nasd_v_fixture; crypto_profile=; }

reset_case
mount_volume v_fixture || fail healthy
[ -z "$events" ] || fail 'healthy map was changed'

reset_case; matching=0
mount_volume v_fixture || fail stale
[ "$events" = ' umount close open mount' ] || fail 'stale recovery order'
[ "$open_ro" = 1 ] && [ "$mount_ro" = 1 ] || fail 'recovery must be read-only'
mount_volume v_fixture || fail repeat
[ "$events" = ' umount close open mount' ] || fail 'recovery is not idempotent'

reset_case; matching=0; current_source=/dev/foreign
if mount_volume v_fixture; then fail foreign; fi
[ -z "$events" ] && [ "$active" = 1 ] || fail 'foreign mount touched'

reset_case; matching=0; busy=1
if mount_volume v_fixture; then fail busy; fi
[ "$events" = ' umount' ] && [ "$active" = 1 ] || fail 'busy map closed'

reset_case; matching=0; valid_source=0
if mount_volume v_fixture; then fail uuid; fi
[ -z "$events" ] || fail 'wrong/missing UUID touched'

reset_case; matching=0; mounted=0
mount_volume v_fixture || fail 'unmounted stale'
[ "$events" = ' close open mount' ] && [ "$open_ro" = 1 ] || fail 'unmounted stale recovery'

reset_case; active=0; mounted=0
mount_volume v_fixture || fail 'new configured map'
[ "$open_ro" = 0 ] && [ "$mount_ro" = 0 ] || fail 'ordinary requested write mode changed'
reset_case; active=0; mounted=0; crypto_profile=; mkdir -p "$test_root/sys/module/crypto_hw_eip93"
mount_volume v_fixture || fail 'unset profile must preserve old behavior'
[ "$events" = ' open mount' ] || fail 'unset profile blocked new map'
reset_case; active=0; mounted=0; crypto_profile=software-aes
mkdir -p "$test_root/sys/module/crypto_hw_eip93"
if mount_volume v_fixture; then fail 'software-AES profile allowed EIP93 open'; else rc=$?; fi
[ "$rc" = 4 ] && [ -z "$events" ] || fail 'blocked open touched crypto or mount'
reset_case; active=1; mounted=1; crypto_profile=software-aes
mkdir -p "$test_root/sys/module/crypto_hw_eip93"
mount_volume v_fixture || fail 'healthy existing mapper should remain usable'
[ -z "$events" ] && [ "$active" = 1 ] || fail 'existing mapper was cycled'
reset_case; active=1; matching=0; mounted=0; crypto_profile=software-aes
mkdir -p "$test_root/sys/module/crypto_hw_eip93"
if mount_volume v_fixture; then fail 'stale map was cycled under active EIP93'; else rc=$?; fi
[ "$rc" = 4 ] && [ -z "$events" ] && [ "$active" = 1 ] || fail 'stale mapper was closed before reboot'
printf 'PASS manager flow: healthy, stale, idempotent, foreign, busy, UUID, unopened, configured mode\n'
'''
    helpers = text[text.index('source_signature()'):text.index('refresh_shares()')]
    helpers = helpers.replace('/sys/class/block', '$test_root/sys/class/block')
    helpers = helpers.replace('/dev/mapper/', '$test_root/dev/mapper/')
    dependencies = HEADER + helpers + r'''
mkdir -p "$test_root/dev/mapper" "$test_root/sys/class/block/dm-0/slaves" "$test_root/sys/class/block/dm-0/dm" "$test_root/sys/class/block/sdb3"
: > "$test_root/dev/sdb3"; : > "$test_root/dev/dm-0"
ln -s ../dm-0 "$test_root/dev/mapper/nasd_v_fixture"
src="$test_root/dev/sdb3"; mapper=nasd_v_fixture; id=v_fixture
printf '%s\n' "$mapper" > "$test_root/sys/class/block/dm-0/dm/name"
printf '8:19\n' > "$test_root/sys/class/block/sdb3/dev"
printf '44\n' > "$test_root/sys/class/block/sdb3/diskseq"
ln -s ../../sda3 "$test_root/sys/class/block/dm-0/slaves/sda3"
if mapper_matches_source; then fail 'dangling old USB accepted'; fi
rm "$test_root/sys/class/block/dm-0/slaves/sda3"
ln -s ../../sdb3 "$test_root/sys/class/block/dm-0/slaves/sdb3"
mapper_matches_source || fail 'current USB rejected'
rm "$test_root/dev/mapper/nasd_v_fixture"
: > "$test_root/dev/mapper/nasd_v_fixture"
mapper_matches_source || fail 'OpenWrt direct mapper node rejected'
record_source || fail record
printf '45\n' > "$test_root/sys/class/block/sdb3/diskseq"
if mapper_matches_source; then fail 'reused device number with new diskseq accepted'; fi
printf '44\n' > "$test_root/sys/class/block/sdb3/diskseq"
mkdir -p "$test_root/sys/class/block/sda3"
printf '8:3\n' > "$test_root/sys/class/block/sda3/dev"
ln -s ../../sda3 "$test_root/sys/class/block/dm-0/slaves/sda3"
if mapper_matches_source; then fail 'foreign dependency accepted'; fi
printf 'PASS dependencies: stale link, current device, diskseq reuse, foreign device\n'
'''
    auto = text[text.index('auto_volume()'):text.index('stop_volume()')]
    auto = auto.replace('/usr/sbin/nas-disks-manager', 'fixture_manager')
    reconcile = HEADER + auto + r'''
config_get() {
    case "$3" in enabled) eval "$1=1";; fstype) eval "$1=BitLocker";; path) eval "$1=/";; esac
}
fixture_manager() { printf '%s %s\n' "$1" "$2" >> "$test_root/calls"; }
auto_volume v_fixture
[ "$(cat "$test_root/calls")" = 'mount v_fixture' ] || fail 'mounted volume skipped health check'
printf 'PASS reconcile checks mounted volumes\n'
'''
    return {'flow': flow, 'dependencies': dependencies, 'reconcile': reconcile}


@unittest.skipUnless(shutil.which('sh'), 'POSIX shell required; scripts also run on the real OpenWrt ash')
class MapperRecoveryTest(unittest.TestCase):
    def run_program(self, name):
        result = subprocess.run(['sh'], input=programs()[name], text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_flow(self):
        self.run_program('flow')

    def test_dependencies(self):
        self.run_program('dependencies')

    def test_reconcile(self):
        self.run_program('reconcile')

    def test_job_checks_crypto_profile_before_passphrase_open(self):
        job = (ROOT / 'router/luci-disk-manager/nas-disks-job').read_text(encoding='utf-8')
        self.assertLess(job.index('nas-disks-manager crypto-check'), job.index('cryptsetup open --batch-mode --test-passphrase'))
        self.assertIn('fail crypto_profile_requires_reboot', job)

    def test_syntax(self):
        subprocess.run(['sh', '-n', str(MANAGER)], check=True, capture_output=True)
        subprocess.run(['sh', '-n', str(ROOT / 'router/luci-disk-manager/nas-disks-job')], check=True, capture_output=True)


if __name__ == '__main__':
    unittest.main()
