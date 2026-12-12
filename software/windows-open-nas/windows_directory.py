"""Batched Windows directory metadata with conservative lstat fallback."""
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
from collections import OrderedDict
import ntpath
import os
from pathlib import Path
import stat

_FILE_ID_EXTD_DIRECTORY_INFO = 19
_FILE_ID_EXTD_DIRECTORY_RESTART_INFO = 20
_FILE_ID_BOTH_DIRECTORY_INFO = 10
_FILE_ID_BOTH_DIRECTORY_RESTART_INFO = 11
_FILE_LIST_DIRECTORY = 0x0001
_FILE_SHARE_ALL = 0x00000007
_OPEN_EXISTING = 3
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_ERROR_NO_MORE_FILES = 18
_FILE_ATTRIBUTE_READONLY = 0x00000001
_FILE_ATTRIBUTE_DIRECTORY = 0x00000010
_FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
_FILETIME_EPOCH_TICKS = 116444736000000000
_EXTD_UNSUPPORTED_ERRORS = {1, 50, 87, 120}
_EXTD_UNSUPPORTED_ANCHORS = OrderedDict()
_MAX_CACHED_ANCHORS = 16


class _FileIdExtdDirInfo(ctypes.Structure):
    _fields_ = [
        ('NextEntryOffset', wintypes.ULONG),
        ('FileIndex', wintypes.ULONG),
        ('CreationTime', ctypes.c_longlong),
        ('LastAccessTime', ctypes.c_longlong),
        ('LastWriteTime', ctypes.c_longlong),
        ('ChangeTime', ctypes.c_longlong),
        ('EndOfFile', ctypes.c_longlong),
        ('AllocationSize', ctypes.c_longlong),
        ('FileAttributes', wintypes.ULONG),
        ('FileNameLength', wintypes.ULONG),
        ('EaSize', wintypes.ULONG),
        ('ReparsePointTag', wintypes.ULONG),
        ('FileId', ctypes.c_ubyte * 16),
        ('FileName', wintypes.WCHAR * 1),
    ]


class _FileIdBothDirInfo(ctypes.Structure):
    _fields_ = [
        ('NextEntryOffset', wintypes.ULONG),
        ('FileIndex', wintypes.ULONG),
        ('CreationTime', ctypes.c_longlong),
        ('LastAccessTime', ctypes.c_longlong),
        ('LastWriteTime', ctypes.c_longlong),
        ('ChangeTime', ctypes.c_longlong),
        ('EndOfFile', ctypes.c_longlong),
        ('AllocationSize', ctypes.c_longlong),
        ('FileAttributes', wintypes.ULONG),
        ('FileNameLength', wintypes.ULONG),
        ('EaSize', wintypes.ULONG),
        ('ShortNameLength', ctypes.c_byte),
        ('ShortName', wintypes.WCHAR * 12),
        ('FileId', ctypes.c_ulonglong),
        ('FileName', wintypes.WCHAR * 1),
    ]


# Fail closed if a Python/Windows ABI change alters the documented record layout.
if os.name == 'nt':
    if (_FileIdExtdDirInfo.FileId.offset, _FileIdExtdDirInfo.FileName.offset) != (72, 88):
        raise RuntimeError('Unsupported FILE_ID_EXTD_DIR_INFO layout')
    if (_FileIdBothDirInfo.FileId.offset, _FileIdBothDirInfo.FileName.offset) != (96, 104):
        raise RuntimeError('Unsupported FILE_ID_BOTH_DIR_INFO layout')


@dataclass(frozen=True)
class DirectoryStat:
    st_mode: int
    st_size: int
    st_mtime_ns: int
    st_ctime_ns: int
    st_ino: int
    st_file_attributes: int


class DirectoryBatch(list):
    def __init__(self, records, provider):
        super().__init__(records)
        self.provider = provider


def _filetime_ns(value):
    return (value - _FILETIME_EPOCH_TICKS) * 100


def _snapshot(record):
    attrs = record.FileAttributes
    raw_id = record.FileId
    file_id = raw_id if isinstance(raw_id, int) else int.from_bytes(bytes(raw_id), 'little')
    if not file_id:
        raise ValueError('Directory metadata has no stable file ID')
    is_dir = bool(attrs & _FILE_ATTRIBUTE_DIRECTORY)
    readonly = bool(attrs & _FILE_ATTRIBUTE_READONLY)
    mode = stat.S_IFDIR if is_dir else stat.S_IFREG
    mode |= 0o444 if readonly else 0o666
    if is_dir:
        mode |= 0o111
    return DirectoryStat(
        st_mode=mode,
        st_size=record.EndOfFile,
        st_mtime_ns=_filetime_ns(record.LastWriteTime),
        st_ctime_ns=_filetime_ns(record.CreationTime),
        st_ino=file_id,
        st_file_attributes=attrs,
    )


def _safe_name(name):
    if name in ('.', '..'):
        return True
    drive, _ = ntpath.splitdrive(name)
    return bool(name and '\0' not in name and '/' not in name and '\\' not in name and
                not ntpath.isabs(name) and not drive)


