#!/usr/bin/ucode
'use strict';
// Prepare, never overwrite live passwd. The caller owns backup and activation.
import { readfile, open, lstat } from 'fs';
if (length(ARGV) != 4 || ARGV[0] == ARGV[3]) die('Expected passwd, credentials, data owner, staged output');
let passwd = readfile(ARGV[0]), credentials = readfile(ARGV[1]), owner = ARGV[2];
if (passwd == null || credentials == null) die('SMB identities are unavailable');
let records = [], users = {}, used = {}, counts = {}, accounts = {};
for (let line in split(passwd, '\n')) {
    if (!length(line)) continue;
    let fields = split(line, ':');
    if (length(fields) != 7 || !match(fields[2], /^[0-9]+$/)) die('Invalid Unix identity');
    push(records, fields); users[fields[0]] = fields; used[fields[2]] = true;
    counts[fields[2]] = (counts[fields[2]] || 0) + 1;
}
if (!users[owner] || +users[owner][2] <= 0 || +users[owner][2] >= 65534) die('Invalid SMB data owner');
for (let line in split(credentials, '\n')) {
    if (!length(line)) continue;
    let name = split(line, ':')[0];
    if (!users[name] || accounts[name] || !match(name, /^[A-Za-z_][A-Za-z0-9_.-]{0,46}$/)) die('Invalid SMB account');
    accounts[name] = true;
}
let next = 2000, changed = 0;
for (let fields in records) {
    let user = fields[0], old_uid = fields[2];
    if (!accounts[user] || user == owner || counts[old_uid] == 1) continue;
    if (+old_uid <= 0 || index(['/bin/false', '/sbin/nologin', '/usr/sbin/nologin'], fields[6]) < 0)
        die('Refusing to migrate a privileged or interactive account');
    while (used['' + next] && next < 60000) next++;
    if (next >= 60000) die('No spare SMB identity');
    fields[2] = '' + next; used[fields[2]] = true; changed++;
}
let final_counts = {};
for (let fields in records) final_counts[fields[2]] = (final_counts[fields[2]] || 0) + 1;
for (let user, _ in accounts)
    if (+users[user][2] <= 0 || final_counts[users[user][2]] != 1) die('SMB identities would remain ambiguous');
if (lstat(ARGV[3])?.type == 'link') die('Unsafe staged identity output');
let text = join('\n', map(records, function(fields) { return join(':', fields); })) + '\n';
let out = open(ARGV[3], 'w', 0o600);
if (!out) die('Cannot stage Unix identities');
let written = out.write(text); out.close();
if (written != length(text)) die('Incomplete staged identities');
printf('Prepared %d distinct SMB identities; live accounts unchanged.\n', changed);
