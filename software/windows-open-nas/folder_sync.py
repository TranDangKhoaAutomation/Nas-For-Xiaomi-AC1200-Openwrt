"""Conservative content-based folder sync. No delete propagation or blind overwrites."""
from dataclasses import dataclass
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time

DEFAULT_EXCLUDES = '.git;__pycache__;*.tmp;*.part;*.pyc;~$*;Thumbs.db;desktop.ini;.mynas-sync-*'
FULL_REHASH_SECONDS = 24 * 60 * 60

class SyncCancelled(Exception):
    pass

def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise SyncCancelled('Đã hủy đồng bộ an toàn.')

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

def _stat_signature(info):
    return (info.st_size, info.st_mtime_ns, getattr(info, 'st_ino', 0), getattr(info, 'st_ctime_ns', 0))

def fingerprint_with_signature(path, before=None, cancel=None, progress=None):
    before = before or path.lstat()
    if reparse(before) or not stat.S_ISREG(before.st_mode):
        raise ValueError('Không đồng bộ liên kết hoặc tệp đặc biệt: ' + str(path))
    h = hashlib.sha256()
    read_bytes = 0
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            _cancelled(cancel)
            h.update(data)
            read_bytes += len(data)
            if progress:
                progress(read_bytes)
    after = path.lstat()
    if _stat_signature(before) != _stat_signature(after):
        raise OSError('Tệp thay đổi trong lúc đọc: ' + str(path))
    return h.hexdigest(), _stat_signature(after)

def fingerprint(path, cancel=None, progress=None):
    return fingerprint_with_signature(path, cancel=cancel, progress=progress)[0]

def scan(root, patterns, cached=None, cancel=None, progress=None, phase='scan'):
    check_directory(root)
    cached = cached or {}
    result = {}
    scanned = read_bytes = 0
    def visit(folder):
        nonlocal scanned, read_bytes
        _cancelled(cancel)
        check_directory(folder)
        with os.scandir(folder) as entries:
            for entry in entries:
                _cancelled(cancel)
                path = Path(entry.path)
                relative = path.relative_to(root).as_posix()
                if any(fnmatch.fnmatch(entry.name.casefold(), p) or fnmatch.fnmatch(relative.casefold(), p) for p in patterns):
                    continue
                # Path.lstat is consistent with the before/after file identity
                # check on Windows, where DirEntry.stat may omit st_ino.
                info = path.lstat()
                if reparse(info):
                    continue
                key = relative.casefold()
                if stat.S_ISDIR(info.st_mode):
                    visit(path)
                elif stat.S_ISREG(info.st_mode):
                    if key in result:
                        raise ValueError('Trùng tên tệp không phân biệt hoa thường: ' + relative)
                    signature = _stat_signature(info)
                    record = cached.get(key)
                    checked = record.get('checked', 0) if isinstance(record, dict) else 0
                    now = time.time()
                    age = now - checked if isinstance(checked, (int, float)) else None
                    fresh = age is not None and 0 <= age < FULL_REHASH_SECONDS
                    digest = record.get('hash') if isinstance(record, dict) and record.get('stat') == list(signature) and fresh else None
                    cache_hit = (isinstance(digest, str) and len(digest) == 64 and
                                 all(c in '0123456789abcdef' for c in digest.casefold()))
                    if not cache_hit:
                        last_read = 0
                        def hashed(n):
                            nonlocal last_read, read_bytes
                            read_bytes += n - last_read
                            last_read = n
                            if progress:
                                progress({'phase': phase, 'files': scanned, 'bytes': read_bytes})
                        digest, signature = fingerprint_with_signature(path, info, cancel, hashed)
                    scanned += 1
                    # A cached digest retains its original verification time;
                    # otherwise frequent scans would postpone full rehashing
                    # forever. Only a real content read resets the interval.
                    checked = checked if cache_hit else time.time()
                    result[key] = (relative, digest, signature, checked)
                    if progress:
                        progress({'phase': phase, 'files': scanned, 'bytes': read_bytes})
    visit(root)
    return result

def current(path, cancel=None, progress=None, phase='verify'):
    try:
        def report(n):
            if progress:
                progress({'phase': phase, 'files': 0, 'bytes': n})
        return fingerprint(path, cancel, report if progress else None)
    except FileNotFoundError:
        return None

def transfer(source_root, target_root, source_rel, target_rel, expected, previous, cancel=None, progress=None):
    safe_parent(source_root, source_rel)
    parent = safe_parent(target_root, target_rel, create=True)
    source, target = source_root / source_rel, target_root / target_rel
    if current(source, cancel, progress, 'verify-source') != expected or current(target, cancel, progress, 'verify-destination') != previous:
        raise OSError('Tệp đã thay đổi sau khi quét; thử lại sau: ' + source_rel)
    fd, temp = tempfile.mkstemp(prefix='.mynas-sync-', dir=parent)
    os.close(fd)
    try:
        copied = 0
        with source.open('rb') as src, open(temp, 'wb') as dst:
            while True:
                _cancelled(cancel)
                block = src.read(1024 * 1024)
                if not block:
                    break
                dst.write(block)
                copied += len(block)
                if progress:
                    progress({'phase': 'transfer', 'files': 1, 'bytes': copied})
        shutil.copystat(source, temp, follow_symlinks=False)
        _cancelled(cancel)
        if current(Path(temp), cancel, progress, 'verify-copy') != expected or current(source, cancel, progress, 'verify-source') != expected or current(target, cancel, progress, 'verify-destination') != previous:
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

def sync_pair(local, remote, state_path, mode='both', excludes=DEFAULT_EXCLUDES, progress=None, cancel=None):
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
    same_identity = old.get('identity') == identity
    baseline = old.get('files', {}) if same_identity else {}
    observed = old.get('observed', {}) if same_identity and isinstance(old.get('observed'), dict) else {}
    local_cache = {key: row.get('local') for key, row in observed.items() if isinstance(row, dict)}
    remote_cache = {key: row.get('remote') for key, row in observed.items() if isinstance(row, dict)}
    left = scan(local, patterns, local_cache, cancel, progress, 'scan-local')
    right = scan(remote, patterns, remote_cache, cancel, progress, 'scan-remote')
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
            _cancelled(cancel)
            if direction == 'upload':
                target_rel = b[0] if b else a[0]
                n = transfer(local, remote, a[0], target_rel, ah, bh, cancel, progress)
                common[key] = ah
                uploaded += n
                info = (remote / target_rel).lstat()
                right[key] = (target_rel, ah, _stat_signature(info), time.time())
            else:
                target_rel = a[0] if a else b[0]
                n = transfer(remote, local, b[0], target_rel, bh, ah, cancel, progress)
                common[key] = bh
                downloaded += n
                info = (local / target_rel).lstat()
                left[key] = (target_rel, bh, _stat_signature(info), time.time())
            files += 1
            size += n
        except (OSError, ValueError) as error:
            errors.append(str(error))
            if prior:
                common[key] = prior
    next_observed = {}
    for key in left.keys() | right.keys():
        record = {}
        if key in left:
            record['local'] = {'stat': list(left[key][2]), 'hash': left[key][1], 'checked': left[key][3]}
        if key in right:
            record['remote'] = {'stat': list(right[key][2]), 'hash': right[key][1], 'checked': right[key][3]}
        next_observed[key] = record
    save_json(state_path, {'identity': identity, 'files': common, 'observed': next_observed})
    return {'files': files, 'bytes': size, 'upload': uploaded, 'download': downloaded,
            'seconds': max(time.monotonic() - started, .001), 'scanned': len(left) + len(right),
            'conflicts': conflicts, 'errors': errors}
