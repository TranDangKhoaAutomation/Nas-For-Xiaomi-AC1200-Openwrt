"""Native Windows SMB drive mappings; never expose credentials to a subprocess."""
import ctypes
from ctypes import wintypes
import os
import re
import random
import string
import subprocess
import time
from open_nas import valid_host

def unc_path(value, share_only=False):
    value = value.strip().replace('/', '\\').rstrip('\\')
    if not value.startswith('\\\\'):
        raise ValueError('Nhập đường dẫn SMB dạng \\\\mynas\\Share hoặc \\\\IP\\Share.')
    parts = value[2:].split('\\')
    if len(parts) < 2 or (share_only and len(parts) != 2):
        raise ValueError('Cần đường dẫn chia sẻ SMB hợp lệ.')
    parts[0] = valid_host(parts[0])
    for part in parts[1:]:
        if not part or part in ('.', '..') or part.endswith((' ', '.')) or any(
            ord(c) < 32 or c in ':*?"<>|%&^!' for c in part):
            raise ValueError('Tên thư mục SMB không hợp lệ.')
    return '\\\\' + '\\'.join(parts)

class NETRESOURCE(ctypes.Structure):
    _fields_ = [('scope', wintypes.DWORD), ('type', wintypes.DWORD),
                ('display', wintypes.DWORD), ('usage', wintypes.DWORD),
                ('local', wintypes.LPWSTR), ('remote', wintypes.LPWSTR),
                ('comment', wintypes.LPWSTR), ('provider', wintypes.LPWSTR)]

def _api():
    return ctypes.WinDLL('mpr', use_last_error=True)

def mapped_target(letter):
    buf = ctypes.create_unicode_buffer(32768)
    size = wintypes.DWORD(len(buf))
    result = _api().WNetGetConnectionW(ctypes.c_wchar_p(letter), buf, ctypes.byref(size))
    return buf.value if result in (0, 1201) and buf.value else ''

def occupied(letter):
    return bool(ctypes.windll.kernel32.GetLogicalDrives() & (1 << (ord(letter[0]) - 65))) or bool(mapped_target(letter))

def free_letter(randomize=False):
    available = [c + ':' for c in reversed(string.ascii_uppercase[3:]) if not occupied(c + ':')]
    if not available:
        raise RuntimeError('Không còn ký tự ổ đĩa trống.')
    return random.choice(available) if randomize else available[0]

def connect_drive(path, letter='Auto', user='', password='', persistent=True):
    path = unc_path(path, share_only=True)
    letter = free_letter(letter.lower() == 'random') if letter.lower() in ('auto', 'random') else letter.upper()
    if not re.fullmatch('[D-Z]:', letter):
        raise ValueError('Chọn ổ D: đến Z: hoặc Auto.')
    existing = mapped_target(letter)
    if existing and existing.casefold() == path.casefold():
        # Check actual accessibility; a remembered but offline drive must not be
        # mistaken for a live connection.
        if os.path.isdir(letter + '\\'):
            return letter
    elif occupied(letter):
        raise ValueError('Ký tự ổ đã được sử dụng: ' + letter)
    resource = NETRESOURCE(0, 1, 0, 0, letter, path, None, None)
    code = _api().WNetAddConnection2W(ctypes.byref(resource),
        ctypes.c_wchar_p(password) if password else None,
        ctypes.c_wchar_p(user) if user else None, 1 if persistent else 0)
    if code:
        message = {
            5: 'Windows từ chối truy cập chia sẻ SMB. Kiểm tra quyền của tài khoản.',
            53: 'Không tìm thấy máy chủ SMB. Kiểm tra VPN và địa chỉ NAS.',
            67: 'Không tìm thấy tên chia sẻ SMB. Kiểm tra tên thư mục.',
            86: 'Windows chưa có mật khẩu SMB đúng cho địa chỉ này. Nhập lại tài khoản và mật khẩu NAS.',
            1219: 'Windows đang kết nối máy chủ bằng tài khoản SMB khác. Ngắt kết nối cũ nếu an toàn, rồi thử lại.',
            1326: 'Đăng nhập SMB thất bại. Kiểm tra tài khoản và mật khẩu NAS.',
            1201: 'Ổ mạng đã lưu nhưng hiện mất kết nối.'
        }.get(code, ctypes.FormatError(code).strip())
        raise OSError(int(code), 'SMB Windows: ' + message)
    if not os.path.isdir(letter + '\\'):
        raise OSError('Đã đăng ký ổ nhưng chưa truy cập được NAS.')
    return letter

