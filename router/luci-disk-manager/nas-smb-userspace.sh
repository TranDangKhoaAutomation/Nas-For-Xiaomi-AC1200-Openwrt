#!/bin/sh
# My Nas — Copyright (c) Trần Đăng Khoa.
# Sourced by the existing ksmbd init to retain LuCI, disk and account integration.
nas_smb_start_userspace() {
    local network device interfaces='127.0.0.1' directory overlay4 overlay6
    [ -x /usr/sbin/smbd ] && [ -x /usr/bin/testparm ] || return 1
    for directory in /etc/nas-smb /etc/nas-smb/private /var/etc/nas-smb \
        /var/lib/nas-smb /var/cache/nas-smb /var/lock/nas-smb /var/run/nas-smb /var/run/nas-smb/ncalrpc; do
        [ ! -L "$directory" ] || return 1
        mkdir -p "$directory" || return 1
        chmod 700 "$directory" || return 1
    done
    . /lib/functions/network.sh
    config_load ksmbd
    local section
    nas_smb_get_interfaces() { config_get network "$1" interface lan; }
    config_foreach nas_smb_get_interfaces globals
    for section in ${network:-lan}; do
        network_get_device device "$section" || continue
        interfaces="$interfaces $device"
    done
    # Samba ignores non-broadcast TUN devices when only their name is supplied.
    # Synthetic masks keep Samba from reusing the rejected TUN descriptor.
    # Sockets still bind exact host addresses; kernel routes are never changed.
    overlay4="$(ip -4 addr show dev tailscale0 2>/dev/null | awk '$1=="inet" {split($2,a,"/"); printf "%s/0.0.0.0 ", a[1]}')"
    overlay6="$(ip -6 addr show dev tailscale0 scope global 2>/dev/null | awk '$1=="inet6" {split($2,a,"/"); printf "%s/0:0:0:0:0:0:0:0 ", a[1]}')"
    NAS_SMB_INTERFACES="$interfaces $overlay4 $overlay6" /usr/bin/ucode /usr/sbin/nas-smb-userspace.uc || return 1
    /usr/bin/testparm -s /var/etc/nas-smb/smb.conf >/dev/null 2>&1 || return 1
    procd_open_instance
    procd_set_param command /usr/sbin/smbd -F -s /var/etc/nas-smb/smb.conf
    procd_set_param file /var/etc/nas-smb/smb.conf /etc/nas-smb/smbpasswd
    procd_set_param respawn 3600 5 3
    procd_set_param term_timeout 30
    procd_set_param stdout 1
    procd_set_param stderr 1
    procd_set_param limits nofile=4096 core=0
    procd_add_mdns smb tcp 445 daemon=samba
    procd_close_instance
}
