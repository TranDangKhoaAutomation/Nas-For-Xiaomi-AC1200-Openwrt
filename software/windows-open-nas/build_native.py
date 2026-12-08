"""Build the private Windows engine and collect its upstream license notices."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def build_engine(destination, notices, go=None):
    go = str(go or shutil.which('go') or '')
    if not go:
        raise RuntimeError('Install the pinned Go toolchain, or pass --go <go.exe>.')
    source = Path(__file__).resolve().parents[1] / 'android' / 'native'
    environment = dict(os.environ, GOOS='windows', GOARCH='amd64', CGO_ENABLED='0', GOTOOLCHAIN='local')
    def output(*arguments):
        return subprocess.check_output([go, *arguments], cwd=source, env=environment,
                                       text=True, encoding='utf-8')
    expected = next(line.split()[1] for line in (source/'go.mod').read_text(encoding='utf-8').splitlines()
                    if line.startswith('go '))
    if f'go{expected} ' not in output('version'):
        raise RuntimeError(f'Use Go {expected} for the pinned Tailscale engine.')
    destination, notices = Path(destination), Path(notices)
    destination.parent.mkdir(parents=True, exist_ok=True)
    notices.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([go, 'build', '-trimpath', '-buildvcs=false', '-ldflags=-s -w', '-o', str(destination.resolve()),
                    './cmd/mynas-desktop'], cwd=source, env=environment, check=True)
    modules, raw = [], output('list', '-m', '-json', 'all')
    decoder = json.JSONDecoder()
    while raw.strip():
        module, end = decoder.raw_decode(raw.lstrip())
        modules.append(module)
        raw = raw.lstrip()[end:]
    goroot = Path(output('env', 'GOROOT').strip())
    parts = ['My Nas Windows — native dependency notices\n',
             '=== Go standard library ===\n' + (goroot/'LICENSE').read_text(encoding='utf-8')]
    for module in modules:
        if module.get('Main'):
            continue
        resolved = module.get('Replace') or module
        if not resolved.get('Dir'):
            continue
        folder = Path(resolved['Dir'])
        candidates = [p for p in folder.iterdir() if p.is_file() and
            p.name.upper().startswith(('LICENSE', 'LICENCE', 'COPYING', 'NOTICE', 'PATENTS'))]
        if (folder/'licenses').is_dir():
            candidates.extend(p for p in (folder/'licenses').rglob('*') if p.is_file())
        for path in sorted(set(candidates)):
            parts.append(f"=== {module['Path']} {module.get('Version', '')} / {path.relative_to(folder)} ===\n" +
                         path.read_text(encoding='utf-8', errors='replace'))
    notices.write_text('\n\n'.join(parts), encoding='utf-8')
    return {'sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
            'bytes': destination.stat().st_size, 'go': expected,
            'build_info': output('version', '-m', str(destination.resolve()))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--notices', type=Path, required=True)
    parser.add_argument('--go', type=Path)
    arguments = parser.parse_args()
    result = build_engine(arguments.output, arguments.notices, arguments.go)
    print(json.dumps({key: value for key, value in result.items() if key != 'build_info'}))
