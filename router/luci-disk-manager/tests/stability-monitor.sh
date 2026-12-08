#!/bin/sh
# Read-only NAS stability observer. No recovery or system changes are performed.

nas_monitor_boot_id() { cat "${NAS_MON_BOOT_ID:-/proc/sys/kernel/random/boot_id}" 2>/dev/null; }
nas_monitor_uptime() { awk '{print int($1)}' "${NAS_MON_UPTIME:-/proc/uptime}" 2>/dev/null; }

nas_monitor_check_logs() {
    local text
    if [ -n "${NAS_MON_LOG_FILE:-}" ]; then
        text=$(cat "$NAS_MON_LOG_FILE" 2>/dev/null) || { echo LOG_READ_ERROR; return; }
    else
        text=$(dmesg 2>/dev/null) || { echo LOG_READ_ERROR; return; }
    fi
    printf '%s\n' "$text" | grep -Eiq '(^|[^[:alpha:]])(rcu[^[:cntrl:]]*(stall|hung|starv|timer|wake)|starv[^[:cntrl:]]*rcu|timer[^[:cntrl:]]*(wake|handle)[^[:cntrl:]]*rcu|oops|kernel panic|soft lockup|hard lockup|watchdog:.*lockup|out of memory|oom-kill|I/O error|Buffer I/O|critical medium error|device offline|USB disconnect|USB device[^[:cntrl:]]*reset|reset (high|full|super)-?speed USB device|ntfs[^[:cntrl:]]*(fail|corrupt|error)|failed[^[:cntrl:]]*ntfs|corrupt[^[:cntrl:]]*ntfs)' && echo KERNEL_ERROR || echo clear
}

nas_monitor_service_state() {
    local snapshot running
    snapshot="$(ubus call service list '{"name":"ksmbd"}' 2>/dev/null)" || { echo unknown; return; }
    running="$(printf '%s' "$snapshot" | jsonfilter -e '@.ksmbd.instances.*.running' 2>/dev/null)"
    [ "$running" = true ] && echo running || { [ "$running" = false ] && echo stopped || echo unknown; }
}

nas_monitor_guard_state() {
    NAS_SERVICE_GUARD_LIBRARY=1
    . "${NAS_MON_GUARD:-/usr/sbin/nas-service-guard}" || { echo unknown; return; }
    nas_guard_bind_state
}

nas_monitor_modules() {
    local modules
    modules=$(cat "${NAS_MON_MODULES:-/proc/modules}" 2>/dev/null) || { echo MODULE_READ_ERROR; return; }
    if printf '%s\n' "$modules" | awk '$1=="ksmbd" || $1=="crypto_hw_eip93" {found=1} END {exit !found}'; then echo forbidden; else echo absent; fi
}

nas_monitor_mount_state() {
    local target mounts options
    target=$1
    mounts=${NAS_MON_MOUNTS:-/proc/mounts}
    options=$(awk -v t="$target" '$2==t {print $4; found=1} END {if(!found) exit 1}' "$mounts" 2>/dev/null) || { echo missing; return; }
    case ",$options," in *,rw,*) echo rw;; *) echo ro;; esac
}

