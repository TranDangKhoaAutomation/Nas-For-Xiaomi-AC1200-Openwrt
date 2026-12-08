#!/bin/sh
# Run on OpenWrt with ucode + uci. Uses synthetic credentials and private fixtures.
set -eu
generator="${1:-/usr/sbin/nas-smb-userspace.uc}"
patcher="${2:-}"
preparer="${3:-}"
fixture=$(mktemp -d /tmp/mynas-smb-test.XXXXXX)
cleanup() {
    case "$fixture" in /tmp/mynas-smb-test.*)
        [ "$(readlink -f "$fixture")" != "$fixture" ] || rm -rf -- "$fixture";;
    esac
}
trap cleanup EXIT HUP INT TERM
mkdir "$fixture/config"
base() {
    cat > "$fixture/config/ksmbd" <<'EOF'
config globals
 option workgroup 'WORKGROUP'
config share
 option name 'Media'
 option path '/mnt/media'
 option users 'media'
 option read_only 'no'
 option guest_ok 'no'
EOF
    printf "config service 'smb'\n option data_user 'storage'\n" > "$fixture/config/nas_disks"
    printf 'storage:x:1000:1000::/var/empty:/bin/false\nmedia:x:2000:1000::/var/empty:/bin/false\n' > "$fixture/passwd"
    printf 'media:AAAAAAAAAAAAAAAAAAAAAA==\n' > "$fixture/credentials"
}
run() { ucode "$generator" "$fixture/config" "$fixture/passwd" "$fixture/credentials" "$fixture/smb.conf" "$fixture/smbpasswd"; }
pass() { printf 'PASS %s\n' "$1"; }
denied() {
    before=$(sha256sum "$fixture/smb.conf" "$fixture/smbpasswd")
    if run > "$fixture/error.stdout" 2> "$fixture/error.stderr"; then echo 'Unexpected configuration acceptance' >&2; exit 1; fi
    [ "$before" = "$(sha256sum "$fixture/smb.conf" "$fixture/smbpasswd")" ]
    [ ! -s "$fixture/error.stdout" ]
    ! grep -q 'AAAAAAAAAAAAAAAAAAAAAA==' "$fixture/error.stderr"
    pass "$1"
}
base; run
grep -q 'media:2000:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX:00000000000000000000000000000000:' "$fixture/smbpasswd"
grep -q 'force user = storage' "$fixture/smb.conf"
grep -q 'read only = no' "$fixture/smb.conf"
grep -q 'map to guest = Never' "$fixture/smb.conf"
grep -q 'strict sync = yes' "$fixture/smb.conf"
grep -q 'sync always = yes' "$fixture/smb.conf"
grep -q 'smb2 max credits = 32' "$fixture/smb.conf"
grep -q 'server min protocol = SMB2_10' "$fixture/smb.conf"
[ "$(ls -ln "$fixture/smbpasswd" | cut -c1-10)" = '-rw-------' ]
pass 'account hash conversion, private permissions and authenticated SMB2+'
base; printf " option max_credits '128'\n" >> "$fixture/config/nas_disks"; run
grep -q 'smb2 max credits = 128' "$fixture/smb.conf"; pass 'explicit SMB credit window accepted'
base; printf " option max_credits '0'\n" >> "$fixture/config/nas_disks"; denied 'invalid SMB credit window refused'
base; printf " option read_only 'yes'\n" >> "$fixture/config/ksmbd"; run
grep -q 'read only = yes' "$fixture/smb.conf"; pass 'read-only share stays read-only'
base; printf 'media:invalid\n' > "$fixture/credentials"; denied 'invalid hash rejected without changing output'
base; printf 'media:AAAAAAAAAAAAAAAAAAAAAA==\n' >> "$fixture/credentials"; denied 'duplicate account rejected'
base; printf 'storage:x:1000:1000::/var/empty:/bin/false\nmedia:x:0:0::/root:/bin/ash\n' > "$fixture/passwd"; denied 'root identity rejected'
base; printf 'alias:x:2000:1000::/var/empty:/bin/false\n' >> "$fixture/passwd"; denied 'shared Unix UID rejected to preserve share ACLs'
base; printf "config service 'smb'\n option data_user 'root'\n" > "$fixture/config/nas_disks"; denied 'root data owner rejected'
base; printf " option users 'missing'\n" >> "$fixture/config/ksmbd"; denied 'missing share account rejected'
base; printf " option guest_ok 'yes'\n" >> "$fixture/config/ksmbd"; denied 'guest sharing rejected'
base; printf " option force_root '1'\n" >> "$fixture/config/ksmbd"; denied 'force-root sharing rejected'
base; printf " option path '/mnt/../etc'\n" >> "$fixture/config/ksmbd"; denied 'share path traversal rejected'
base; printf " option name '[global]'\n" >> "$fixture/config/ksmbd"; denied 'section injection rejected'
base; printf " option read_only 'unexpected'\n" >> "$fixture/config/ksmbd"; denied 'invalid access mode rejected'
base; printf " option create_mask '07777'\n" >> "$fixture/config/ksmbd"; denied 'invalid creation mask rejected'
base; run
cp "$fixture/smbpasswd" "$fixture/credential-target"
rm "$fixture/smbpasswd"
ln -s "$fixture/credential-target" "$fixture/smbpasswd"
denied 'credential symlink output refused'
rm "$fixture/smbpasswd"
base; run
ln -s "$fixture/credential-target" "$fixture/smb.conf.nas-new"
denied 'configuration staging symlink refused before credential output changes'
rm "$fixture/smb.conf.nas-new"
if [ -n "$patcher" ]; then
    cat > "$fixture/init" <<'EOF'
