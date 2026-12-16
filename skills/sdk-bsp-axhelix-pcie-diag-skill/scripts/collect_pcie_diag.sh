#!/usr/bin/env bash
# AXHelix PCIe read-only diagnostic bundle collector.
# Safe on x86/ARM64 Host, AXHelix RC, and AXHelix EP (Linux / BusyBox compatible).
# Never writes to hardware registers, proc control nodes, sysfs rescan, or modules.
set -u

OUT_DIR=""
MAKE_TAR=0
INCLUDE_REGS=0
TARGET_BDF=""
DMESG_LINES=2000

usage() {
    cat <<'EOF'
Usage: collect_pcie_diag.sh [options]

Options:
  -o, --output <dir>      Output directory (default: /tmp/axhelix_pcie_diag_<timestamp>)
      --tar               Create <output>.tar.gz archive after collection
      --include-regs      Also read slow HDMA/DMA register proc nodes (hdma/regs, dma/regs)
      --bdf <BDF>         Focus lspci -vvv / sysfs checks on a specific PCI BDF
      --dmesg-lines <N>   Max lines kept from dmesg tail (default: 2000)
  -h, --help              Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        -o|--output)
            shift
            [ "$#" -gt 0 ] || { echo "error: --output requires an argument" >&2; exit 2; }
            OUT_DIR="$1"
            ;;
        --tar)
            MAKE_TAR=1
            ;;
        --include-regs)
            INCLUDE_REGS=1
            ;;
        --bdf)
            shift
            [ "$#" -gt 0 ] || { echo "error: --bdf requires an argument" >&2; exit 2; }
            TARGET_BDF="$1"
            ;;
        --dmesg-lines)
            shift
            [ "$#" -gt 0 ] || { echo "error: --dmesg-lines requires an argument" >&2; exit 2; }
            DMESG_LINES="$1"
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "error: unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
    shift
done

TS="$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null || date +%Y%m%d_%H%M%S)"
if [ -z "$OUT_DIR" ]; then
    OUT_DIR="/tmp/axhelix_pcie_diag_${TS}"
fi

mkdir -p "$OUT_DIR/proc" "$OUT_DIR/sysfs" "$OUT_DIR/dts"

LIMITATIONS_FILE="$OUT_DIR/limitations.txt"
: > "$LIMITATIONS_FILE"

note_limit() {
    printf '%s\n' "$1" >> "$LIMITATIONS_FILE"
}

run_capture() {
    local dest="$1"
    shift
    if "$@" > "$dest" 2> "${dest}.err"; then
        [ -s "${dest}.err" ] || rm -f "${dest}.err"
        return 0
    else
        local rc=$?
        printf 'rc=%d\n' "$rc" >> "${dest}.err"
        return "$rc"
    fi
}

# 1. System metadata and role inference
ARCH="$(uname -m 2>/dev/null || echo unknown)"
KERNEL="$(uname -r 2>/dev/null || echo unknown)"
HOSTNAME_VAL="$(hostname 2>/dev/null || echo unknown)"
UID_VAL="$(id -u 2>/dev/null || echo -1)"
IS_ROOT=0
if [ "$UID_VAL" = "0" ]; then
    IS_ROOT=1
else
    note_limit "non-root execution (uid=$UID_VAL): lspci -vvv extended caps, dmesg, and 0440 proc nodes may be restricted"
fi

# Detect PCIe role heuristically (read-only)
HAS_HOST_PROC=0
HAS_EP_PROC=0
HAS_DT_PCIE=0
[ -d /proc/ax_proc/pcie/host ] && HAS_HOST_PROC=1
[ -d /proc/ax_proc/pcie/ep ] && HAS_EP_PROC=1
if [ -d /proc/device-tree ]; then
    if find /proc/device-tree -maxdepth 3 \( -name '*pcie*' -o -name '*combophy*' \) 2>/dev/null | grep -q .; then
        HAS_DT_PCIE=1
    fi
fi

ROLE="unknown"
if [ "$HAS_HOST_PROC" -eq 1 ] && [ "$HAS_EP_PROC" -eq 1 ]; then
    ROLE="host+ep"
elif [ "$HAS_HOST_PROC" -eq 1 ]; then
    ROLE="host"
elif [ "$HAS_EP_PROC" -eq 1 ]; then
    ROLE="ep"
elif [ "$HAS_DT_PCIE" -eq 1 ]; then
    ROLE="soc-rc-or-ep"
elif [ "$ARCH" = "x86_64" ]; then
    ROLE="host-x86"
fi

cat > "$OUT_DIR/meta.txt" <<EOF
timestamp_utc=$TS
hostname=$HOSTNAME_VAL
arch=$ARCH
kernel=$KERNEL
uid=$UID_VAL
is_root=$IS_ROOT
detected_role=$ROLE
include_regs=$INCLUDE_REGS
target_bdf=${TARGET_BDF:-auto}
EOF