nas_monitor_sample() {
    local expected=$1 targets=$2 boot up service binding modules logs target state reasons now
    boot=$(nas_monitor_boot_id); up=$(nas_monitor_uptime)
    case "$boot" in ''|*[!A-Fa-f0-9-]*) boot=ERROR;; esac
    case "$up" in ''|*[!0-9]*) up=ERROR;; esac
    service=$(nas_monitor_service_state); binding=$(nas_monitor_guard_state); modules=$(nas_monitor_modules); logs=$(nas_monitor_check_logs)
    reasons=
    [ "$boot" = "$expected" ] || reasons=${reasons:+$reasons,}BOOT_ID_MISMATCH
    [ "$up" != ERROR ] || reasons=${reasons:+$reasons,}UPTIME_ERROR
    [ "$service" = running ] || reasons=${reasons:+$reasons,}SMB_$service
    [ "$binding" = ready ] || reasons=${reasons:+$reasons,}TS_BINDING_$binding
    [ "$modules" = absent ] || reasons=${reasons:+$reasons,}FORBIDDEN_MODULES
    [ "$logs" = clear ] || reasons=${reasons:+$reasons,}KERNEL_$logs
    for target in $targets; do
        state=$(nas_monitor_mount_state "$target")
        [ "$state" = rw ] || reasons=${reasons:+$reasons,}MOUNT_${target#/}_$state
    done
    [ -n "$reasons" ] || reasons=OK
    now=${up:-ERROR}
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$now" "$boot" "$service" "$binding" "$modules" "$logs" "$reasons"
}

nas_monitor_run() {
    local duration=$1 interval=$2 out=$3 expected=$4 targets=$5 start previous uptime elapsed gap maxgap maxallowed status reason
    case "$duration:$interval" in *[!0-9:]*|:*|*:) return 2;; esac
    [ "$duration" -gt 0 ] && [ "$interval" -gt 0 ] || return 2
    [ -d "$out" ] && [ ! -L "$out" ] && [ -w "$out" ] || return 2
    [ -n "$expected" ] && [ -n "$targets" ] || return 2
    for target in $targets; do case "$target" in /*) ;; *) return 2;; esac; done
    [ ! -e "$out/samples.tsv" ] && [ ! -L "$out/samples.tsv" ] &&
        [ ! -e "$out/status.txt" ] && [ ! -L "$out/status.txt" ] || return 2
    umask 077
    printf 'uptime\tboot_id\tsmb\ttailscale_binding\tmodules\tkernel_logs\treason\n' > "$out/samples.tsv" || return 2
    start=$(nas_monitor_uptime); case "$start" in ''|*[!0-9]*) return 2;; esac
    previous=$start; maxgap=0; maxallowed=$((interval+120)); reason=OK
    while :; do
        local row current currentreason
        row=$(nas_monitor_sample "$expected" "$targets")
        printf '%s\n' "$row" >> "$out/samples.tsv" || return 2
        current=$(printf '%s\n' "$row" | cut -f1)
        currentreason=$(printf '%s\n' "$row" | cut -f7)
        case "$current" in ''|*[!0-9]*) reason=UPTIME_ERROR; break;; esac
        gap=$((current-previous)); [ "$gap" -ge 0 ] || { reason=UPTIME_REVERSED; break; }
        [ "$gap" -le "$maxgap" ] || maxgap=$gap
        previous=$current; elapsed=$((current-start))
        [ "$gap" -le "$maxallowed" ] || { reason=SAMPLE_GAP_EXCEEDED; break; }
        if [ "$currentreason" != OK ]; then reason=$currentreason; break; fi
        [ "$elapsed" -lt "$duration" ] || { reason=COMPLETE; break; }
        sleep "$interval"
    done
    elapsed=$((previous-start))
    status=FAIL; [ "$reason" = COMPLETE ] && status=PASS
    printf 'status=%s\nreason=%s\nexpected_boot_id=%s\nobserved_seconds=%s\nmax_sample_gap_seconds=%s\n' "$status" "$reason" "$expected" "$elapsed" "$maxgap" > "$out/status.txt" || return 1
    [ "$status" = PASS ]
}

if [ "${NAS_STABILITY_MONITOR_LIBRARY:-0}" != 1 ]; then
    if [ "$#" -lt 5 ]; then echo "usage: $0 duration_seconds interval_seconds existing_output_dir expected_boot_id target_mount [target_mount ...]" >&2; exit 2; fi
    duration=$1; interval=$2; out=$3; expected=$4; shift 4
    nas_monitor_run "$duration" "$interval" "$out" "$expected" "$*"
fi