#!/bin/sh
start_service()
{
 procd_set_param command /usr/sbin/ksmbd.mountd --n
}
EOF
    ucode "$patcher" "$fixture/init"
    sh -n "$fixture/init"
    before=$(sha256sum "$fixture/init")
    ucode "$patcher" "$fixture/init"
    [ "$before" = "$(sha256sum "$fixture/init")" ]
    pass 'init patch is syntactically valid and idempotent'
    printf 'custom script\n' > "$fixture/custom-init"
    before=$(sha256sum "$fixture/custom-init")
    if ucode "$patcher" "$fixture/custom-init" >/dev/null 2>&1; then exit 1; fi
    [ "$before" = "$(sha256sum "$fixture/custom-init")" ]; pass 'unrecognized init is preserved'
fi

if [ -n "$preparer" ]; then
    base
    printf 'storage:x:1000:1000::/var/empty:/bin/false\nmedia:x:1000:1000::/var/empty:/bin/false\nother:x:2000:1000::/var/empty:/bin/false\n' > "$fixture/passwd"
    before=$(sha256sum "$fixture/passwd" "$fixture/credentials")
    ucode "$preparer" "$fixture/passwd" "$fixture/credentials" storage "$fixture/staged" >/dev/null
    grep -q '^storage:x:1000:' "$fixture/staged"
    grep -q '^media:x:2001:' "$fixture/staged"
    grep -q '^other:x:2000:' "$fixture/staged"
    [ "$before" = "$(sha256sum "$fixture/passwd" "$fixture/credentials")" ]
    pass 'staged migration preserves data owner, skips allocated UID and leaves live input unchanged'
    ucode "$preparer" "$fixture/staged" "$fixture/credentials" storage "$fixture/staged-again" >/dev/null
    cmp "$fixture/staged" "$fixture/staged-again"
    pass 'prepared identity migration is idempotent'
    printf 'storage:x:1000:1000::/var/empty:/bin/false\nmedia:x:1000:1000::/root:/bin/ash\n' > "$fixture/passwd"
    rm "$fixture/staged"
    if ucode "$preparer" "$fixture/passwd" "$fixture/credentials" storage "$fixture/staged" >/dev/null 2>&1; then exit 1; fi
    [ ! -e "$fixture/staged" ]; pass 'interactive identity migration refused'
    base
    ln -s "$fixture/passwd" "$fixture/staged"
    before=$(sha256sum "$fixture/passwd")
    if ucode "$preparer" "$fixture/passwd" "$fixture/credentials" storage "$fixture/staged" >/dev/null 2>&1; then exit 1; fi
    [ "$before" = "$(sha256sum "$fixture/passwd")" ]; pass 'symlink migration output refused'
fi
