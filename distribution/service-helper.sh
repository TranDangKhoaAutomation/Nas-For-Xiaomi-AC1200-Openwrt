# Starting OpenWrt Tailscale while it is already running can execute its cleanup
# path and interrupt the very connection used to install this bundle.
nas_start_if_stopped() {
    "$1" enable
    if [ -n "${2:-}" ] && pidof "$2" >/dev/null 2>&1; then return 0; fi
    if "$1" status >/dev/null 2>&1; then return 0; fi
    "$1" start
}

# The stock 256 MB MT7621 profile allows 1 MiB I/O. Smaller read/write
# responses completed the remote Windows copy checks without send timeouts.
# Keep transaction limits, low-memory profiles and security settings intact.
nas_tune_ksmbd_remote_io() {
    NAS_KSMBD_IO_CHANGED=0
    local nas_init="${1:-/etc/init.d/ksmbd}" nas_tmp
    if [ ! -f "$nas_init" ] || [ -L "$nas_init" ]; then
        echo 'KSMBD_IO_SKIPPED: unexpected init script; inspect before tuning.' >&2
        return 0
    fi
    if [ "$(grep -F -c 'smb2 max read = 256K' "$nas_init")" = 1 ] &&
       [ "$(grep -F -c 'smb2 max write = 256K' "$nas_init")" = 1 ]; then return 0; fi
    if ! grep -Fq 'elif [ "$ramsize" -lt 262146 ];then' "$nas_init" ||
       [ "$(grep -F -c 'smb2 max read = 1M' "$nas_init")" != 1 ] ||
       [ "$(grep -F -c 'smb2 max write = 1M' "$nas_init")" != 1 ]; then
        echo 'KSMBD_IO_SKIPPED: custom init profile retained.' >&2
        return 0
    fi
    nas_tmp="$nas_init.mynas-io.$$"
    if ! sed 's/smb2 max read = 1M/smb2 max read = 256K/;s/smb2 max write = 1M/smb2 max write = 256K/' "$nas_init" > "$nas_tmp"; then
        rm -f "$nas_tmp"
        return 1
    fi
    if ! sh -n "$nas_tmp" || ! chmod 755 "$nas_tmp" || ! mv "$nas_tmp" "$nas_init"; then
        rm -f "$nas_tmp"
        return 1
    fi
    NAS_KSMBD_IO_CHANGED=1
}