def _read_directory(handle, cancel_check, record_type, info_class, restart_info_class):
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    get_info = kernel32.GetFileInformationByHandleEx
    get_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    get_info.restype = wintypes.BOOL
    records = []
    current_class = restart_info_class
    while True:
        if cancel_check:
            cancel_check()
        buffer = ctypes.create_string_buffer(64 * 1024)
        ctypes.set_last_error(0)
        ok = get_info(handle, current_class, buffer, len(buffer))
        current_class = info_class
        if not ok:
            error = ctypes.get_last_error()
            if error == _ERROR_NO_MORE_FILES:
                return records
            raise ctypes.WinError(error)

        offset = 0
        while True:
            if cancel_check:
                cancel_check()
            filename_offset = record_type.FileName.offset
            if offset + filename_offset > len(buffer):
                raise ValueError('Invalid directory metadata record')
            record = record_type.from_buffer(buffer, offset)
            end = offset + filename_offset + record.FileNameLength
            if record.FileNameLength % 2 or end > len(buffer):
                raise ValueError('Invalid directory metadata name')
            if record.NextEntryOffset:
                boundary = offset + record.NextEntryOffset
                if (record.NextEntryOffset % 8 or record.NextEntryOffset < filename_offset or
                        boundary > len(buffer) or end > boundary):
                    raise ValueError('Invalid directory metadata boundary')
            name = ctypes.string_at(ctypes.addressof(buffer) + offset + filename_offset,
                                    record.FileNameLength).decode('utf-16-le', 'surrogatepass')
            if not _safe_name(name):
                raise ValueError('Unsafe directory metadata name')
            records.append((name, _snapshot(record)))
            if not record.NextEntryOffset:
                break
            offset += record.NextEntryOffset


def _signature(info):
    return (info.st_size, info.st_mtime_ns, info.st_ino, info.st_ctime_ns)


def _directory_identity(info):
    return (info.st_mtime_ns, info.st_ino, info.st_ctime_ns)


def _provider_anchor(path):
    value = ntpath.normcase(ntpath.abspath(str(path)))
    if value.startswith('\\\\'):
        pieces = value.lstrip('\\').split('\\')
        return '\\\\' + '\\'.join(pieces[:2]) if len(pieces) >= 2 else value
    drive, _ = ntpath.splitdrive(value)
    return drive or value


def _remember_extd_unsupported(anchor):
    _EXTD_UNSUPPORTED_ANCHORS[anchor] = True
    _EXTD_UNSUPPORTED_ANCHORS.move_to_end(anchor)
    while len(_EXTD_UNSUPPORTED_ANCHORS) > _MAX_CACHED_ANCHORS:
        _EXTD_UNSUPPORTED_ANCHORS.popitem(last=False)


def _enumerate_handle(path, cancel_check=None):
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create_file.restype = wintypes.HANDLE
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL

    handle = create_file(str(path), _FILE_LIST_DIRECTORY, _FILE_SHARE_ALL, None,
                         _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        anchor = _provider_anchor(path)
        try_extd = anchor not in _EXTD_UNSUPPORTED_ANCHORS
        if try_extd:
            try:
                records = _read_directory(handle, cancel_check, _FileIdExtdDirInfo,
                                          _FILE_ID_EXTD_DIRECTORY_INFO, _FILE_ID_EXTD_DIRECTORY_RESTART_INFO)
                return DirectoryBatch(records, 'extd128')
            except OSError as error:
                if getattr(error, 'winerror', None) in _EXTD_UNSUPPORTED_ERRORS:
                    _remember_extd_unsupported(anchor)
            except ValueError:
                pass
        # Older SMB redirectors expose the 64-bit FileIdBoth class only. The
        # caller accepts it only after dot and full regular-file calibration.
        records = _read_directory(handle, cancel_check, _FileIdBothDirInfo,
                                  _FILE_ID_BOTH_DIRECTORY_INFO, _FILE_ID_BOTH_DIRECTORY_RESTART_INFO)
        return DirectoryBatch(records, 'both64')
    finally:
        close_handle(handle)


def enumerate_directory(path, cancel_check=None):
    """Return name/stat rows, or None when batching cannot be trusted here."""
    if os.name != 'nt':
        return None
    try:
        records = _enumerate_handle(Path(path), cancel_check)
        names = [name for name, _ in records]
        if len(names) != len(set(names)):
            return None
        by_name = dict(records)
        # Calibrate the extended ID and timestamp mapping against this Python
        # build's exact lstat behavior before trusting any metadata in a batch.
        dot = by_name.get('.')
        if dot is None or _directory_identity(dot) != _directory_identity(Path(path).lstat()):
            return None
        sample_name = next((name for name, info in records
                            if name not in ('.', '..') and stat.S_ISREG(info.st_mode) and
                            not (getattr(info, 'st_file_attributes', 0) & _FILE_ATTRIBUTE_REPARSE_POINT)), None)
        if sample_name is None:
            return None
        sample_path = Path(path) / sample_name
        if _signature(by_name[sample_name]) != _signature(sample_path.lstat()):
            return None
        return DirectoryBatch(records, getattr(records, 'provider', 'unknown'))
    except (OSError, ValueError, IndexError, OverflowError):
        return None
