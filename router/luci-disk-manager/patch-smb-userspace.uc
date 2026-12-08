#!/usr/bin/ucode
'use strict';
import { readfile, open, rename, chmod, lstat, unlink } from 'fs';
let path = ARGV[0] || '/etc/init.d/ksmbd';
if (lstat(path)?.type != 'file') die('SMB init must be a regular file');
let text = readfile(path), marker = '# MYNAS_USERSPACE_SMB';
let anchor = 'start_service()\n{\n';
let hook = `	${marker}
	if [ "$(uci -q get nas_disks.smb.backend)" = samba4 ]; then
		. /usr/sbin/nas-smb-userspace.sh || return 1
		nas_smb_start_userspace
		return $?
	fi
`;
if (index(text || '', marker) >= 0) {
    if (index(text, hook) < 0) die('Unexpected userspace SMB hook; inspect before updating');
    exit(0);
}
if (length(split(text || '', anchor)) != 2 || index(text, 'procd_set_param command /usr/sbin/ksmbd.mountd --n') < 0)
    die('Unrecognized KSMBD init; no change made');
text = replace(text, anchor, anchor + hook);
if (lstat(path + '.nas-new')?.type == 'link') die('Unsafe SMB init output path');
let f = open(path + '.nas-new', 'w', 0o755);
if (!f) die('Cannot prepare SMB init');
let written = f.write(text); f.close();
if (written != length(text) || !chmod(path + '.nas-new', 0o755) || !rename(path + '.nas-new', path)) {
    unlink(path + '.nas-new'); die('Cannot save SMB init');
}
