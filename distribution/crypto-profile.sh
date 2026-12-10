#!/bin/sh
# Stage the tested userspace-SMB/software-AES boot profile on a pristine router.
# This script never unloads a module, reboots, opens a mapper, or changes disks.
set -eu
umask 077

usage() { echo 'Usage: crypto-profile.sh --check-only|--stage-fresh-confirmed' >&2; exit 2; }
[ "$#" = 1 ] || usage
mode="$1"
case "$mode" in --check-only|--stage-fresh-confirmed) ;; *) usage ;; esac

nas_config="${NAS_CONFIG:-/etc/config/nas_disks}"
modules_dir="${NAS_MODULES_DIR:-/etc/modules.d}"
modules_conf="${NAS_MODULES_CONF:-/etc/modules.conf}"
sys_module_dir="${NAS_SYS_MODULE_DIR:-/sys/module}"
proc_modules="${NAS_PROC_MODULES:-/proc/modules}"
backup_root="${NAS_PROFILE_BACKUP_ROOT:-/root}"
begin_marker='# BEGIN My Nas software-AES profile'
end_marker='# END My Nas software-AES profile'
stage_temp_eip=
stage_temp_ksmbd=
stage_temp_conf=
cleanup() {
    [ -z "$stage_temp_eip" ] || rm -f -- "$stage_temp_eip"
    [ -z "$stage_temp_ksmbd" ] || rm -f -- "$stage_temp_ksmbd"
    [ -z "$stage_temp_conf" ] || rm -f -- "$stage_temp_conf"
}
trap cleanup EXIT HUP INT TERM

# An existing config means this is not a first install. Leave explicit and
# legacy profiles alone; the caller can continue its normal update path.
if [ -e "$nas_config" ] || [ -L "$nas_config" ]; then
    echo 'PROFILE_PRESERVED: NAS configuration already exists.'
    exit 0
fi

fail() { echo "CRYPTO_PROFILE_ERROR: $*" >&2; exit 1; }
[ ! -L "$modules_dir" ] || fail "Refusing symlink module directory: $modules_dir"
is_loaded() {
    module="$1"
    [ ! -d "$sys_module_dir/$module" ] || return 0
    [ ! -r "$proc_modules" ] || awk -v m="$module" '$1 == m { found=1 } END { exit !found }' "$proc_modules"
}

# Verify exact package autoload files before changing either one. OpenWrt's
# module package/autoload spelling is hyphenated; the loaded module name uses
# underscores.
validate_autoload() {
    file="$1"; module="$2"; alias="$3"
    [ -e "$file" ] || [ -L "$file" ] || return 0
    [ ! -L "$file" ] || fail "Refusing symlink autoload file: $file"
    [ -f "$file" ] || fail "Refusing non-regular autoload file: $file"
    awk -v m="$module" -v a="$alias" '
        /^[[:space:]]*#/ || /^[[:space:]]*$/ { next }
        {
            if ($1 != m && $1 != a) bad=1
            active++
        }
        END { if (bad || active > 1) exit 1 }
    ' "$file" || fail "Unrecognized module autoload contents: $file"
}

eip_file="$modules_dir/09-crypto-hw-eip93"
ksmbd_file="$modules_dir/41-fs-ksmbd"
validate_autoload "$eip_file" crypto_hw_eip93 crypto-hw-eip93
validate_autoload "$ksmbd_file" ksmbd ksmbd

if [ -e "$modules_conf" ] || [ -L "$modules_conf" ]; then
    [ ! -L "$modules_conf" ] || fail "Refusing symlink modules.conf: $modules_conf"
    [ -f "$modules_conf" ] || fail "Refusing non-regular modules.conf: $modules_conf"
    has_begin=0; has_end=0
    grep -Fqx "$begin_marker" "$modules_conf" && has_begin=1 || true
    grep -Fqx "$end_marker" "$modules_conf" && has_end=1 || true
    if [ "$has_begin" = 1 ] || [ "$has_end" = 1 ]; then
        [ "$has_begin" = 1 ] && [ "$has_end" = 1 ] || fail 'Incomplete managed block in modules.conf.'
        awk -v b="$begin_marker" -v e="$end_marker" '
            $0 == b { begins++; if (state != 0) bad=1; state=1; next }
            $0 == e { ends++; if (state != 1 || entries != 2) bad=1; state=2; next }
            state == 1 {
                entries++
                if (entries == 1 && $0 != "blacklist crypto_hw_eip93") bad=1
                if (entries == 2 && $0 != "blacklist ksmbd") bad=1
                next
            }
            END { if (begins != 1 || ends != 1 || state != 2 || bad) exit 1 }
        ' "$modules_conf" || fail 'Unrecognized managed block in modules.conf.'
    fi
fi