run_capture "$OUT_DIR/uname.txt" uname -a
[ -r /proc/cmdline ] && cp /proc/cmdline "$OUT_DIR/cmdline.txt" 2>/dev/null || note_limit "cannot read /proc/cmdline"
[ -r /proc/modules ] && cp /proc/modules "$OUT_DIR/modules.txt" 2>/dev/null || true
[ -r /proc/interrupts ] && cp /proc/interrupts "$OUT_DIR/interrupts.txt" 2>/dev/null || true
[ -r /proc/sys/kernel/tainted ] && cp /proc/sys/kernel/tainted "$OUT_DIR/kernel_tainted.txt" 2>/dev/null || true
if command -v lsmod >/dev/null 2>&1; then
    run_capture "$OUT_DIR/lsmod.txt" lsmod
fi

# 2. PCI enumeration & lspci snapshots
if command -v lspci >/dev/null 2>&1; then
    run_capture "$OUT_DIR/lspci_tvnn.txt" lspci -tvnn
    run_capture "$OUT_DIR/lspci_nn.txt" lspci -nn
    run_capture "$OUT_DIR/lspci_axera_vvv.txt" lspci -d 1f4b: -nn -vvv
    if [ -n "$TARGET_BDF" ]; then
        run_capture "$OUT_DIR/lspci_target_vvv.txt" lspci -s "$TARGET_BDF" -nn -vvv
    fi
    run_capture "$OUT_DIR/lspci_all_vvv.txt" lspci -nn -vvv
else
    note_limit "lspci command not found"
fi

# Check ROM USB download mode device (32c9:1000) without modifying USB state
if command -v lsusb >/dev/null 2>&1; then
    run_capture "$OUT_DIR/lsusb.txt" lsusb
fi

