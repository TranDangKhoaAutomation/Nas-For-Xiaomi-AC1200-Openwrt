#!/bin/sh
# Select a safe SMB backend for My Nas. This helper never stops, unloads or
# restarts an SMB service and never migrates an existing SMB configuration.
set -eu
umask 077

ROOT="${NAS_SMB_BOOTSTRAP_ROOT:-}"
root_path() { printf '%s%s' "$ROOT" "$1"; }
cfg_get() { uci -q get "$1" 2>/dev/null || true; }
has_smb_accounts() {
    local db
    db="$(root_path /etc/ksmbd/ksmbdpwd.db)"
    [ -s "$db" ]
}
has_ambiguous_ksmbd_db() {
    local dir db
    dir="$(root_path /etc/ksmbd)"
    db="$dir/ksmbdpwd.db"
    [ ! -L "$dir" ] && { [ ! -e "$dir" ] || [ -d "$dir" ]; } || return 0
    [ ! -L "$db" ] && { [ ! -e "$db" ] || [ -f "$db" ]; } || return 0
    return 1
}
has_enabled_shares() {
    local listing section enabled
    listing="$(uci -q show ksmbd 2>/dev/null || true)"
    [ -n "$listing" ] || return 1
    for section in $(printf '%s\n' "$listing" | sed -n "s/^ksmbd\.\([^.=]*\)=share$/\1/p"); do
        [ -n "$section" ] || continue
        enabled="$(cfg_get "ksmbd.$section.enabled")"
        [ "$enabled" = 0 ] || return 0
    done
    return 1
}
has_enabled_samba_shares() {
    local listing section enabled
    listing="$(uci -q show samba4 2>/dev/null || true)"
    [ -n "$listing" ] || return 1
    for section in $(printf '%s\n' "$listing" | sed -n "s/^samba4\.\([^.=]*\)=\(sambashare\|share\)$/\1/p"); do
        [ -n "$section" ] || continue
        enabled="$(cfg_get "samba4.$section.enabled")"
        case "$enabled" in 0|no|false|off) continue ;; esac
        return 0
    done
    return 1
}
has_custom_samba_shares() {
    local config
    config="$(root_path /etc/samba/smb.conf)"
    [ -s "$config" ] || return 1
    awk '
      /^[[:space:]]*[#;]/ { next }
      /^[[:space:]]*include[[:space:]]*=/ { found=1 }
      /^[[:space:]]*\[[^]]+\][[:space:]]*$/ {
        name=$0; sub(/^[[:space:]]*\[/,"",name); sub(/\][[:space:]]*$/,"",name)
        if (tolower(name)!="global") found=1
      }
      END { exit !found }
    ' "$config"
}
has_samba_accounts() {
    local path
    for path in \
        /etc/samba/smbpasswd \
        /etc/samba/private/passdb.tdb \
        /var/lib/samba/private/passdb.tdb \
        /var/lib/samba/private/secrets.tdb \
        /etc/nas-smb/smbpasswd \
        /etc/nas-smb/private/passdb.tdb; do
        [ ! -s "$(root_path "$path")" ] || return 0
    done
    return 1
}
samba_active() { pidof smbd >/dev/null 2>&1; }
other_smb_listener() {
    local table
    for table in /proc/net/tcp /proc/net/tcp6; do
        table="$(root_path "$table")"
        [ -r "$table" ] || continue
        awk '$2 ~ /:01BD$/ && $4 == "0A" { found=1 } END { exit !found }' "$table" && return 0
    done
    return 1
}
nas_config_path() { printf '%s' "$(root_path /etc/config/nas_disks)"; }
validate_nas_config_path() {
    local config
    config="$(nas_config_path)"
    [ ! -L "$config" ] || { echo 'ERROR: nas_disks config is a symlink; refusing fresh classification.' >&2; return 2; }
    [ ! -e "$config" ] || [ -f "$config" ] || { echo 'ERROR: nas_disks config is not a regular file.' >&2; return 2; }
}
has_existing_nas_config() { [ -f "$(nas_config_path)" ]; }
kernel_smb_active() {
    [ -d "$(root_path /sys/module/ksmbd)" ] && return 0
    if [ -n "$ROOT" ]; then
        [ -r "$(root_path /proc/ksmbd.mountd)" ]
    else
        pidof ksmbd.mountd >/dev/null 2>&1
    fi
}
plan() {
    local backend pending
    validate_nas_config_path || return $?
    if has_existing_nas_config; then
        backend="$(cfg_get nas_disks.smb.backend)"
        case "$backend" in
            samba4) printf '%s\n' configured-samba ;;
            ksmbd) printf '%s\n' configured-ksmbd ;;
            '') printf '%s\n' legacy-ksmbd ;;
            *) echo 'ERROR: unknown configured SMB backend; inspect it manually.' >&2; return 2 ;;
        esac
        return 0
    fi

    pending="$(uci -q changes nas_disks 2>/dev/null || true)"
    [ -z "$pending" ] || {
        echo 'ERROR: staged nas_disks UCI changes exist without the config file; refusing fresh bootstrap.' >&2; return 2;
    }

    if has_ambiguous_ksmbd_db || has_smb_accounts || has_enabled_shares || has_samba_accounts || has_enabled_samba_shares || has_custom_samba_shares || samba_active; then
        echo 'ERROR: pre-existing SMB accounts, shares or server process exist without NAS backend configuration; refusing automatic migration.' >&2
        return 2
    fi
    validate_fresh_identity || return $?
    printf '%s\n' fresh-samba
    if kernel_smb_active; then
        echo 'STAGE_REBOOT: pristine SMB state, but kernel SMB is active; no service was stopped and no NAS config was changed.' >&2
        return 3
    fi
    if other_smb_listener; then
        echo 'ERROR: an unidentified SMB listener owns port 445 without NAS backend configuration; refusing automatic migration.' >&2
        return 2
    fi
}