active=0
is_loaded crypto_hw_eip93 && active=1 || true
is_loaded ksmbd && active=1 || true
autoload_active=0
for spec in "$eip_file:crypto_hw_eip93:crypto-hw-eip93" "$ksmbd_file:ksmbd:ksmbd"; do
    file=${spec%%:*}; rest=${spec#*:}; module=${rest%%:*}; alias=${rest#*:}
    [ -f "$file" ] || continue
    if awk -v m="$module" -v a="$alias" '
        /^[[:space:]]*#/ || /^[[:space:]]*$/ { next }
        { if ($1 == m || $1 == a) found=1 }
        END { exit !found }
    ' "$file"; then autoload_active=1; fi
done
block_present=0
if [ -f "$modules_conf" ] && [ "${has_begin:-0}" = 1 ] && [ "${has_end:-0}" = 1 ]; then
    block_present=1
fi

if [ "$mode" = --check-only ]; then
    if [ "$active" = 1 ]; then
        echo 'PROFILE_STAGE_REQUIRED: a target module is active; clean reboot required after staging.'
        exit 3
    fi
    if [ "$autoload_active" = 1 ] || [ "$block_present" = 0 ]; then echo 'PROFILE_STAGE_REQUIRED'; else echo 'PROFILE_READY'; fi
    exit 0
fi

# The installer must pass this explicit assertion only after its SMB backend
# classifier confirms a pristine router with no existing KSMBD shares/users.
[ "$mode" = --stage-fresh-confirmed ] || usage
[ ! -L "$backup_root" ] || fail "Refusing symlink backup directory: $backup_root"
mkdir -p "$backup_root"
[ ! -L "$backup_root" ] || fail "Refusing symlink backup directory: $backup_root"
[ -d "$backup_root" ] || fail "Backup path is not a directory: $backup_root"
changes=0
[ "$autoload_active" = 0 ] && [ "$block_present" = 1 ] || changes=1

backup=
if [ "$changes" = 1 ]; then
    backup="$(mktemp -d "$backup_root/mynas-crypto-profile.XXXXXX")" || fail 'Could not create a unique profile backup.'
    chmod 700 "$backup"
    for file in "$eip_file" "$ksmbd_file" "$modules_conf"; do
        [ -e "$file" ] || continue
        [ ! -L "$file" ] || fail "Refusing symlink during backup: $file"
        case "$file" in
            "$eip_file") name=09-crypto-hw-eip93 ;;
            "$ksmbd_file") name=41-fs-ksmbd ;;
            *) name=modules.conf ;;
        esac
        cp -p "$file" "$backup/$name"
    done
fi

stage_autoload() {
    file="$1"; module="$2"; alias="$3"; slot="$4"
    [ -f "$file" ] || return 0
    if ! awk -v m="$module" -v a="$alias" '
        /^[[:space:]]*#/ || /^[[:space:]]*$/ { next }
        { if ($1 == m || $1 == a) found=1 }
        END { exit !found }
    ' "$file"; then return 0; fi
    tmp="$(mktemp "$file.mynas-new.XXXXXX")" || fail "Could not create atomic stage file: $file"
    case "$slot" in eip) stage_temp_eip="$tmp";; ksmbd) stage_temp_ksmbd="$tmp";; esac
    awk -v m="$module" -v a="$alias" '
        /^[[:space:]]*#/ || /^[[:space:]]*$/ { print; next }
        { if ($1 == m || $1 == a) print "# My Nas software-AES profile: " $0; else print }
    ' "$file" > "$tmp" || fail "Could not stage autoload file: $file"
    chmod 644 "$tmp"
    mv -f "$tmp" "$file"
}

stage_autoload "$eip_file" crypto_hw_eip93 crypto-hw-eip93 eip
stage_autoload "$ksmbd_file" ksmbd ksmbd ksmbd
if [ "$block_present" = 0 ]; then
    stage_temp_conf="$(mktemp "$modules_conf.mynas-new.XXXXXX")" || fail 'Could not create atomic modules.conf stage file.'
    if [ -f "$modules_conf" ]; then cat "$modules_conf" > "$stage_temp_conf"; fi
    {
        printf '\n%s\n' "$begin_marker"
        printf '%s\n' 'blacklist crypto_hw_eip93' 'blacklist ksmbd' "$end_marker"
    } >> "$stage_temp_conf"
    chmod 644 "$stage_temp_conf"
    mv -f "$stage_temp_conf" "$modules_conf"
fi

echo "PROFILE_STAGED${backup:+: original files saved at $backup}"
if [ "$active" = 1 ]; then
    echo 'REBOOT_REQUIRED: target kernel module is active. Reboot cleanly, then rerun the installer.'
    exit 3
fi
echo 'PROFILE_READY: module autoload is disabled and modules.conf blacklist is installed.'
