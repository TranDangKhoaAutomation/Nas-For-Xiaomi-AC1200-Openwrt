"""Exercise recovery decisions, user stops and bounded retries without real SMB."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
GUARD = ROOT/'router/luci-disk-manager/nas-service-guard'
SHELL = shutil.which('bash') or ('C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else None)

HEADER = r'''
set -eu
NAS_SERVICE_GUARD_LIBRARY=1
NAS_GUARD_STATE=state
mkdir state
calls=0; enabled=1; status=dead; TEST_TIME=100; recover_on_wait=0
nas_guard_enabled() { [ "$enabled" = 1 ]; }
nas_guard_state() { printf '%s\n' "$status"; }
nas_guard_now() { printf '%s\n' "$TEST_TIME"; }
nas_guard_log() { :; }
nas_guard_wait() { [ "$recover_on_wait" != 1 ] || status=running; }
nas_guard_start() { calls=$((calls+1)); status=running; }
'''

@unittest.skipUnless(SHELL, 'bash unavailable')
class ServiceGuardTests(unittest.TestCase):
    def run_guard(self, body):
        with tempfile.TemporaryDirectory(prefix='.guard-fixture-',dir=HERE) as tmp:
            directory=Path(tmp).resolve()
            self.assertTrue(directory.is_relative_to(HERE.resolve()))
            (directory/'guard.sh').write_text(GUARD.read_text(encoding='utf-8'),newline='\n',encoding='utf-8')
            script='NAS_SERVICE_GUARD_LIBRARY=1\n. ./guard.sh\n'+HEADER+body
            (directory/'test.sh').write_text(script,newline='\n',encoding='utf-8')
            completed=subprocess.run([SHELL,'test.sh'],cwd=directory,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertEqual(completed.returncode,0,completed.stderr.decode('utf-8',errors='replace'))

    def test_no_restart_for_healthy_user_stopped_disabled_native_or_unknown(self):
        self.run_guard(r'''
for status in running absent managed unknown; do nas_guard_one ksmbd; done
status=dead; enabled=0; nas_guard_one ksmbd
[ "$calls" = 0 ] && [ ! -f state/ksmbd.state ]
''')

    def test_recheck_skips_transient_exit(self):
        self.run_guard(r'''
recover_on_wait=1
nas_guard_one ksmbd
[ "$calls" = 0 ] && [ ! -f state/ksmbd.state ]
''')

    def test_recovery_has_cooldown_and_three_attempt_hour_limit(self):
        self.run_guard(r'''
nas_guard_one ksmbd; [ "$calls" = 1 ]
status=dead; TEST_TIME=200; nas_guard_one ksmbd; [ "$calls" = 1 ]
status=dead; TEST_TIME=400; nas_guard_one ksmbd; [ "$calls" = 2 ]
status=dead; TEST_TIME=700; nas_guard_one ksmbd; [ "$calls" = 3 ]
status=dead; TEST_TIME=1000; nas_guard_one ksmbd; [ "$calls" = 3 ]
status=dead; TEST_TIME=4000; nas_guard_one ksmbd; [ "$calls" = 4 ]
''')

    def test_failed_start_consumes_attempt_and_invalid_state_fails_closed(self):
        self.run_guard(r'''
nas_guard_start() { calls=$((calls+1)); return 1; }
if nas_guard_one ksmbd; then exit 1; fi
[ "$calls" = 1 ]
TEST_TIME=150; nas_guard_one ksmbd; [ "$calls" = 1 ]
printf 'bad state\n' > state/ksmbd.state
TEST_TIME=500; if nas_guard_one ksmbd; then exit 1; fi
[ "$calls" = 1 ]
if nas_guard_one '../unexpected'; then exit 1; fi
''')

if __name__=='__main__': unittest.main()