stage_boot() {
    local status planned rcdir backup link target had_links=0
    planned="$(plan 2>/dev/null)" || status=$?
    status="${status:-0}"
    [ "$planned" = fresh-samba ] && { [ "$status" -eq 0 ] || [ "$status" -eq 3 ]; } || {
        echo 'ERROR: boot staging is only valid for pristine SMB state.' >&2; return 2;
    }
    rcdir="$(root_path /etc/rc.d)"
    for link in "$rcdir"/[SK][0-9][0-9]ksmbd; do
        [ -L "$link" ] || continue
        target="$(readlink "$link")"
        [ "$target" = ../init.d/ksmbd ] || {
            echo "ERROR: unexpected KSMBD boot link target at $link; refusing to change it." >&2; return 2;
        }
        had_links=1
    done
    if [ "$had_links" = 1 ]; then
        backup="$(root_path /root)/mynas-smb-bootstrap-$(date +%s)-$$"
        mkdir "$backup" 2>/dev/null || { echo 'ERROR: cannot create unique backup for SMB boot links.' >&2; return 2; }
        chmod 700 "$backup" || return 2
        for link in "$rcdir"/[SK][0-9][0-9]ksmbd; do
            [ -L "$link" ] || continue
            printf '%s\t%s\n' "$link" ../init.d/ksmbd >> "$backup/rc-links.tsv" || return 2
        done
        chmod 600 "$backup/rc-links.tsv" || return 2
        # Remove only known rc.common links. Never execute an init script,
        # stop the live service, unload its module or reboot the device.
        for link in "$rcdir"/[SK][0-9][0-9]ksmbd; do
            [ -L "$link" ] || continue
            [ "$(readlink "$link")" = ../init.d/ksmbd ] || return 2
            rm -f "$link" || return 2
        done
        echo "STAGE_REBOOT_READY: owned KSMBD boot links removed; prior targets recorded in $backup. No service was stopped."
    else
        echo 'STAGE_REBOOT_READY: no owned KSMBD boot links needed removal. No service was stopped.'
    fi
    return "$status"
}

