"""Conservative content-based folder sync. No delete propagation or blind overwrites."""
from dataclasses import dataclass
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time

DEFAULT_EXCLUDES = '.git;__pycache__;*.tmp;*.part;*.pyc;~$*;Thumbs.db;desktop.ini;.mynas-sync-*'

def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default

def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.mynas-sync-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))

def check_directory(path):
    info = path.lstat()
    if reparse(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError('Không đồng bộ liên kết hoặc thư mục không hợp lệ: ' + str(path))

def safe_parent(root, relative, create=False):
    check_directory(root)
    parent = root
    for part in Path(relative).parts[:-1]:
        if part in ('', '.', '..'):
            raise ValueError('Đường dẫn không an toàn')
        parent = parent / part
        if create:
            try:
                parent.mkdir()
            except FileExistsError:
                pass
        check_directory(parent)
    return parent

def fingerprint(path):
    before = path.lstat()
    if reparse(before) or not stat.S_ISREG(before.st_mode):
        raise ValueError('Không đồng bộ liên kết hoặc tệp đặc biệt: ' + str(path))
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(data)
    after = path.lstat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise OSError('Tệp thay đổi trong lúc đọc: ' + str(path))
    return h.hexdigest()

def scan(root, patterns):
    check_directory(root)
    result = {}
    def visit(folder):
        check_directory(folder)
        for entry in folder.iterdir():
            relative = entry.relative_to(root).as_posix()
            if any(fnmatch.fnmatch(entry.name.casefold(), p) or fnmatch.fnmatch(relative.casefold(), p) for p in patterns):
                continue
            info = entry.lstat()
            if reparse(info):
                continue
            key = relative.casefold()
            if stat.S_ISDIR(info.st_mode):
                visit(entry)
            elif stat.S_ISREG(info.st_mode):
                if key in result:
                    raise ValueError('Trùng tên tệp không phân biệt hoa thường: ' + relative)
                result[key] = (relative, fingerprint(entry))
    visit(root)
    return result

def current(path):
    try:
        return fingerprint(path)
    except FileNotFoundError:
        return None

def transfer(source_root, target_root, source_rel, target_rel, expected, previous):
    safe_parent(source_root, source_rel)
    parent = safe_parent(target_root, target_rel, create=True)
    source, target = source_root / source_rel, target_root / target_rel
    if current(source) != expected or current(target) != previous:
        raise OSError('Tệp đã thay đổi sau khi quét; thử lại sau: ' + source_rel)
    fd, temp = tempfile.mkstemp(prefix='.mynas-sync-', dir=parent)
    os.close(fd)
    try:
        shutil.copy2(source, temp)
        if fingerprint(Path(temp)) != expected or current(source) != expected or current(target) != previous:
            raise OSError('Tệp thay đổi trong lúc sao chép: ' + source_rel)
        size = Path(temp).stat().st_size
        # On Windows rename refuses an existing destination. Never replace a newly
        # created file when the scan expected no destination.
        if previous is None:
            if os.name == 'nt':
                os.rename(temp, target)
            else:
                os.link(temp, target)
                os.unlink(temp)
        else:
            os.replace(temp, target)
        return size
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def sync_pair(local, remote, state_path, mode='both', excludes=DEFAULT_EXCLUDES):
    local, remote = Path(local), Path(remote)
    if mode not in ('both', 'upload', 'download'):
        raise ValueError('Chế độ đồng bộ không hợp lệ.')
    check_directory(local)
    check_directory(remote)
    lreal, rreal = local.resolve(), remote.resolve()
    if lreal == rreal or lreal in rreal.parents or rreal in lreal.parents:
        raise ValueError('Hai đường dẫn đồng bộ không được trùng hoặc lồng nhau.')
    patterns = [p.strip().casefold() for p in (DEFAULT_EXCLUDES + ';' + excludes).split(';') if p.strip()]
    started = time.monotonic()
    old = load_json(state_path, {})
    identity = [str(lreal), str(rreal), mode]
    baseline = old.get('files', {}) if old.get('identity') == identity else {}
    left, right = scan(local, patterns), scan(remote, patterns)
    common, conflicts, errors = {}, [], []
    files = size = uploaded = downloaded = 0
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key), right.get(key)
        ah, bh = a[1] if a else None, b[1] if b else None
        prior = baseline.get(key)
        if ah == bh:
            common[key] = ah
            continue
        direction = None
        if mode in ('both', 'upload') and a and (not b or (bh == prior and ah != prior)):
            direction = 'upload'
        elif mode in ('both', 'download') and b and (not a or (ah == prior and bh != prior)):
            direction = 'download'
        # First-run differing files, or simultaneous changes, remain untouched.
        # In one-way mode, destination-only changes are also never overwritten.
        if not direction:
            if a and b:
                conflicts.append(a[0])
            elif prior:
                common[key] = prior
            continue
        try:
            if direction == 'upload':
                n = transfer(local, remote, a[0], b[0] if b else a[0], ah, bh)
                common[key] = ah
                uploaded += n
            else:
                n = transfer(remote, local, b[0], a[0] if a else b[0], bh, ah)
                common[key] = bh
                downloaded += n
            files += 1
            size += n
        except (OSError, ValueError) as error:
            errors.append(str(error))
            if prior:
                common[key] = prior
    save_json(state_path, {'identity': identity, 'files': common})
    return {'files': files, 'bytes': size, 'upload': uploaded, 'download': downloaded,
            'seconds': max(time.monotonic() - started, .001), 'scanned': len(left) + len(right),
            'conflicts': conflicts, 'errors': errors}
