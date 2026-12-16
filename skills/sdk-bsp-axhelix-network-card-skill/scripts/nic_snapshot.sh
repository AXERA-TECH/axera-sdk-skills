#!/bin/sh
# Read-only NIC diagnostic snapshot collector (POSIX sh / BusyBox compatible).
# Never modifies interface state, driver settings, or hardware registers.
#
# Usage:
#   sh nic_snapshot.sh <dev> [out_dir] [tag]
# Example:
#   sh nic_snapshot.sh eth1 /tmp/nic_diag before
#   sh nic_snapshot.sh eth1 /tmp/nic_diag after

set -u

if [ $# -lt 1 ]; then
    echo "Usage: $0 <netdev> [out_dir] [tag]" >&2
    exit 2
fi

DEV="$1"
OUT_ROOT="${2:-/tmp/nic_diag}"
TAG="${3:-$(date +%Y%m%d_%H%M%S 2>/dev/null || echo snap)}"
SNAP_DIR="${OUT_ROOT}/${DEV}_${TAG}"

if ! mkdir -p "$SNAP_DIR"; then
    echo "ERROR: failed to create output directory: $SNAP_DIR" >&2
    exit 1
fi

run_cap() {
    name="$1"
    shift
    out_file="${SNAP_DIR}/${name}.txt"
    {
        if [ "$1" = "sh" ] && [ "${2:-}" = "-c" ]; then
            echo "# SECTION: $name"
        else
            echo "# CMD: $*"
        fi
        "$@"
    } >"$out_file" 2>&1 || true
}

have_cmd() {
    command -v "$1" >/dev/null 2>&1
}

# 1. System & kernel baseline
run_cap "00_meta" sh -c '
    echo "date: $(date 2>/dev/null || true)"
    echo "model: $(tr "\0" " " < /proc/device-tree/model 2>/dev/null || echo N/A)"
    echo "uname: $(uname -a 2>/dev/null || true)"
    echo "uptime: $(cat /proc/uptime 2>/dev/null || true)"
    echo "cmdline: $(cat /proc/cmdline 2>/dev/null || true)"
'

# 2. Interface & driver/sysfs topology
run_cap "01_sysfs_topology" sh -c '
    dev="$1"
    base="/sys/class/net/$dev"
    echo "exists: $([ -d "$base" ] && echo yes || echo no)"
    for attr in operstate carrier carrier_changes speed duplex mtu; do
        val=$(cat "$base/$attr" 2>/dev/null || echo N/A)
        echo "${attr}: ${val}"
    done
    echo "driver: $(readlink -f "$base/device/driver" 2>/dev/null || echo N/A)"
    echo "module: $(readlink -f "$base/device/driver/module" 2>/dev/null || echo N/A)"
    echo "of_node: $(readlink -f "$base/device/of_node" 2>/dev/null || echo N/A)"
    echo "--- mdio_bus devices ---"
    for p in /sys/bus/mdio_bus/devices/*; do
        [ -e "$p" ] || continue
        pid=$(cat "$p/phy_id" 2>/dev/null || echo N/A)
        pif=$(cat "$p/phy_interface" 2>/dev/null || echo N/A)
        pdrv=$(readlink -f "$p/driver" 2>/dev/null || echo none)
        echo "$p: id=$pid iface=$pif drv=$pdrv"
    done
    echo "--- phy class ---"
    ls -l /sys/class/phy/ 2>/dev/null || true
' _ "$DEV"

# 3. Link, IP, neighbor, routes
if have_cmd ip; then
    run_cap "02_ip_link" ip -d -s link show dev "$DEV"
    run_cap "02_ip_addr" ip addr show dev "$DEV"
    run_cap "02_ip_neigh" ip neigh show dev "$DEV"
    run_cap "02_ip_route" ip route show
elif have_cmd ifconfig; then
    run_cap "02_ifconfig" ifconfig "$DEV"
fi

# 4. Ethtool state & MMC counters
if have_cmd ethtool; then
    run_cap "03_ethtool_basic" ethtool "$DEV"
    run_cap "03_ethtool_driver" ethtool -i "$DEV"
    run_cap "03_ethtool_pause" ethtool -a "$DEV"
    run_cap "03_ethtool_eee" ethtool --show-eee "$DEV"
    run_cap "03_ethtool_offload" ethtool -k "$DEV"
    run_cap "03_ethtool_ring" ethtool -g "$DEV"
    run_cap "03_ethtool_coalesce" ethtool -c "$DEV"
    run_cap "03_ethtool_channels" ethtool -l "$DEV"
    run_cap "03_ethtool_stats" ethtool -S "$DEV"
else
    echo "ethtool not found" >"${SNAP_DIR}/03_ethtool_missing.txt"
fi

# 5. Kernel softnet, protocol stack, interrupts
run_cap "04_softnet_stat" cat /proc/net/softnet_stat
run_cap "04_netstat" cat /proc/net/netstat
run_cap "04_snmp" cat /proc/net/snmp
run_cap "04_interrupts" cat /proc/interrupts

# 6. RPS / XPS queue config
run_cap "05_queues" sh -c '
    dev="$1"
    for f in /sys/class/net/"$dev"/queues/*/rps_cpus /sys/class/net/"$dev"/queues/*/xps_cpus; do
        [ -r "$f" ] || continue
        echo "$f: $(cat "$f")"
    done
' _ "$DEV"

# 7. Deferred probes & relevant dmesg
if [ -r /sys/kernel/debug/devices_deferred ]; then
    run_cap "06_devices_deferred" cat /sys/kernel/debug/devices_deferred
fi
if have_cmd dmesg; then
    run_cap "07_dmesg_net" sh -c '
        dev="$1"
        dmesg | grep -Ei "${dev}|stmmac|dwmac|gmac|xgmac|xpcs|phylink|phy|combophy|mdio|Link is" | tail -n 120
    ' _ "$DEV"
fi

echo "Snapshot saved to: $SNAP_DIR"