def disconnect_drive(letter, expected):
    expected = unc_path(expected, share_only=True)
    # Explorer, antivirus and SMB redirector can hold a recently used drive
    # for a moment. Retry only transient open-file/device-in-use errors, never
    # force a disconnection and verify ownership again before every attempt.
    for attempt in range(4):
        if not re.fullmatch('[D-Z]:', letter) or mapped_target(letter).casefold() != expected.casefold():
            raise ValueError('Ổ không còn trỏ đến NAS đã chọn; không ngắt để bảo vệ dữ liệu.')
        code = _api().WNetCancelConnection2W(ctypes.c_wchar_p(letter), 1, False)
        if not code:
            return
        if code not in (2401, 2404):
            raise OSError(int(code), ctypes.FormatError(code).strip())
        if attempt < 3:
            time.sleep(0.75)
    raise OSError(int(code), 'Ổ mạng đang có tệp hoặc ứng dụng sử dụng. Đóng tệp/cửa sổ đang dùng ổ rồi thử Ngắt ổ; MyNas không ép ngắt để tránh mất dữ liệu.')

def replace_drive_mapping(old, new, commit):
    """Apply an edit transaction to an owned mapping, restoring it on failure.

    Entries contain validated path/letter, user/password and persistent flags.
    commit(letter) persists the new configuration only after the new mapping
    is accessible. Never force-disconnect or touch an unrelated mapping.
    """
    old_path, new_path = unc_path(old['path'], True), unc_path(new['path'], True)
    old_letter, letter = old['letter'].upper(), new['letter']
    current = mapped_target(old_letter) if re.fullmatch('[D-Z]:', old_letter) else ''
    if not current:
        # A disconnected configuration remains disconnected after an edit.
        commit(letter)
        return {'letter':letter, 'reconnected':False}
    if current.casefold() != old_path.casefold():
        raise ValueError('Ổ cũ đã được gán cho đường dẫn khác. Không thay đổi ổ hoặc cấu hình.')
    letter = free_letter(letter.lower() == 'random') if letter.lower() in ('auto','random') else letter.upper()
    if not re.fullmatch('[D-Z]:', letter):
        raise ValueError('Ký tự ổ mạng không hợp lệ.')
    if letter != old_letter and occupied(letter):
        raise ValueError('Ký tự ổ mới đã được sử dụng: ' + letter)
    def connect(entry, path, drive):
        return connect_drive(path, drive, entry.get('user',''), entry.get('password',''),
                             persistent=entry.get('persistent',False))
    disconnect_drive(old_letter,old_path)
    try:
        result = connect(new,new_path,letter)
        commit(result)
    except Exception as error:
        try:
            # Connect can fail after registering a mapping. Remove only the
            # attempted mapping at the previously validated destination.
            if mapped_target(letter).casefold() == new_path.casefold():
                disconnect_drive(letter,new_path)
            if mapped_target(old_letter).casefold() != old_path.casefold() or not os.path.isdir(old_letter+'\\'):
                connect(old,old_path,old_letter)
        except Exception:
            raise RuntimeError('Không áp dụng được cấu hình mới và chưa khôi phục được ổ cũ. Cấu hình cũ được giữ; kiểm tra kết nối rồi thử lại. '+str(error)) from None
        raise RuntimeError('Không áp dụng được cấu hình mới. Đã khôi phục ổ cũ. '+str(error)) from None
    return {'letter':result, 'reconnected':True}


def open_pushd(path):
    path = unc_path(path)
    # Explicit user action; the temporary mapping lives only in this CMD session.
    subprocess.Popen(['cmd.exe', '/d', '/k', 'pushd', path],
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
