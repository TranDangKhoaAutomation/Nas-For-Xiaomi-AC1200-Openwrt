#!/bin/sh
# Install the complete NAS integration without importing device secrets.
set -eu
umask 077
DIR="$(CDPATH= cd -P "$(dirname "$0")" && pwd)"
cd "$DIR"
fail() { echo "ERROR: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail 'Run as root on OpenWrt.'
[ -r /etc/openwrt_release ] || fail 'OpenWrt is required.'
. /etc/openwrt_release
[ "${DISTRIB_RELEASE:-}" = 25.12.6 ] || fail 'This build requires OpenWrt 25.12.6. No firmware was changed.'
[ "${DISTRIB_TARGET:-}" = ramips/mt7621 ] || fail 'This build requires ramips/mt7621.'
[ "$(uname -r)" = 6.12.112 ] || fail 'Kernel mismatch: do not force the bundled kernel module.'
sha256sum -c SHA256SUMS >/dev/null || fail 'Bundle checksum mismatch.'
case "${1:-}" in ''|--check-only) ;; *) fail 'Usage: sh install.sh [--check-only]';; esac
[ "$#" -le 1 ] || fail 'Usage: sh install.sh [--check-only]'
command -v flock >/dev/null 2>&1 || fail 'This OpenWrt build requires BusyBox flock support for NAS service supervision.'

# Classify before installing packages or changing identities. An existing NAS
# configuration, including a legacy one without a backend, is never migrated.
if install_profile="$(sh "$DIR/smb-bootstrap.sh" plan)"; then profile_status=0;
else profile_status=$?; fi
case "$profile_status" in 0|3) ;; *) fail 'Existing SMB state needs review; nothing was migrated.';; esac
fresh=0
case "$install_profile" in
    fresh-samba) fresh=1; smb_backend=samba4 ;;
    configured-samba) smb_backend=samba4 ;;
    configured-ksmbd|legacy-ksmbd) smb_backend=ksmbd ;;
    *) fail 'Unrecognized SMB installation plan.' ;;
esac
if [ "$fresh" = 0 ] && [ "$smb_backend" = samba4 ]; then
    [ ! -d /sys/module/ksmbd ] || fail 'Kernel SMB is loaded. Complete the staged clean reboot before updating userspace SMB.'
    pidof ksmbd.mountd >/dev/null 2>&1 && fail 'Complete the staged userspace SMB reboot before running this installer.'
fi
crypto_status=0
if [ "$fresh" = 1 ]; then
    if sh "$DIR/crypto-profile.sh" --check-only; then :; else crypto_status=$?; fi
    case "$crypto_status" in 0|3) ;; *) fail 'The fresh boot profile needs inspection.';; esac
fi

common_packages='block-mount cryptsetup lvm2 jsonfilter rpcd-mod-ucode ucode-mod-digest shadow-useradd kmod-fs-ntfs3 kmod-usb-storage kmod-usb-xhci-hcd kmod-usb-xhci-mtk kmod-usb3 tailscale luci-app-tailscale-community luci-i18n-base-vi'
compat_packages='ksmbd-server luci-app-ksmbd kmod-fs-ksmbd luci-i18n-ksmbd-vi'
[ -d /usr/share/luci/menu.d ] || common_packages="$common_packages luci"
need_group=0
awk -F: '$3==1000 { found=1 } END { exit !found }' /etc/group || need_group=1
if { [ "$need_group" = 1 ] || [ "$fresh" = 1 ]; } && ! command -v groupadd >/dev/null 2>&1; then
    common_packages="$common_packages shadow-groupadd"
fi
missing_common=''
missing_compat=''
for pkg in $common_packages; do apk info -e "$pkg" >/dev/null 2>&1 || missing_common="$missing_common $pkg"; done
for pkg in $compat_packages; do apk info -e "$pkg" >/dev/null 2>&1 || missing_compat="$missing_compat $pkg"; done
userspace_missing=0
if [ "$smb_backend" = samba4 ]; then apk info -e samba4-server >/dev/null 2>&1 || userspace_missing=1; fi

echo "OpenWrt $DISTRIB_RELEASE / $DISTRIB_TARGET / $(uname -r)"
echo "SMB plan: $install_profile"
echo "Missing common packages:${missing_common:- none}"
echo "Missing SMB compatibility packages:${missing_compat:- none}"
[ "$userspace_missing" = 0 ] || echo 'Missing selected SMB backend: samba4-server'
if [ "${1:-}" = --check-only ]; then
    if [ "$profile_status" = 3 ] || [ "$crypto_status" = 3 ]; then
        echo 'CHECK_REBOOT_REQUIRED: a pristine boot profile must be staged; no files or services were changed.'
        exit 3
    fi
    echo 'CHECK_OK: no configuration, account or disk was changed.'
    exit 0
fi
mkdir /var/lock/khoanas-install.lock 2>/dev/null || fail 'Another installer is running.'
trap 'rmdir /var/lock/khoanas-install.lock 2>/dev/null || true' EXIT HUP INT TERM