# 3. Sysfs PCI / IOMMU / PAC firmware presence checks (strictly read-only)
{
    echo "=== /sys/class/iommu ==="
    if [ -d /sys/class/iommu ]; then
        ls -la /sys/class/iommu 2>/dev/null || true
    else
        echo "(missing)"
    fi
    echo "=== /sys/kernel/iommu_groups count ==="
    if [ -d /sys/kernel/iommu_groups ]; then
        find /sys/kernel/iommu_groups -mindepth 1 -maxdepth 1 2>/dev/null | wc -l
    else
        echo "0 (missing)"
    fi
    echo "=== /sys/bus/pci/devices (vendor 0x1f4b or target) ==="
    if [ -d /sys/bus/pci/devices ]; then
        for d in /sys/bus/pci/devices/*; do
            [ -d "$d" ] || continue
            bdf="$(basename "$d")"
            vend="$(cat "$d/vendor" 2>/dev/null || echo "")"
            devid="$(cat "$d/device" 2>/dev/null || echo "")"
            if [ "$vend" = "0x1f4b" ] || [ -n "$TARGET_BDF" -a "$bdf" = "$TARGET_BDF" ]; then
                cur_spd="$(cat "$d/current_link_speed" 2>/dev/null || echo "n/a")"
                max_spd="$(cat "$d/max_link_speed" 2>/dev/null || echo "n/a")"
                cur_w="$(cat "$d/current_link_width" 2>/dev/null || echo "n/a")"
                max_w="$(cat "$d/max_link_width" 2>/dev/null || echo "n/a")"
                drv="$(basename "$(readlink -f "$d/driver" 2>/dev/null)" 2>/dev/null || echo "none")"
                grp="$(basename "$(readlink -f "$d/iommu_group" 2>/dev/null)" 2>/dev/null || echo "none")"
                numa="$(cat "$d/numa_node" 2>/dev/null || echo "n/a")"
                nets="$(ls "$d/net" 2>/dev/null | tr '\n' ',' | sed 's/,$//')"
                echo "bdf=$bdf vendor=$vend device=$devid driver=$drv link=${cur_spd}/${max_spd} width=x${cur_w}/x${max_w} iommu_group=$grp numa=$numa net=${nets:-none}"
                if [ -r "$d/resource" ]; then
                    echo "--- resource ($bdf) ---"
                    cat "$d/resource" 2>/dev/null || true
                fi
                for aer in aer_dev_correctable aer_dev_nonfatal aer_dev_fatal; do
                    if [ -r "$d/$aer" ]; then
                        echo "--- $aer ($bdf) ---"
                        cat "$d/$aer" 2>/dev/null || true
                    fi
                done
            fi
        done
    fi
} > "$OUT_DIR/sysfs/pci_iommu_summary.txt"

# Check default PAC firmware metadata (existence & size only, no read of contents)
{
    for p in /lib/firmware/axcl/*.pac /lib/firmware/axcl; do
        if [ -e "$p" ]; then
            ls -la "$p" 2>/dev/null || true
        else
            echo "missing: $p"
        fi
    done
} > "$OUT_DIR/firmware_check.txt"

# 4. Kernel dmesg capture
if command -v dmesg >/dev/null 2>&1; then
    if dmesg -T > "$OUT_DIR/dmesg_full.tmp" 2>/dev/null || dmesg > "$OUT_DIR/dmesg_full.tmp" 2>/dev/null; then
        tail -n "$DMESG_LINES" "$OUT_DIR/dmesg_full.tmp" > "$OUT_DIR/dmesg_tail.txt"
        grep -iE 'pcie|pci |axera|ax_pcie|hdma|rebar|aer|dmar|iommu|vfio|intr-remap|combophy|perst|ats|malf|dpc|soft lockup|oops|bug:|call trace|pac_not_found|spl_dma|device_reset|reset_rom' "$OUT_DIR/dmesg_full.tmp" | tail -n "$DMESG_LINES" > "$OUT_DIR/dmesg_pcie.txt" || true
        rm -f "$OUT_DIR/dmesg_full.tmp"
    else
        rm -f "$OUT_DIR/dmesg_full.tmp"
        note_limit "dmesg read failed (likely restricted by dmesg_restrict without root)"
    fi
else
    note_limit "dmesg command not found"
fi

# 5. Read-only /proc capture (auto-supports Host V3 msg/hdma/axdma, legacy mmio/dma, Slave ep, and pcie_net)
copy_proc_tree() {
    local src_root="$1"
    local dst_root="$2"
    [ -d "$src_root" ] || return 0
    mkdir -p "$dst_root"
    find "$src_root" -type f 2>/dev/null | sort | while IFS= read -r f; do
        local rel="${f#${src_root}/}"
        local base="$(basename "$f")"
        # Never touch writable control files or slow regs unless requested
        case "$base" in
            control)
                continue
                ;;
            regs)
                if [ "$INCLUDE_REGS" -ne 1 ]; then
                    note_limit "skipped slow proc node: $f (pass --include-regs to capture)"
                    continue
                fi
                ;;
        esac
        local dst="$dst_root/$rel"
        mkdir -p "$(dirname "$dst")"
        if [ -r "$f" ]; then
            cat "$f" > "$dst" 2> "${dst}.err" || true
            [ -s "${dst}.err" ] || rm -f "${dst}.err"
        else
            note_limit "unreadable proc node (permission denied): $f"
        fi
    done
}

copy_proc_tree "/proc/ax_proc/pcie/host" "$OUT_DIR/proc/ax_proc_pcie_host"
copy_proc_tree "/proc/ax_proc/pcie/ep" "$OUT_DIR/proc/ax_proc_pcie_ep"
copy_proc_tree "/proc/pcie_net" "$OUT_DIR/proc/pcie_net"

# Capture network interface state for PCIe vnet devices if ip tool exists
if command -v ip >/dev/null 2>&1; then
    run_capture "$OUT_DIR/ip_link.txt" ip -d link show
fi

# 6. SoC Device-Tree PCIe / PHY / runtime-ep read-only dump
dump_dt_u32() {
    local f="$1"
    if command -v od >/dev/null 2>&1; then
        od -An -tx4 -v "$f" 2>/dev/null | tr -s ' \n' ' ' | sed 's/^ //;s/ $//'
    else
        echo "(od unavailable)"
    fi
}

if [ -d /proc/device-tree ]; then
    {
        find /proc/device-tree -maxdepth 4 -type d \( -name '*pcie*' -o -name '*combophy*' -o -name '*c2c_map*' \) 2>/dev/null | sort | while IFS= read -r nd; do
            echo "=== DT_NODE: $nd ==="
            for prop in status compatible ctrl-id ctl-id num-lanes max-link-speed ref-pad-clk-en sris-enable sris_enable type endpoint-id root-chip-id; do
                if [ -e "$nd/$prop" ]; then
                    case "$prop" in
                        status|compatible|type)
                            val="$(tr '\0' ',' < "$nd/$prop" 2>/dev/null | sed 's/,$//')"
                            echo "  $prop = \"$val\""
                            ;;
                        ref-pad-clk-en|sris-enable|sris_enable)
                            echo "  $prop = <present>"
                            ;;
                        *)
                            hex="$(dump_dt_u32 "$nd/$prop")"
                            echo "  $prop = <hex:$hex>"
                            ;;
                    esac
                fi
            done
        done
    } > "$OUT_DIR/dts/device_tree_pcie.txt"
fi

# 7. Passive pcie_tool status (read-only) if binary exists
PCIE_TOOL_BIN=""
if command -v pcie_tool >/dev/null 2>&1; then
    PCIE_TOOL_BIN="$(command -v pcie_tool)"
elif [ -x /usr/local/axhelix/test/pcie_tool ]; then
    PCIE_TOOL_BIN="/usr/local/axhelix/test/pcie_tool"
fi
if [ -n "$PCIE_TOOL_BIN" ]; then
    run_capture "$OUT_DIR/pcie_tool_version.txt" "$PCIE_TOOL_BIN" --version
    run_capture "$OUT_DIR/pcie_tool_status.json" "$PCIE_TOOL_BIN" status --proc-only --json
fi

# 8. Build manifest
(cd "$OUT_DIR" && find . -type f | sort) > "$OUT_DIR/manifest.txt"

if [ "$MAKE_TAR" -eq 1 ]; then
    TAR_PATH="${OUT_DIR}.tar.gz"
    tar -czf "$TAR_PATH" -C "$(dirname "$OUT_DIR")" "$(basename "$OUT_DIR")"
    echo "COLLECT_OK dir=$OUT_DIR tar=$TAR_PATH"
else
    echo "COLLECT_OK dir=$OUT_DIR"
fi