group_uid_1000() { awk -F: '$3 == 1000 { print $1; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/group)"; }
user_uid_1000() { awk -F: '$3 == 1000 { print $1; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/passwd)"; }
validate_fresh_identity() {
    local group_name user_name group_line user_attrs user_pw shadow_line
    group_name="$(group_uid_1000 2>/dev/null || true)"
    user_name="$(user_uid_1000 2>/dev/null || true)"
    group_line="$(awk -F: '$1 == "khoanas_data" { print $3; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/group)" 2>/dev/null || true)"
    user_attrs="$(awk -F: '$1 == "mynas_data" { print $3 ":" $4 ":" $6 ":" $7; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/passwd)" 2>/dev/null || true)"
    user_pw="$(awk -F: '$1 == "mynas_data" { print $2; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/passwd)" 2>/dev/null || true)"
    [ -z "$group_name" ] || [ "$group_name" = khoanas_data ] || {
        echo 'ERROR: UID/GID 1000 is already assigned to an unrelated account or group.' >&2; return 2;
    }
    [ -z "$group_line" ] || [ "$group_line" = 1000 ] || {
        echo 'ERROR: khoanas_data exists with a different GID; refusing to change it.' >&2; return 2;
    }
    [ -z "$user_name" ] || [ "$user_name" = mynas_data ] || {
        echo 'ERROR: UID 1000 is already assigned to an unrelated user.' >&2; return 2;
    }
    [ -z "$user_attrs" ] || [ "$user_attrs" = '1000:1000:/var/empty:/bin/false' ] || {
        echo 'ERROR: mynas_data exists with unexpected identity attributes; refusing to reuse or modify it.' >&2; return 2;
    }
    if [ -e "$(root_path /etc/shadow)" ]; then
        shadow_line="$(awk -F: '$1 == "mynas_data" { print $2; found=1 } END { if (!found) exit 1 }' "$(root_path /etc/shadow)" 2>/dev/null || true)"
        if [ -n "$shadow_line" ] && [ -z "$user_attrs" ]; then
            echo 'ERROR: mynas_data has a shadow entry without a passwd identity.' >&2; return 2
        fi
        if [ -n "$user_attrs" ]; then
            case "$shadow_line" in
                '*'|'!'*) ;;
                *) echo 'ERROR: existing mynas_data account is not known to be locked.' >&2; return 2 ;;
            esac
        fi
    elif [ -n "$user_attrs" ]; then
        case "$user_pw" in
            '*'|'!'*) ;;
            *) echo 'ERROR: cannot prove existing mynas_data is locked without shadow state.' >&2; return 2 ;;
        esac
    fi
}

prepare_empty_account_db() {
    local dbdir db owner links ls_bin
    ls_bin="${NAS_SMB_LS_BIN:-ls}"
    dbdir="$(root_path /etc/ksmbd)"
    db="$dbdir/ksmbdpwd.db"
    if [ -L "$dbdir" ]; then echo 'ERROR: KSMBD account directory is a symlink.' >&2; return 2; fi
    if [ ! -e "$dbdir" ]; then mkdir "$dbdir" || return 2; fi
    [ -d "$dbdir" ] || { echo 'ERROR: KSMBD account directory is not a directory.' >&2; return 2; }
    owner="$("$ls_bin" -ldn "$dbdir" 2>/dev/null | awk 'NR == 1 { print $3 }')"
    [ "$owner" = 0 ] || { echo 'ERROR: KSMBD account directory is not root-owned.' >&2; return 2; }
    chmod 700 "$dbdir" || return 2
    [ ! -L "$db" ] || { echo 'ERROR: KSMBD account database is a symlink.' >&2; return 2; }
    if [ -e "$db" ]; then
        [ -f "$db" ] || { echo 'ERROR: KSMBD account database is not a regular file.' >&2; return 2; }
        [ ! -s "$db" ] || { echo 'ERROR: KSMBD account database is nonempty without NAS backend configuration.' >&2; return 2; }
        links="$("$ls_bin" -ln "$db" 2>/dev/null | awk 'NR == 1 { print $2 }')"
        [ "$links" = 1 ] || { echo 'ERROR: KSMBD account database has unexpected hard links.' >&2; return 2; }
    else
        (set -C; : > "$db") || { echo 'ERROR: cannot create empty KSMBD account database.' >&2; return 2; }
    fi
    owner="$("$ls_bin" -ln "$db" 2>/dev/null | awk 'NR == 1 { print $3 }')"
    [ "$owner" = 0 ] || { echo 'ERROR: KSMBD account database is not root-owned.' >&2; return 2; }
    chmod 600 "$db" || return 2
}