stage_fresh_profile() {
    local staged_status boot_status
    if sh "$DIR/crypto-profile.sh" --stage-fresh-confirmed; then staged_status=0; else staged_status=$?; fi
    case "$staged_status" in 0|3) ;; *) fail 'Could not stage the fresh software-AES boot profile.';; esac
    if [ "$staged_status" = 3 ] || [ "$profile_status" = 3 ]; then
        if sh "$DIR/smb-bootstrap.sh" stage-boot; then boot_status=0; else boot_status=$?; fi
        case "$boot_status" in 0|3) ;; *) fail 'Could not safely stage the pristine SMB boot service.';; esac
        echo 'REBOOT_REQUIRED: boot policy is staged. Reboot cleanly in LuCI, then rerun this installer. No NAS accounts, keys, mappers or mounts were changed.'
        exit 3
    fi
}
# Stage before any package post-install script can autoload a target module.
[ "$fresh" = 0 ] || stage_fresh_profile
if [ -n "$missing_common$missing_compat" ] || [ "$userspace_missing" = 1 ]; then apk update; fi
[ -z "$missing_common" ] || apk add $missing_common
if [ -n "$missing_compat" ]; then
    if [ "$smb_backend" = samba4 ]; then apk add --no-scripts $missing_compat;
    else apk add $missing_compat; fi
fi
if [ "$userspace_missing" = 1 ]; then apk add --no-scripts samba4-server; fi
if [ "$smb_backend" = samba4 ] && { [ "$userspace_missing" = 1 ] || [ "$fresh" = 1 ]; }; then
    /etc/init.d/samba4 disable
fi
# Compatibility package files may have restored their autoload entry. Disable
# it before installing the signed local dm-zero module or starting any service.
[ "$fresh" = 0 ] || stage_fresh_profile
if ! apk info -e kmod-dm-zero >/dev/null 2>&1; then
    module=payload/kmod-dm-zero-6.12.112.6.12.112-r1.apk
    echo '529230dbedb980ba65d7c0184da267fda0b403c5ed0c7f67565e2ea14dda9b10  payload/kmod-dm-zero-6.12.112.6.12.112-r1.apk' | sha256sum -c - >/dev/null || fail 'Pinned module checksum mismatch.'
    apk add --simulate --allow-untrusted "./$module"
    apk add --allow-untrusted "./$module"
fi
modprobe dm-zero
dmsetup targets | grep -q '^zero[[:space:]]' || fail 'The dm-zero target is unavailable.'
if [ "$fresh" = 1 ]; then
    # Recheck after all package scripts, still before first NAS configuration.
    stage_fresh_profile
    sh "$DIR/smb-bootstrap.sh" apply-fresh || fail 'Fresh SMB setup was not activated.'
elif [ "$need_group" = 1 ]; then groupadd -g 1000 khoanas_data; fi
backup="/root/khoanas-setup-$(date +%Y%m%d-%H%M%S)"
mkdir "$backup"
for file in /etc/config/firewall /etc/ksmbd/ksmbd.conf.template /etc/init.d/ksmbd; do
    [ ! -f "$file" ] || cp -p "$file" "$backup/$(echo "$file" | tr / _)"
done
# Preserve an existing tailnet firewall policy. A fresh install uses device-based
# rules, never a LAN reload, WAN forwarding, guest sharing or an exit node.
if [ "$(ucode "$DIR/tailnet-policy.uc")" = 0 ]; then
    uci -q get firewall.khoanas_tailnet >/dev/null && fail 'khoanas_tailnet already exists; inspect the firewall first.'
    uci set firewall.khoanas_tailnet=zone
    uci set firewall.khoanas_tailnet.name=khoanas_tailnet
    uci set firewall.khoanas_tailnet.device=tailscale0
    uci set firewall.khoanas_tailnet.input=REJECT
    uci set firewall.khoanas_tailnet.output=ACCEPT
    uci set firewall.khoanas_tailnet.forward=REJECT
    uci set firewall.khoanas_access=rule
    uci set firewall.khoanas_access.name=KhoaNAS-Tailnet-Access
    uci set firewall.khoanas_access.src=khoanas_tailnet
    uci set firewall.khoanas_access.proto=tcp
    uci set firewall.khoanas_access.dest_port='22 80 445'
    uci set firewall.khoanas_access.target=ACCEPT
    uci commit firewall
    /etc/init.d/firewall reload
fi
sharing_changed=0
if [ "$smb_backend" = ksmbd ] && ! grep -q tailscale0 /etc/ksmbd/ksmbd.conf.template; then
    grep -q '^[[:space:]]*interfaces[[:space:]]*=' /etc/ksmbd/ksmbd.conf.template || fail 'KSMBD interface template needs inspection.'
    sed -i '/^[[:space:]]*interfaces[[:space:]]*=/s/$/ tailscale0/' /etc/ksmbd/ksmbd.conf.template
    sharing_changed=1
fi
sh "$DIR/payload/luci/install.sh"
. "$DIR/service-helper.sh"
if [ "$smb_backend" = ksmbd ]; then
    nas_tune_ksmbd_remote_io || fail "Could not tune KSMBD I/O. Original init script is in $backup."
    [ "$NAS_KSMBD_IO_CHANGED" = 0 ] || sharing_changed=1
fi
# The compatibility init has already been patched by payload/luci/install.sh.
# For samba4 its start_service registers smbd, never ksmbd.mountd.
if [ "$sharing_changed" = 1 ]; then /etc/init.d/ksmbd enable; /etc/init.d/ksmbd restart;
else nas_start_if_stopped /etc/init.d/ksmbd; fi
nas_start_if_stopped /etc/init.d/tailscale tailscaled
echo "INSTALL_OK. Setup backup: $backup"
echo 'Open LuCI -> Services -> NAS. Existing disk settings, accounts and keys were preserved.'
if [ "$fresh" = 1 ]; then
    echo 'SETUP_REQUIRED: select partitions, create a private share, then add an SMB account for that share in LuCI. Sign in to Tailscale. SMB stays stopped until this configuration is valid.'
else
    echo 'Existing disk, account, backend and crypto settings were retained.'
fi