new_config_inode() {
    ls -idn "$1" 2>/dev/null | awk 'NR == 1 { print $1 }'
}
remove_owned_empty_config() {
    local path="$1" inode="$2" current
    [ -n "$inode" ] || return 0
    [ -f "$path" ] && [ ! -L "$path" ] && [ ! -s "$path" ] || return 0
    current="$(new_config_inode "$path")"
    [ -n "$current" ] && [ "$current" = "$inode" ] || return 0
    rm -f "$path"
}

apply_fresh() {
    local current group_name config created_config config_inode temp_uciconfig temp_ucisave
    current="$(plan)" || return $?
    [ "$current" = fresh-samba ] || {
        echo "ERROR: fresh bootstrap no longer applies (plan=$current)." >&2; return 2;
    }
    validate_fresh_identity || return $?
    prepare_empty_account_db || return $?
    command -v groupadd >/dev/null 2>&1 || { echo 'ERROR: groupadd is required.' >&2; return 2; }
    command -v useradd >/dev/null 2>&1 || { echo 'ERROR: useradd is required.' >&2; return 2; }
    if [ -z "$(group_uid_1000 2>/dev/null || true)" ]; then
        groupadd -g 1000 khoanas_data || { echo 'ERROR: cannot create khoanas_data GID 1000.' >&2; return 2; }
    fi
    # Invalid password marker and /bin/false keep this dedicated data owner
    # locked; it is not an SMB login and receives no generated credentials.
    if [ -z "$(user_uid_1000 2>/dev/null || true)" ]; then
        useradd -r -M -N -u 1000 -g 1000 -d /var/empty -s /bin/false -p '*' -c 'My Nas data owner' mynas_data || {
            echo 'ERROR: cannot create the locked My Nas data owner.' >&2; return 2;
        }
    fi
    config="$(nas_config_path)"
    if [ ! -e "$config" ]; then
        (set -C; : > "$config") || { echo 'ERROR: cannot create nas_disks config safely.' >&2; return 2; }
        created_config=1
        config_inode="$(new_config_inode "$config")"
        [ -n "$config_inode" ] || { remove_owned_empty_config "$config" "$config_inode"; return 2; }
        chmod 600 "$config" || {
            remove_owned_empty_config "$config" "$config_inode"
            return 2
        }
    else
        echo 'ERROR: fresh NAS config appeared during bootstrap; refusing to overwrite it.' >&2
        return 2
    fi

    # Keep UCI edits isolated from the global save directory. This avoids
    # committing unrelated staged settings and lets failures discard only
    # this helper's private staged tree.
    temp_uciconfig="$(mktemp -d "$(root_path /tmp)/mynas-smb-uci.XXXXXX")" || { remove_owned_empty_config "$config" "$config_inode"; return 2; }
    temp_ucisave="$temp_uciconfig/save"
    mkdir "$temp_ucisave" || { rm -rf "$temp_uciconfig"; remove_owned_empty_config "$config" "$config_inode"; return 2; }
    if ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" set nas_disks.smb=service ||
        ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" set nas_disks.smb.backend=samba4 ||
        ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" set nas_disks.smb.data_user=mynas_data ||
        ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" set nas_disks.smb.setup_pending=1 ||
        ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" set nas_disks.smb.crypto_profile=software-aes ||
        ! uci -c "$(root_path /etc/config)" -t "$temp_ucisave" commit nas_disks; then
        rm -rf "$temp_uciconfig"
        remove_owned_empty_config "$config" "$config_inode"
        echo 'ERROR: isolated UCI update failed; fresh config creation was rolled back.' >&2
        return 2
    fi
    rm -rf "$temp_uciconfig"
    echo 'FRESH_SAMBA_CONFIGURED: no SMB login or share was created; configure those in LuCI.'
}

case "${1:-}" in
    plan) [ "$#" -eq 1 ] || exit 2; plan ;;
    stage-boot) [ "$#" -eq 1 ] || exit 2; stage_boot ;;
    apply-fresh) [ "$#" -eq 1 ] || exit 2; apply_fresh ;;
    *) echo "Usage: $0 {plan|apply-fresh}" >&2; exit 2 ;;
esac
