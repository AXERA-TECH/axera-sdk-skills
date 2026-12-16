#!/usr/bin/env python3
"""Deterministic offline analyzer for AXHelix PCIe diagnostic bundles and logs.

Uses Python 3 standard library only. Accepts a collect_pcie_diag.sh output directory,
a .tar.gz archive, or standalone lspci/dmesg/DTS/proc files.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tarfile
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


SPEED_MAP = {
    "2.5GT/s": 1,
    "5GT/s": 2,
    "8GT/s": 3,
    "16GT/s": 4,
    "32GT/s": 5,
    "64GT/s": 6,
}

AXERA_VENDOR_ID = "1f4b"

DMESG_RULES: list[tuple[str, str, str, str, str, str]] = [
    (
        "DMESG-CTRL-ID",
        "P0",
        "L2",
        r"missing ctrl-id|invalid ctrl-id",
        "AXHelix RC 驱动解析 DTS ctrl-id 失败",
        "检查板级 DTS 属性是否为 ctrl-id（不可误写为 ctl-id）且值为 0..3；参考 rules/config-rc-ep.md。",
    ),
    (
        "DMESG-COMBOPHY-BUSY",
        "P0",
        "L0",
        r"ComboPHY is owned by another function",
        "PCIe3 与同组其他外设发生 ComboPHY 共享冲突（-EBUSY）",
        "同一板级 DTS 仅保留一个 ComboPHY 功能为 status = \"okay\"；参考 rules/config-rc-ep.md。",
    ),
    (
        "DMESG-PHY-INIT-FAIL",
        "P0",
        "L1",
        r"failed to (?:initialize|configure|power on) PCIe PHY",
        "AXHelix PCIe PHY 初始化/配置失败",
        "核对 PCIe5_0(x8) 与 PCIe5_1 PHY1 互斥冲突（-EBUSY）或 num-lanes 合法性；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-LINK-LOST",
        "P1",
        "L1",
        r"PCIe\d+ link lost after Gen\d+, retraining|PCIe\d+ Gen\d+: request not taken",
        "RC 逐代爬坡训速失败或掉链回退",
        "先排查 pcie3_rc 是否误设 max-link-speed=5；再按逐档降速法定位均衡/信号质量；参考 rules/diag-link-clock-phy.md。",
    ),
    (
        "DMESG-PAC-MISSING",
        "P0",
        "L3",
        r"pac_not_found|failed to (?:load|request) firmware.*(?:_card|axhelix)\.pac",
        "Host 找不到 PCIe-NOR 启动所需 PAC 固件包",
        "检查 /lib/firmware/axcl/axhelix_card.pac（或对应板卡 PAC 固件）路径、软链与权限，确认与 NOR AXP 来自同次构建；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-SPL-DMA-TIMEOUT",
        "P0",
        "L3",
        r"spl_dma_failed\s*=\s*-110",
        "SPL 阶段 DMA 加载镜像超时（-ETIMEDOUT）",
        "交叉检查 MSI/MSI-X 中断路由；VFIO 虚拟机场景必查宿主机 INTR-REMAP 日志；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-INTR-REMAP",
        "P0",
        "L2",
        r"INTR-REMAP|compatibility-format interrupt",
        "检测到宿主机 IOMMU INTR-REMAP 中断拦截",
        "VFIO 透传场景需升级支持物理 MSI-X 路由读取的 Host 驱动版本；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-ATS-TIMEOUT",
        "P0",
        "L2",
        r"Device-TLB Invalidation Time-out|DMAR:.*fault|DMAR:.*error",
        "检测到 x86 IOMMU / Device-TLB (ATS) 故障",
        "若同时启用了 IOMMU 且设备 ATSCtl: Enable+，在 Host GRUB 追加 pci=noats 并重启验证（需用户确认）；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-REBAR-FAIL",
        "P0",
        "L2",
        r"rebar BAR\d+ mask=|BAR \d+: (?:no space for|failed to assign)|can't assign",
        "PCIe BAR / Resizable BAR 资源分配失败",
        "检查 BIOS Above 4G Decoding / ReBAR 设置，或尝试默认 bar0_size_mb=1 验证；参考 rules/diag-enum-and-boot.md。",
    ),
    (
        "DMESG-RESET-ENOTTY",
        "P1",
        "L3",
        r"device_reset_failed\s+ret=-25|Data Link Layer Link Active not set in 100 msec",
        "驱动卸载/复位过程中虚拟桥 SBR 检测返回异常",
        "若同日志后续出现 reset_rom_confirmed 且 ret=0 则属虚拟桥已知提示；否则升级含 VFIO SBR ROM 确认逻辑的 xfer 驱动。",
    ),
    (
        "DMESG-TIMESYNC-FAIL",
        "P1",
        "L3",
        r"time_sync.*periodic_failed.*ret=-\d+",
        "Host 周期时间同步（time_sync）持续失败",
        "常见于子卡静默复位、BAR 访问返回 0xFFFFFFFF 或通信链路中断；立即核查 lspci Control(Mem/BusMaster) 与 proc handshake。",
    ),
    (
        "DMESG-MALF-DPC",
        "P0",
        "L1",
        r"Malformed TLP|DPC:|Surprise Down|AER:.*Uncorrected",
        "检测到 PCIe Uncorrectable / Malformed TLP / DPC 致命错误",
        "优先比对 EP 与上游桥 MPS 是否一致（例如 512B vs 256B）以及是否发生非标准复位/链路瞬断；参考 rules/diag-link-clock-phy.md。",
    ),
    (
        "DMESG-AER-CORR",
        "P1",
        "L1",
        r"AER:.*Corrected|RxErr|BadTLP|BadDLLP",
        "内核日志记录 PCIe Correctable AER 误码",
        "结合 lspci -vvv CESta 持续观察增量，按逐档降速与时钟/SI 路径排查；参考 rules/diag-link-clock-phy.md。",
    ),
    (
        "DMESG-KERNEL-FAULT",
        "P0",
        "L3",
        r"BUG: soft lockup|Unable to handle kernel|general protection fault|Kernel panic|Oops:",
        "内核出现 soft lockup / Oops / Panic 严重异常",
        "先保存完整内核栈与前置事件（如 ATS/DMA/卸载顺序），禁止继续压测；参考 rules/diag-enum-and-boot.md。",
    ),
]


@dataclass
class Finding:
    id: str
    severity: str
    layer: str
    title: str
    evidence: str
    recommendation: str


@dataclass
class PciDeviceInfo:
    bdf: str
    header: str
    vendor_device: str = ""
    is_axera: bool = False
    is_bridge: bool = False
    domain: str = "0000"
    bus: int = -1
    secondary_bus: int = -1
    subordinate_bus: int = -1
    parent_bdf: str = ""
    kernel_driver: str = ""
    ctrl_mem: bool | None = None
    ctrl_busmaster: bool | None = None
    msix_enabled: bool | None = None
    lnkcap_speed: str = ""
    lnkcap_width: str = ""
    lnksta_speed: str = ""
    lnksta_width: str = ""
    lnksta_downgraded: bool = False
    aspm_ctl: str = ""
    comm_clk: bool | None = None
    devcap_mps: int | None = None
    devctl_mps: int | None = None
    devctl_mrrs: int | None = None
    ats_enabled: bool | None = None
    eq_complete: bool | None = None
    lane_err_stat: str = ""
    ce_active: list[str] = field(default_factory=list)
    ue_active: list[str] = field(default_factory=list)
    unassigned_bars: list[str] = field(default_factory=list)
    has_rebar: bool = False


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def norm_bdf(bdf: str) -> str:
    b = bdf.strip().lower()
    if len(b) == 7 and b[2] == ":" and b[5] == ".":
        return f"0000:{b}"
    return b


def split_domain_bus(bdf: str) -> tuple[str, int]:
    nb = norm_bdf(bdf)
    m = re.match(r"^([0-9a-f]{4}):([0-9a-f]{2}):", nb)
    if not m:
        return "0000", -1
    return m.group(1), int(m.group(2), 16)


def speed_rank(speed_str: str) -> int:
    return SPEED_MAP.get(speed_str.replace(" ", ""), 0)


def width_num(width_str: str) -> int:
    m = re.search(r"x(\d+)", width_str)
    return int(m.group(1)) if m else 0


def extract_vd_index(lspci_nn_text: str, sysfs_text: str) -> dict[str, str]:
    idx: dict[str, str] = {}
    for line in lspci_nn_text.splitlines():
        hm = re.match(r"^((?:[0-9a-fA-F]{4}:)?[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])\s+(.*)$", line)
        if not hm:
            continue
        vd_m = re.search(r"\[([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\]", hm.group(2))
        if vd_m:
            idx[norm_bdf(hm.group(1))] = vd_m.group(1).lower()
    for line in sysfs_text.splitlines():
        sm = re.search(r"bdf=(\S+)\s+vendor=0x([0-9a-fA-F]{4})\s+device=0x([0-9a-fA-F]{4})", line)
        if sm:
            idx[norm_bdf(sm.group(1))] = f"{sm.group(2).lower()}:{sm.group(3).lower()}"
    return idx


def parse_lspci_vvv(text: str, vd_index: dict[str, str] | None = None) -> list[PciDeviceInfo]:
    devices: list[PciDeviceInfo] = []
    cur: PciDeviceInfo | None = None
    in_devctl = False
    header_re = re.compile(r"^((?:[0-9a-fA-F]{4}:)?[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])\s+(.*)$")
    vd_index = vd_index or {}

    for line in text.splitlines():
        hm = header_re.match(line)
        if hm:
            in_devctl = False
            bdf, desc = hm.group(1), hm.group(2)
            nbdf = norm_bdf(bdf)
            # Match either "[1f4b:8860]" (lspci -nn) or "Device 1f4b:8860" (plain lspci)
            vd_match = re.search(r"\[([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\]", desc)
            if not vd_match:
                vd_match = re.search(r"\bDevice\s+([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\b", desc)
            vd = vd_match.group(1).lower() if vd_match else vd_index.get(nbdf, "")
            dom, bus_num = split_domain_bus(nbdf)
            cur = PciDeviceInfo(
                bdf=bdf,
                header=desc.strip(),
                vendor_device=vd,
                is_axera=vd.startswith(f"{AXERA_VENDOR_ID}:") or "axera" in desc.lower(),
                is_bridge="bridge" in desc.lower(),
                domain=dom,
                bus=bus_num,
            )
            devices.append(cur)
            continue

        if cur is None:
            continue

        s = line.strip()
        # Any new labeled field ends DevCtl multi-line continuation
        if re.match(r"^[A-Za-z][A-Za-z0-9_ -]*:", s) and not s.startswith("DevCtl:"):
            in_devctl = False

        if s.startswith("Control:"):
            if "Mem+" in s:
                cur.ctrl_mem = True
            elif "Mem-" in s:
                cur.ctrl_mem = False
            if "BusMaster+" in s:
                cur.ctrl_busmaster = True
            elif "BusMaster-" in s:
                cur.ctrl_busmaster = False
        elif s.startswith("Bus:"):
            mb = re.search(r"secondary=([0-9a-fA-F]{2}),\s*subordinate=([0-9a-fA-F]{2})", s)
            if mb:
                cur.secondary_bus = int(mb.group(1), 16)
                cur.subordinate_bus = int(mb.group(2), 16)
        elif s.startswith("Kernel driver in use:"):
            cur.kernel_driver = s.split(":", 1)[1].strip()
            if "axera_pcieh" in cur.kernel_driver:
                cur.is_axera = True
        elif "MSI-X:" in s:
            if "Enable+" in s:
                cur.msix_enabled = True
            elif "Enable-" in s:
                cur.msix_enabled = False
        elif s.startswith("LnkCap:"):
            ms = re.search(r"Speed\s+([0-9.]+GT/s)", s)
            mw = re.search(r"Width\s+(x\d+)", s)
            if ms:
                cur.lnkcap_speed = ms.group(1)
            if mw:
                cur.lnkcap_width = mw.group(1)
        elif s.startswith("LnkSta:"):
            ms = re.search(r"Speed\s+([0-9.]+GT/s)", s)
            mw = re.search(r"Width\s+(x\d+)", s)
            if ms:
                cur.lnksta_speed = ms.group(1)
            if mw:
                cur.lnksta_width = mw.group(1)
            if "downgraded" in s.lower():
                cur.lnksta_downgraded = True
        elif s.startswith("LnkCtl:"):
            ma = re.search(r"ASPM\s+([^,;]+)", s)
            if ma:
                cur.aspm_ctl = ma.group(1).strip()
            if "CommClk+" in s:
                cur.comm_clk = True
            elif "CommClk-" in s:
                cur.comm_clk = False
        elif s.startswith("LnkSta2:"):
            if "EqualizationComplete+" in s or "EqComplete+" in s:
                cur.eq_complete = True
            elif "EqualizationComplete-" in s or "EqComplete-" in s:
                cur.eq_complete = False
        elif s.startswith("DevCap:"):
            mm = re.search(r"MaxPayload\s+(\d+)\s+bytes", s)
            if mm:
                cur.devcap_mps = int(mm.group(1))
        elif s.startswith("DevCtl:") or in_devctl:
            in_devctl = True
            mm = re.search(r"MaxPayload\s+(\d+)\s+bytes", s)
            mr = re.search(r"MaxReadReq\s+(\d+)\s+bytes", s)
            if mm:
                cur.devctl_mps = int(mm.group(1))
            if mr:
                cur.devctl_mrrs = int(mr.group(1))
        elif "ATSCtl:" in s:
            if "Enable+" in s:
                cur.ats_enabled = True
            elif "Enable-" in s:
                cur.ats_enabled = False
        elif s.startswith("LaneErrStat:"):
            m_le = re.search(r"LaneErr at lane:\s*(.+)$", s)
            if m_le and m_le.group(1).strip() and m_le.group(1).strip().lower() != "none":
                cur.lane_err_stat = m_le.group(1).strip()
        elif s.startswith("UESta:"):
            flags = re.findall(r"\b([A-Za-z0-9_]+)\+", s[len("UESta:") :])
            cur.ue_active.extend(flags)
        elif s.startswith("CESta:"):
            flags = re.findall(r"\b([A-Za-z0-9_]+)\+", s[len("CESta:") :])
            cur.ce_active.extend(flags)
        elif s.startswith("Region ") and ("[unassigned]" in s or "[disabled]" in s):
            cur.unassigned_bars.append(s)
        elif "Physical Resizable BAR" in s or "Resizable BAR" in s:
            cur.has_rebar = True

    # Link child devices to their direct parent PCIe bridge (secondary_bus == child.bus)
    bridges_by_sec: dict[tuple[str, int], PciDeviceInfo] = {}
    for d in devices:
        if d.is_bridge and d.secondary_bus >= 0:
            bridges_by_sec[(d.domain, d.secondary_bus)] = d
    for d in devices:
        parent = bridges_by_sec.get((d.domain, d.bus))
        if parent and parent.bdf != d.bdf:
            d.parent_bdf = parent.bdf

    return devices


def detect_iommu_active(cmdline: str, sysfs_text: str, dmesg_text: str) -> tuple[bool | None, str]:
    if sysfs_text:
        m = re.search(r"=== /sys/kernel/iommu_groups count ===\s*(\d+)", sysfs_text)
        if m:
            cnt = int(m.group(1))
            if cnt > 0:
                return True, f"sysfs iommu_groups={cnt}"
            if "=== /sys/class/iommu ===" in sysfs_text:
                return False, "sysfs iommu_groups=0"
    if re.search(r"DMAR:.*IOMMU enabled|AMD-Vi:.*Interrupt remapping enabled|IOMMU.*enabled", dmesg_text, re.I):
        return True, "dmesg reports IOMMU enabled"
    if re.search(r"intel_iommu=off|iommu=off", cmdline):
        return False, "cmdline disables IOMMU"
    if re.search(r"intel_iommu=on|amd_iommu=on", cmdline):
        return True, "cmdline requests IOMMU on (verify /sys/class/iommu on target)"
    return None, "unknown"


def parse_kv_file(text: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()
        elif ":" in line:
            k, v = line.split(":", 1)
            kv[k.strip()] = v.strip()
    return kv


def analyze_lspci(
    devices: list[PciDeviceInfo],
    iommu_active: bool | None,
    iommu_note: str,
    findings: list[Finding],
) -> None:
    if not devices:
        return

    by_bdf = {d.bdf: d for d in devices}
    axera_devs = [d for d in devices if d.is_axera]

    # Scope analysis to AXHelix devices + their upstream parent bridges when AXHelix is present
    if axera_devs:
        focus: list[PciDeviceInfo] = []
        seen: set[str] = set()
        for d in axera_devs:
            if d.bdf not in seen:
                focus.append(d)
                seen.add(d.bdf)
            if d.parent_bdf and d.parent_bdf in by_bdf and d.parent_bdf not in seen:
                focus.append(by_bdf[d.parent_bdf])
                seen.add(d.parent_bdf)
    else:
        focus = devices

    for d in focus:
        parent = by_bdf.get(d.parent_bdf) if d.parent_bdf else None
        cap_r = speed_rank(d.lnkcap_speed)
        sta_r = speed_rank(d.lnksta_speed)
        cap_w = width_num(d.lnkcap_width)
        sta_w = width_num(d.lnksta_width)

        eff_cap_r = cap_r
        eff_cap_w = cap_w
        if parent:
            p_r = speed_rank(parent.lnkcap_speed)
            p_w = width_num(parent.lnkcap_width)
            if p_r and eff_cap_r:
                eff_cap_r = min(eff_cap_r, p_r)
            if p_w and eff_cap_w:
                eff_cap_w = min(eff_cap_w, p_w)

        if d.lnksta_downgraded or (cap_r and sta_r and sta_r < cap_r) or (cap_w and sta_w and sta_w < cap_w):
            truly_degraded = (eff_cap_r and sta_r and sta_r < eff_cap_r) or (eff_cap_w and sta_w and sta_w < eff_cap_w)
            if parent and not truly_degraded:
                findings.append(
                    Finding(
                        id=f"LSPCI-LINK-PORT-CAPPED-{d.bdf}",
                        severity="INFO",
                        layer="L1",
                        title=f"设备 {d.bdf} 链路受上游端口 {parent.bdf} 物理上限约束（非链路退化）",
                        evidence=f"EP LnkCap={d.lnkcap_speed} {d.lnkcap_width}, Parent({parent.bdf}) LnkCap={parent.lnkcap_speed} {parent.lnkcap_width}, LnkSta={d.lnksta_speed} {d.lnksta_width}",
                        recommendation="实际协商已达到两端共同能力上限；评估吞吐时按当前协商宽度/速率口径对齐。",
                    )
                )
            else:
                findings.append(
                    Finding(
                        id=f"LSPCI-LINK-DEGRADED-{d.bdf}",
                        severity="P1",
                        layer="L1",
                        title=f"设备 {d.bdf} 链路降速或降宽",
                        evidence=f"LnkCap={d.lnkcap_speed or '?'} {d.lnkcap_width or '?'}, LnkSta={d.lnksta_speed or '?'} {d.lnksta_width or '?'}",
                        recommendation="核对对端上游端口 LnkCap/LnkCtl2 是否限速；若对端支持更高规格，按 rules/diag-link-clock-phy.md 逐档隔离并检查 EQ 与通道插损。",
                    )
                )

        # Silent card reset / lost PCIe Config Space check on bound AXHelix EP
        if d.is_axera and (d.ctrl_mem is False or d.ctrl_busmaster is False):
            findings.append(
                Finding(
                    id=f"LSPCI-CMD-DISABLED-{d.bdf}",
                    severity="P0",
                    layer="L2",
                    title=f"AXHelix 设备 {d.bdf} PCI Command 中 Mem/BusMaster 已关闭（疑似卡静默复位或配置空间丢失）",
                    evidence=f"Control Mem={'+' if d.ctrl_mem else '-'} BusMaster={'+' if d.ctrl_busmaster else '-'}, MSI-X Enable={'+' if d.msix_enabled else '-' if d.msix_enabled is False else '?'}, driver={d.kernel_driver or 'none'}",
                    recommendation="BAR 访问将返回 0xFFFFFFFF 且中断失效；先检查上游桥 AER(SDES+) 与卡端串口，确认复位原因后按完整逆序卸载驱动并 remove/rescan 重载。",
                )
            )

        if d.is_axera and parent and d.comm_clk is not None and parent.comm_clk is not None and d.comm_clk != parent.comm_clk:
            findings.append(
                Finding(
                    id=f"LSPCI-COMMCLK-MISMATCH-{d.bdf}",
                    severity="P1",
                    layer="L1",
                    title=f"设备 {d.bdf} 与上游桥 {parent.bdf} Common Clock 位不一致",
                    evidence=f"EP CommClk={'+' if d.comm_clk else '-'}, Parent({parent.bdf}) CommClk={'+' if parent.comm_clk else '-'}",
                    recommendation="常见于子卡复位后配置空间恢复默认或 CC/SRIS 配置失配；核查复位历史与两端时钟模式。",
                )
            )

        if d.lane_err_stat:
            findings.append(
                Finding(
                    id=f"LSPCI-LANE-ERR-{d.bdf}",
                    severity="P1",
                    layer="L1",
                    title=f"设备 {d.bdf} Secondary PCIe 记录特定 Lane 错误",
                    evidence=f"LaneErrStat: LaneErr at lane: {d.lane_err_stat}",
                    recommendation="结合 AER 计数是否持续递增判断是历史复位残留还是实时误码；若持续增长按 rules/diag-link-clock-phy.md 排查对应 lane 通道与连接器。",
                )
            )

        if d.ue_active:
            findings.append(
                Finding(
                    id=f"LSPCI-AER-UE-{d.bdf}",
                    severity="P0",
                    layer="L1",
                    title=f"设备 {d.bdf} 存在 AER Uncorrectable 错误标志",
                    evidence=f"UESta: {', '.join(sorted(set(d.ue_active)))}",
                    recommendation="按 knowledge_base/ltssm-aer-codes.md 解码错误位；MalfTLP 优先查 MPS 失配，SDES/DLP 优先查断链与复位，UnsupReq 查 BAR/Mem 使能状态。",
                )
            )

        if d.ce_active:
            findings.append(
                Finding(
                    id=f"LSPCI-AER-CE-{d.bdf}",
                    severity="P1",
                    layer="L1",
                    title=f"设备 {d.bdf} 存在 AER Correctable 误码标志",
                    evidence=f"CESta: {', '.join(sorted(set(d.ce_active)))}",
                    recommendation="持续观察误码是否递增（对比 sysfs aer_dev_correctable 增量）；若增长按 rules/diag-link-clock-phy.md 检查 CC/SRIS、ASPM 与信号完整性。",
                )
            )

        if d.aspm_ctl and "disabled" not in d.aspm_ctl.lower() and ("l0s" in d.aspm_ctl.lower() or "l1" in d.aspm_ctl.lower()):
            findings.append(
                Finding(
                    id=f"LSPCI-ASPM-ON-{d.bdf}",
                    severity="P2",
                    layer="L1",
                    title=f"设备 {d.bdf} 已启用 ASPM ({d.aspm_ctl})",
                    evidence=f"LnkCtl ASPM={d.aspm_ctl}",
                    recommendation="若存在空闲后链路抖动或超时，可在 Host 侧临时以 pcie_aspm=off 隔离验证。",
                )
            )

        if d.unassigned_bars:
            findings.append(
                Finding(
                    id=f"LSPCI-BAR-UNASSIGNED-{d.bdf}",
                    severity="P0",
                    layer="L2",
                    title=f"设备 {d.bdf} 存在未分配或禁用的 BAR 资源",
                    evidence="; ".join(d.unassigned_bars[:3]),
                    recommendation="检查 BIOS Above 4G Decoding / ReBAR 与 bar0_size_mb 参数，或确认 chip reset 后是否已 remove/rescan。",
                )
            )

        if d.is_axera and d.ats_enabled is True and iommu_active is True:
            findings.append(
                Finding(
                    id=f"LSPCI-IOMMU-ATS-{d.bdf}",
                    severity="P1",
                    layer="L2",
                    title=f"AXHelix 设备 {d.bdf} 在 IOMMU 启用状态下开启了 PCIe ATS",
                    evidence=f"IOMMU active ({iommu_note}), ATSCtl Enable+",
                    recommendation="若出现 Device-TLB Invalidation Time-out 或 soft lockup，保留 IOMMU 并在 Host GRUB 追加 pci=noats 后重启验证（需用户确认）。",
                )
            )

        if d.is_axera and d.devctl_mps == 128 and d.devcap_mps and d.devcap_mps >= 256:
            findings.append(
                Finding(
                    id=f"LSPCI-MPS-128-{d.bdf}",
                    severity="P2",
                    layer="L4",
                    title=f"设备 {d.bdf} 当前 MaxPayload 仅为 128 bytes（硬件支持 {d.devcap_mps}B）",
                    evidence=f"DevCap MaxPayload={d.devcap_mps}B, DevCtl MaxPayload=128B, MaxReadReq={d.devctl_mrrs or '?'}B",
                    recommendation="128B MPS 会显著限制高队列 HDMA/VNet 吞吐；评估性能时须先记录该口径，或在 BIOS/上游端口支持时调整 MPS。",
                )
            )

        # MPS mismatch check against exact parent bridge (or fallback to all bridges when parent bus info absent)
        if d.is_axera and d.devctl_mps:
            ref_mps = parent.devctl_mps if (parent and parent.devctl_mps) else None
            if ref_mps is None:
                bridge_mps = [b.devctl_mps for b in devices if b.is_bridge and b.devctl_mps]
                ref_mps = max(bridge_mps) if bridge_mps else None
            if ref_mps and d.devctl_mps > ref_mps:
                findings.append(
                    Finding(
                        id=f"LSPCI-MPS-MISMATCH-{d.bdf}",
                        severity="P0",
                        layer="L2",
                        title=f"设备 {d.bdf} MPS ({d.devctl_mps}B) 大于上游桥 MPS ({ref_mps}B)",
                        evidence=f"EP DevCtl MaxPayload={d.devctl_mps}B, upstream bridge MPS={ref_mps}B",
                        recommendation="MPS 失配会导致 Malformed TLP / DPC；核对上游根端口与 EP 的 DevCtl MaxPayload 并保持一致。",
                    )
                )


def analyze_dmesg(dmesg_text: str, findings: list[Finding]) -> None:
    if not dmesg_text.strip():
        return
    lines = dmesg_text.splitlines()
    for rule_id, sev, layer, pattern, title, rec in DMESG_RULES:
        rx = re.compile(pattern, re.IGNORECASE)
        matches = [ln.strip() for ln in lines if rx.search(ln)]
        if matches:
            sample = matches[-1][:220]
            findings.append(
                Finding(
                    id=rule_id,
                    severity=sev,
                    layer=layer,
                    title=f"{title}（命中 {len(matches)} 条）",
                    evidence=sample,
                    recommendation=rec,
                )
            )


def analyze_dts(dts_text: str, findings: list[Finding]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    if not dts_text.strip():
        return summary

    if re.search(r"\bctl-id\s*=", dts_text):
        findings.append(
            Finding(
                id="DTS-CTL-ID-TYPO",
                severity="P0",
                layer="L2",
                title="DTS 存在错误属性名 ctl-id（应为 ctrl-id）",
                evidence="matched 'ctl-id =' in DTS input",
                recommendation="将 ctl-id 改为 ctrl-id；pcie-axera.c 仅解析 ctrl-id，缺失会导致 probe 失败。",
            )
        )

    enabled_nodes: dict[str, dict[str, Any]] = {}

    if "=== DT_NODE:" in dts_text:
        blocks = re.split(r"^=== DT_NODE:\s*(.+?)\s*===$", dts_text, flags=re.M)
        for i in range(1, len(blocks), 2):
            node_path = blocks[i].strip()
            body = blocks[i + 1] if i + 1 < len(blocks) else ""
            status_m = re.search(r'status\s*=\s*"([^"]+)"', body)
            status = status_m.group(1) if status_m else ""
            compat_m = re.search(r'compatible\s*=\s*"([^"]+)"', body)
            compat = compat_m.group(1) if compat_m else ""
            if "axera,axhelix-pcie-phy" in compat:
                summary["phy_ref_pad_clk_en"] = "ref-pad-clk-en" in body
                summary["phy_sris_enable"] = "sris-enable" in body or "sris_enable" in body
            if status in ("okay", ""):
                lanes_m = re.search(r"num-lanes\s*=\s*<hex:([0-9a-fA-F]+)>", body)
                spd_m = re.search(r"max-link-speed\s*=\s*<hex:([0-9a-fA-F]+)>", body)
                cid_m = re.search(r"ctrl-id\s*=\s*<hex:([0-9a-fA-F]+)>", body)
                if "axera,axhelix-pcie-rc" in compat or "axera,axera-pcie-ep" in compat:
                    mode = "rc" if "pcie-rc" in compat else "ep"
                    cid = int(cid_m.group(1), 16) if cid_m else None
                    lanes = int(lanes_m.group(1), 16) if lanes_m else None
                    spd = int(spd_m.group(1), 16) if spd_m else None
                    if status == "okay" and cid is not None:
                        enabled_nodes[f"pcie{cid}_{mode}"] = {
                            "node": node_path,
                            "ctrl_id": cid,
                            "mode": mode,
                            "num_lanes": lanes,
                            "max_link_speed": spd,
                        }
    else:
        phy_m = re.search(r"(?:&axera_pcie_phy|axera_pcie_phy\s*:[^\{]*)\{([^}]*)\}", dts_text, re.S)
        if phy_m:
            pbody = re.sub(r"//.*|/\*.*?\*/", "", phy_m.group(1), flags=re.S)
            summary["phy_ref_pad_clk_en"] = bool(re.search(r"\bref-pad-clk-en\s*;", pbody)) and not bool(
                re.search(r"/delete-property/\s*ref-pad-clk-en\s*;", pbody)
            )
            summary["phy_sris_enable"] = bool(re.search(r"\bsris[-_]enable\s*;", pbody)) and not bool(
                re.search(r"/delete-property/\s*sris[-_]enable\s*;", pbody)
            )

        for m in re.finditer(r"(?:&)?(pcie([0-3])_(rc|ep))\b[^{;]*\{([^}]*)\}", dts_text, re.S):
            name, cid_s, mode, raw_body = m.group(1), m.group(2), m.group(3), m.group(4)
            body = re.sub(r"//.*|/\*.*?\*/", "", raw_body, flags=re.S)
            st_m = re.search(r'status\s*=\s*"([^"]+)"', body)
            if st_m and st_m.group(1) != "okay":
                enabled_nodes.pop(name, None)
                continue
            if not st_m:
                continue
            lanes_m = re.search(r"num-lanes\s*=\s*<(\d+)>", body)
            spd_m = re.search(r"max-link-speed\s*=\s*<(\d+)>", body)
            enabled_nodes[name] = {
                "node": name,
                "ctrl_id": int(cid_s),
                "mode": mode,
                "num_lanes": int(lanes_m.group(1)) if lanes_m else None,
                "max_link_speed": int(spd_m.group(1)) if spd_m else None,
            }

    summary["enabled_controllers"] = enabled_nodes

    for cid in range(4):
        if f"pcie{cid}_rc" in enabled_nodes and f"pcie{cid}_ep" in enabled_nodes:
            findings.append(
                Finding(
                    id=f"DTS-RC-EP-CONFLICT-{cid}",
                    severity="P0",
                    layer="L0",
                    title=f"控制器 PCIe{cid} 同时启用了 RC 与 EP 节点",
                    evidence=f"pcie{cid}_rc 和 pcie{cid}_ep 均为 status=\"okay\"",
                    recommendation="同一控制器互斥，仅保留实际工作角色为 okay，另一角色置为 disabled。",
                )
            )

    p0 = enabled_nodes.get("pcie0_rc") or enabled_nodes.get("pcie0_ep")
    p1 = enabled_nodes.get("pcie1_rc") or enabled_nodes.get("pcie1_ep")
    if p0 and p1 and p0.get("num_lanes") == 8:
        findings.append(
            Finding(
                id="DTS-PHY1-CONFLICT",
                severity="P0",
                layer="L0",
                title="PCIe5_0 (x8) 与 PCIe5_1 同时启用导致 PHY1 冲突",
                evidence=f"{p0['node']} num-lanes=8 与 {p1['node']} 同时 okay",
                recommendation="PCIe5_0 跑 x8 时占用 PHY0+PHY1，必须禁用 PCIe5_1；若需双口请将 PCIe5_0 改为 num-lanes = <4>。",
            )
        )

    p3 = enabled_nodes.get("pcie3_rc")
    if p3 and p3.get("max_link_speed") and p3["max_link_speed"] > 3:
        findings.append(
            Finding(
                id="DTS-PCIE3-SPEED-OVER",
                severity="P1",
                layer="L1",
                title=f"pcie3_rc 配置了超出硬件上限的 max-link-speed = <{p3['max_link_speed']}>",
                evidence=f"node={p3['node']} max-link-speed={p3['max_link_speed']}（PCIe3 上限为 Gen3=3）",
                recommendation="在板级 DTS 中为 &pcie3_rc 显式覆写 max-link-speed = <3>;。",
            )
        )

    return summary


def analyze_proc_host(host_dir: Path, findings: list[Finding]) -> dict[str, Any]:
    info: dict[str, Any] = {"devices": []}
    if not host_dir.is_dir():
        return info

    summary_file = host_dir / "summary"
    if summary_file.is_file():
        info["summary"] = parse_kv_file(read_text(summary_file))

    for dev_dir in sorted(host_dir.glob("card*/dev*")):
        if not dev_dir.is_dir():
            continue
        dev_label = f"{dev_dir.parent.name}/{dev_dir.name}"
        dev_rec: dict[str, Any] = {"path": dev_label}
        gens: dict[str, str] = {}

        status_kv = parse_kv_file(read_text(dev_dir / "status")) if (dev_dir / "status").is_file() else {}
        life_kv = parse_kv_file(read_text(dev_dir / "lifecycle")) if (dev_dir / "lifecycle").is_file() else {}
        backend_kv = parse_kv_file(read_text(dev_dir / "backend")) if (dev_dir / "backend").is_file() else {}
        keepalive_kv = parse_kv_file(read_text(dev_dir / "keepalive")) if (dev_dir / "keepalive").is_file() else {}
        hs_kv = parse_kv_file(read_text(dev_dir / "handshake")) if (dev_dir / "handshake").is_file() else {}

        dev_rec["status"] = status_kv
        dev_rec["backend"] = backend_kv
        if status_kv.get("device_generation"):
            gens["status"] = status_kv["device_generation"]
        if life_kv.get("generation"):
            gens["lifecycle"] = life_kv["generation"]

        state = status_kv.get("state", "")
        if state and state.upper() != "READY":
            findings.append(
                Finding(
                    id=f"PROC-HOST-STATE-{dev_label}",
                    severity="P0",
                    layer="L3",
                    title=f"Host {dev_label} 设备状态非 READY（当前 {state}）",
                    evidence=f"state={state}, link={status_kv.get('link', '?')}, io_blocked={status_kv.get('io_blocked', '?')}, last_error={status_kv.get('last_error', '?')}",
                    recommendation="结合卡端串口日志与 Host dmesg 排查 PCIe-NOR Boot / 握手 / 热复位状态；参考 rules/diag-enum-and-boot.md。",
                )
            )

        if status_kv.get("io_blocked") == "1":
            findings.append(
                Finding(
                    id=f"PROC-HOST-IO-BLOCKED-{dev_label}",
                    severity="P0",
                    layer="L3",
                    title=f"Host {dev_label} 处于 io_blocked=1 状态",
                    evidence=f"io_blocked=1, state={state}, last_error={status_kv.get('last_error', '?')}",
                    recommendation="数据面已被封锁，须查清复位/错误原因并按完整逆序卸载重载流程恢复。",
                )
            )

        last_err = status_kv.get("last_error", "none")
        if last_err not in ("", "none", "unavailable"):
            findings.append(
                Finding(
                    id=f"PROC-HOST-LASTERR-{dev_label}",
                    severity="P1",
                    layer="L3",
                    title=f"Host {dev_label} 记录历史错误 last_error={last_err}",
                    evidence=f"last_error={last_err}, first_error={life_kv.get('first_error', '?')}",
                    recommendation="结合 dmesg 核查首次错误触发时间线与关联事件。",
                )
            )

        if keepalive_kv:
            missed = int(keepalive_kv.get("missed", "0") or 0)
            to_cnt = int(keepalive_kv.get("timeout_count", "0") or 0)
            if missed > 0 or to_cnt > 0:
                findings.append(
                    Finding(
                        id=f"PROC-HOST-KEEPALIVE-{dev_label}",
                        severity="P1",
                        layer="L3",
                        title=f"Host {dev_label} 心跳存在丢拍或超时",
                        evidence=f"missed={missed}, timeout_count={to_cnt}, timeout_ms={keepalive_kv.get('timeout_ms', '?')}",
                        recommendation="检查 Slave 侧是否卡死、复位或链路抖动。",
                    )
                )

        # Detect BAR MMIO all-1s (0xffffffff) in handshake
        if hs_kv:
            h_magic = hs_kv.get("host_magic", "").lower()
            s_magic = hs_kv.get("slave_magic", "").lower()
            if h_magic == "0xffffffff" or s_magic == "0xffffffff":
                ka_note = "（注意 keepalive enabled=0，故 status 仍可能滞留 ready）" if keepalive_kv.get("enabled") == "0" else ""
                findings.append(
                    Finding(
                        id=f"PROC-MMIO-ALL-ONES-{dev_label}",
                        severity="P0",
                        layer="L2",
                        title=f"Host {dev_label} 握手区读取全 0xFFFFFFFF，PCIe BAR MMIO 已不可达{ka_note}",
                        evidence=f"host_magic={h_magic}, slave_magic={s_magic}, desc_pool_phys={hs_kv.get('desc_pool_phys', '?')}",
                        recommendation="子卡疑似经历复位/断链导致 PCI Config Space 丢失（检查 lspci Mem-/BusMaster- 与上游桥 SDES+）；须完整逆序卸载驱动并 remove/rescan 后重载。",
                    )
                )
            elif hs_kv.get("desc_pool_size") == "0":
                findings.append(
                    Finding(
                        id=f"PROC-HOST-DESCPOOL-{dev_label}",
                        severity="P0",
                        layer="L3",
                        title=f"Host {dev_label} 握手区 desc_pool_size=0",
                        evidence=f"host_state={hs_kv.get('host_state', '?')}, slave_state={hs_kv.get('slave_state', '?')}, desc_pool_size=0",
                        recommendation="Slave HDMA descriptor pool 未发布，检查 Slave 驱动加载与 BAR4 映射。",
                    )
                )

        dma_dir = dev_dir / "hdma" if (dev_dir / "hdma").is_dir() else dev_dir / "dma"
        if dma_dir.is_dir():
            hdma_st = parse_kv_file(read_text(dma_dir / "status")) if (dma_dir / "status").is_file() else {}
            if hdma_st.get("generation"):
                gens["hdma"] = hdma_st["generation"]
            if hdma_st.get("state") and hdma_st["state"].upper() != "READY":
                findings.append(
                    Finding(
                        id=f"PROC-HDMA-STATE-{dev_label}",
                        severity="P0",
                        layer="L4",
                        title=f"Host {dev_label} HDMA 引擎状态异常 ({hdma_st['state']})",
                        evidence=f"state={hdma_st['state']}, desc_pool={hdma_st.get('desc_pool', '?')}",
                        recommendation="检查 HDMA 初始化与设备生命周期状态；参考 rules/diag-throughput-and-xfer.md。",
                    )
                )
            regs_txt = read_text(dma_dir / "regs") if (dma_dir / "regs").is_file() else ""
            if regs_txt and re.search(r"0xffffffff\s+0xffffffff\s+0xffffffff\s+0xffffffff", regs_txt, re.I):
                findings.append(
                    Finding(
                        id=f"PROC-HDMA-REGS-ALL-ONES-{dev_label}",
                        severity="P0",
                        layer="L2",
                        title=f"Host {dev_label} HDMA 硬件寄存器读取全 0xFFFFFFFF",
                        evidence="hdma/regs ctrl/status/int_status/cycle = 0xffffffff",
                        recommendation="确认 PCIe BAR2 访问失效（与 Control Mem-/BusMaster- 或断链强相关），不可在当前状态提交 DMA，须先排查复位并完整重载。",
                    )
                )
            stats_txt = read_text(dma_dir / "stats") if (dma_dir / "stats").is_file() else ""
            if stats_txt:
                for line in stats_txt.splitlines():
                    parts = line.split()
                    if len(parts) >= 5 and parts[0] in ("h2d", "d2h"):
                        req_err = int(parts[3]) if parts[3].isdigit() else 0
                        if req_err > 0:
                            findings.append(
                                Finding(
                                    id=f"PROC-HDMA-REQERR-{dev_label}-{parts[0]}",
                                    severity="P0",
                                    layer="L4",
                                    title=f"Host {dev_label} HDMA {parts[0]} 存在请求错误 (req_error={req_err})",
                                    evidence=line.strip(),
                                    recommendation="核查 hdma/channels aborts/resets 与 dmesg 错误栈；参考 rules/diag-throughput-and-xfer.md。",
                                )
                            )
                for m in re.finditer(r"((?:rd|wr)\.frontier_anomalies)\s*=\s*(\d+)", stats_txt):
                    if int(m.group(2)) > 0:
                        findings.append(
                            Finding(
                                id=f"PROC-HDMA-FRONTIER-{dev_label}-{m.group(1)}",
                                severity="P1",
                                layer="L4",
                                title=f"Host {dev_label} HDMA 出现 {m.group(1)}={m.group(2)}",
                                evidence=m.group(0),
                                recommendation="检查 DMA 完成顺序、中断路由与链路稳定性。",
                            )
                        )
            ch_txt = read_text(dma_dir / "channels") if (dma_dir / "channels").is_file() else ""
            if ch_txt:
                for line in ch_txt.splitlines():
                    parts = line.split()
                    if len(parts) >= 11 and parts[0].isdigit() and parts[1] in ("h2d", "d2h"):
                        aborts = int(parts[8]) if parts[8].isdigit() else 0
                        resets = int(parts[9]) if parts[9].isdigit() else 0
                        if aborts > 0 or resets > 0:
                            findings.append(
                                Finding(
                                    id=f"PROC-HDMA-CH-{dev_label}-ch{parts[0]}",
                                    severity="P0",
                                    layer="L4",
                                    title=f"Host {dev_label} HDMA ch{parts[0]} ({parts[1]}) 出现 abort/reset",
                                    evidence=line.strip(),
                                    recommendation="使用 --include-regs 采集 hdma/regs 并交叉核查链路 AER 与 DMAR 日志。",
                                )
                            )
            win_txt = read_text(dma_dir / "windows") if (dma_dir / "windows").is_file() else ""
            if win_txt:
                for line in win_txt.splitlines():
                    parts = line.split()
                    if len(parts) >= 11 and parts[0].isdigit():
                        defers = int(parts[10]) if parts[10].isdigit() else 0
                        if defers > 100:
                            findings.append(
                                Finding(
                                    id=f"PROC-HDMA-WIN-DEFER-{dev_label}-w{parts[0]}",
                                    severity="P2",
                                    layer="L4",
                                    title=f"Host {dev_label} C2C HDMA 动态窗口存在频繁暂缓 (defers={defers})",
                                    evidence=line.strip(),
                                    recommendation="核查多芯静态 aperture 覆盖范围或减少跨地址段并发争抢；参考 rules/diag-throughput-and-xfer.md。",
                                )
                            )

        msg_dir = dev_dir / "msg" if (dev_dir / "msg").is_dir() else dev_dir / "mmio"
        if msg_dir.is_dir():
            mstats = read_text(msg_dir / "stats") if (msg_dir / "stats").is_file() else ""
            for line in mstats.splitlines():
                parts = line.split()
                if len(parts) >= 9 and parts[0] in ("ctrl", "data", "debug"):
                    ring_full = int(parts[5]) if parts[5].isdigit() else 0
                    inv_magic = int(parts[6]) if parts[6].isdigit() else 0
                    no_handle = int(parts[7]) if parts[7].isdigit() else 0
                    stale_drop = int(parts[8]) if parts[8].isdigit() else 0
                    if inv_magic > 0 or ring_full > 0 or no_handle > 0 or stale_drop > 0:
                        sev = "P0" if inv_magic > 0 else "P1"
                        findings.append(
                            Finding(
                                id=f"PROC-MSG-ERR-{dev_label}-{parts[0]}",
                                severity=sev,
                                layer="L4",
                                title=f"Host {dev_label} MMIO {parts[0]} 通道存在异常计数",
                                evidence=f"ring_full={ring_full}, invalid_magic={inv_magic}, no_handle={no_handle}, stale_drop={stale_drop}",
                                recommendation="检查 msg/rings 水位与对端中断/消费状态；参考 rules/diag-throughput-and-xfer.md。",
                            )
                        )
            mrings = read_text(msg_dir / "rings") if (msg_dir / "rings").is_file() else ""
            for line in mrings.splitlines():
                parts = line.split()
                if len(parts) >= 10 and parts[0] in ("ctrl", "data", "debug") and parts[9] == "0":
                    findings.append(
                        Finding(
                            id=f"PROC-MSG-RING-INVALID-{dev_label}-{parts[0]}-{parts[1]}",
                            severity="P0",
                            layer="L4",
                            title=f"Host {dev_label} MMIO {parts[0]} {parts[1]} ring valid=0",
                            evidence=line.strip(),
                            recommendation="该消息环未初始化或 wp/rp 指针异常，检查握手状态与对端驱动。",
                        )
                    )

        unique_gens = {v for v in gens.values() if v}
        if len(unique_gens) > 1:
            findings.append(
                Finding(
                    id=f"GATE2-GEN-MISMATCH-{dev_label}",
                    severity="P1",
                    layer="L3",
                    title=f"Host {dev_label} 采集窗口内发生跨 reset generation 跳变",
                    evidence=f"generations={gens}",
                    recommendation="遵循 Gate 2：本次快照跨越了设备复位，不可合并解读各文件计数，请在设备稳定后重新采集。",
                )
            )

        info["devices"].append(dev_rec)

    return info


def analyze_proc_ep(ep_dir: Path, findings: list[Finding]) -> dict[str, Any]:
    info: dict[str, Any] = {"devices": []}
    if not ep_dir.is_dir():
        return info

    for dev_dir in sorted(ep_dir.glob("dev*")):
        if not dev_dir.is_dir():
            continue
        dev_label = dev_dir.name
        st = parse_kv_file(read_text(dev_dir / "status")) if (dev_dir / "status").is_file() else {}
        info["devices"].append({"path": dev_label, "status": st})
        state = st.get("state", "")
        if state and state.upper() not in ("READY", "ABSENT"):
            findings.append(
                Finding(
                    id=f"PROC-EP-STATE-{dev_label}",
                    severity="P0",
                    layer="L3",
                    title=f"Slave {dev_label} 状态非 READY（当前 {state}）",
                    evidence=f"state={state}, handshake={st.get('handshake', '?')}, last_error={st.get('last_error', '?')}",
                    recommendation="核对 Slave handshake 与 pcieep_runtime DTS 配置；参考 rules/diag-enum-and-boot.md。",
                )
            )
    return info


def analyze_proc_vnet(vnet_dir: Path, findings: list[Finding]) -> list[dict[str, Any]]:
    nets: list[dict[str, Any]] = []
    if not vnet_dir.is_dir():
        return nets

    for if_dir in sorted(vnet_dir.iterdir()):
        if not if_dir.is_dir():
            continue
        stats = parse_kv_file(read_text(if_dir / "stats")) if (if_dir / "stats").is_file() else {}
        link_txt = read_text(if_dir / "link").strip() if (if_dir / "link").is_file() else ""
        nets.append({"ifname": if_dir.name, "stats": stats, "link": link_txt})

        for key, sev, msg in [
            ("dma_error", "P0", "VNet 底层 HDMA 报错"),
            ("dma_reset", "P0", "VNet 触发底层 DMA 复位"),
            ("stale_generation", "P1", "VNet 检测到跨复位 stale generation"),
            ("rx_refill_fail", "P1", "VNet 接收缓冲区补给失败"),
            ("tx_dropped", "P1", "VNet 发送丢包"),
            ("rx_dropped", "P1", "VNet 接收丢包"),
        ]:
            val = int(stats.get(key, "0") or 0)
            if val > 0:
                findings.append(
                    Finding(
                        id=f"PROC-VNET-{if_dir.name}-{key}",
                        severity=sev,
                        layer="L4",
                        title=f"VNet 接口 {if_dir.name} 存在 {msg} ({key}={val})",
                        evidence=f"if={if_dir.name}, {key}={val}",
                        recommendation="核对两端 MTU 是否按先 Host 后 EP 顺序对齐，以及底层 HDMA 与 NAPI/CPU 负载；参考 rules/diag-throughput-and-xfer.md。",
                    )
                )
    return nets


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# AXHelix PCIe 离线自动体检摘要")
    lines.append("")

    meta = report.get("meta", {})
    if meta:
        lines.append(
            f"- **主机 / 架构 / 内核**：`{meta.get('hostname', 'n/a')}` / `{meta.get('arch', 'n/a')}` / `{meta.get('kernel', 'n/a')}`"
        )
        lines.append(f"- **识别角色**：`{meta.get('detected_role', 'unknown')}`（root={meta.get('is_root', '?')}）")
    iommu = report.get("iommu", {})
    lines.append(f"- **IOMMU 状态**：`{iommu.get('active')}`（{iommu.get('note', 'n/a')}）")

    all_devs = report.get("pci_devices", [])
    by_bdf = {d["bdf"]: d for d in all_devs}
    ax_devs = [d for d in all_devs if d.get("is_axera")]
    if ax_devs:
        shown: list[tuple[str, dict[str, Any]]] = []
        seen: set[str] = set()
        for d in ax_devs:
            if d["bdf"] not in seen:
                shown.append(("AXHelix EP", d))
                seen.add(d["bdf"])
            pbdf = d.get("parent_bdf")
            if pbdf and pbdf in by_bdf and pbdf not in seen:
                shown.append(("Upstream Bridge", by_bdf[pbdf]))
                seen.add(pbdf)
        lines.append(f"- **已发现 AXHelix PCIe 设备**：{len(ax_devs)} 个（含对应上游桥共展示 {len(shown)} 项）")
        lines.append("")
        lines.append("| 角色 | BDF | ID | Control(Mem/BM) | LnkCap | LnkSta | MPS / MRRS | CommClk | AER (UE/CE) |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for role_lbl, d in shown:
            ue = ",".join(sorted(set(d.get("ue_active", [])))) or "none"
            ce = ",".join(sorted(set(d.get("ce_active", [])))) or "none"
            mem = "+" if d.get("ctrl_mem") is True else ("-" if d.get("ctrl_mem") is False else "?")
            bm = "+" if d.get("ctrl_busmaster") is True else ("-" if d.get("ctrl_busmaster") is False else "?")
            cc = "+" if d.get("comm_clk") is True else ("-" if d.get("comm_clk") is False else "?")
            lines.append(
                f"| {role_lbl} | `{d['bdf']}` | `{d.get('vendor_device') or 'n/a'}` | Mem{mem} BM{bm} "
                f"| {d['lnkcap_speed']} {d['lnkcap_width']} | {d['lnksta_speed']} {d['lnksta_width']} "
                f"| {d.get('devctl_mps') or '?'}B / {d.get('devctl_mrrs') or '?'}B | {cc} | UE:{ue} / CE:{ce} |"
            )
    else:
        lines.append(f"- **PCI 设备数**：总计 {len(all_devs)} 个（未发现 `1f4b:*` AXHelix EP 设备）")

    lines.append("")
    findings = report.get("findings", [])
    if not findings:
        lines.append("## 体检结论")
        lines.append("")
        lines.append("未在已提供证据中检出明显异常（`P0/P1/P2 = 0`）。若业务仍有问题，请补充缺失层次日志或执行 `pcie_tool` 主动验证。")
    else:
        counts = {"P0": 0, "P1": 0, "P2": 0, "INFO": 0}
        for f in findings:
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1
        lines.append(
            f"## 检出异常清单（P0: {counts['P0']} | P1: {counts['P1']} | P2: {counts['P2']} | INFO: {counts['INFO']}）"
        )
        lines.append("")
        lines.append("| ID | 严重度 | 层级 | 异常描述 | 关键证据 | 下一步建议 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        sev_order = {"P0": 0, "P1": 1, "P2": 2, "INFO": 3}
        for f in sorted(findings, key=lambda x: (sev_order.get(x["severity"], 9), x["layer"], x["id"])):
            ev = str(f["evidence"]).replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| `{f['id']}` | **{f['severity']}** | {f['layer']} | {f['title']} | `{ev}` | {f['recommendation']} |"
            )

    lims = report.get("limitations", [])
    if lims:
        lines.append("")
        lines.append("## 采集限制与待补采项")
        lines.append("")
        for item in lims:
            lines.append(f"- {item}")

    return "\n".join(lines) + "\n"


def load_bundle(bundle_path: Path) -> tuple[Path, tempfile.TemporaryDirectory[str] | None]:
    if bundle_path.is_dir():
        return bundle_path, None
    if bundle_path.is_file() and (bundle_path.name.endswith(".tar.gz") or bundle_path.name.endswith(".tgz")):
        tmp = tempfile.TemporaryDirectory(prefix="axhelix_pcie_parse_")
        with tarfile.open(bundle_path, "r:gz") as tf:
            for member in tf.getmembers():
                p = Path(member.name)
                if p.is_absolute() or ".." in p.parts:
                    raise ValueError(f"unsafe tar entry: {member.name}")
            tf.extractall(tmp.name)
        children = [p for p in Path(tmp.name).iterdir() if p.is_dir()]
        root = children[0] if len(children) == 1 else Path(tmp.name)
        return root, tmp
    raise ValueError(f"unsupported --input path: {bundle_path}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyze AXHelix PCIe diagnostic bundles or raw logs.")
    ap.add_argument("--input", type=Path, help="collect_pcie_diag.sh output directory or .tar.gz archive")
    ap.add_argument("--lspci", type=Path, help="Standalone lspci -vvv output file")
    ap.add_argument("--dmesg", type=Path, help="Standalone dmesg log file")
    ap.add_argument("--dts", type=Path, help="Standalone board .dts or exported device_tree_pcie.txt")
    ap.add_argument("--cmdline", type=Path, help="Standalone /proc/cmdline file")
    ap.add_argument("--proc-host", type=Path, help="Standalone host proc snapshot dir")
    ap.add_argument("--proc-ep", type=Path, help="Standalone ep proc snapshot dir")
    ap.add_argument("--proc-vnet", type=Path, help="Standalone pcie_net proc snapshot dir")
    ap.add_argument("--format", choices=("md", "json", "both"), default="md")
    ap.add_argument("--json-out", type=Path, help="Optional file path to save JSON output")
    args = ap.parse_args()

    if not any([args.input, args.lspci, args.dmesg, args.dts, args.proc_host, args.proc_ep, args.proc_vnet]):
        ap.error("provide --input or at least one standalone input (--lspci/--dmesg/--dts/--proc-*)")

    tmp_ctx = None
    bundle_dir: Path | None = None
    try:
        if args.input:
            bundle_dir, tmp_ctx = load_bundle(args.input)

        meta: dict[str, str] = {}
        limitations: list[str] = []
        cmdline_txt = ""
        sysfs_txt = ""
        lspci_nn_txt = ""
        lspci_txt = ""
        dmesg_txt = ""
        dts_txt = ""

        if bundle_dir:
            if (bundle_dir / "meta.txt").is_file():
                meta = parse_kv_file(read_text(bundle_dir / "meta.txt"))
            if (bundle_dir / "limitations.txt").is_file():
                limitations = [ln.strip() for ln in read_text(bundle_dir / "limitations.txt").splitlines() if ln.strip()]
            if (bundle_dir / "cmdline.txt").is_file():
                cmdline_txt = read_text(bundle_dir / "cmdline.txt")
            if (bundle_dir / "sysfs" / "pci_iommu_summary.txt").is_file():
                sysfs_txt = read_text(bundle_dir / "sysfs" / "pci_iommu_summary.txt")
            if (bundle_dir / "lspci_nn.txt").is_file():
                lspci_nn_txt = read_text(bundle_dir / "lspci_nn.txt")
            for cand in ("lspci_all_vvv.txt", "lspci_axera_vvv.txt", "lspci_target_vvv.txt"):
                p = bundle_dir / cand
                if p.is_file() and p.stat().st_size > 0:
                    lspci_txt = read_text(p)
                    break
            for cand in ("dmesg_pcie.txt", "dmesg_tail.txt"):
                p = bundle_dir / cand
                if p.is_file() and p.stat().st_size > 0:
                    dmesg_txt = read_text(p)
                    break
            dt_file = bundle_dir / "dts" / "device_tree_pcie.txt"
            if dt_file.is_file():
                dts_txt = read_text(dt_file)

        if args.cmdline:
            cmdline_txt = read_text(args.cmdline)
        if args.lspci:
            lspci_txt = read_text(args.lspci)
        if args.dmesg:
            dmesg_txt = read_text(args.dmesg)
        if args.dts:
            dts_txt = read_text(args.dts)

        findings: list[Finding] = []
        iommu_active, iommu_note = detect_iommu_active(cmdline_txt, sysfs_txt, dmesg_txt)
        vd_index = extract_vd_index(lspci_nn_txt, sysfs_txt)
        devices = parse_lspci_vvv(lspci_txt, vd_index)
        analyze_lspci(devices, iommu_active, iommu_note, findings)
        analyze_dmesg(dmesg_txt, findings)
        dts_summary = analyze_dts(dts_txt, findings)

        host_proc_dir = args.proc_host or (bundle_dir / "proc" / "ax_proc_pcie_host" if bundle_dir else None)
        ep_proc_dir = args.proc_ep or (bundle_dir / "proc" / "ax_proc_pcie_ep" if bundle_dir else None)
        vnet_proc_dir = args.proc_vnet or (bundle_dir / "proc" / "pcie_net" if bundle_dir else None)

        host_info = analyze_proc_host(host_proc_dir, findings) if host_proc_dir else {}
        ep_info = analyze_proc_ep(ep_proc_dir, findings) if ep_proc_dir else {}
        vnet_info = analyze_proc_vnet(vnet_proc_dir, findings) if vnet_proc_dir else []

        if bundle_dir and (bundle_dir / "lsusb.txt").is_file():
            lsusb_txt = read_text(bundle_dir / "lsusb.txt")
            if "32c9:1000" in lsusb_txt and not any(d.is_axera for d in devices):
                findings.append(
                    Finding(
                        id="USB-ROM-DL-MODE",
                        severity="P0",
                        layer="L2",
                        title="检测到 AXHelix 处于 ROM USB 下载模式（32c9:1000），未进入 PCIe 启动",
                        evidence="lsusb contains ID 32c9:1000 and lspci has no 1f4b:* device",
                        recommendation="检查板卡启动拨码与 NOR SPL 烧录状态，恢复 NOR 启动并重新上电/复位。",
                    )
                )

        report = {
            "meta": meta,
            "iommu": {"active": iommu_active, "note": iommu_note},
            "pci_devices": [asdict(d) for d in devices],
            "dts": dts_summary,
            "host_proc": host_info,
            "ep_proc": ep_info,
            "vnet_proc": vnet_info,
            "findings": [asdict(f) for f in findings],
            "limitations": limitations,
        }

        if args.json_out:
            args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if args.format == "json":
            print(json.dumps(report, ensure_ascii=False, indent=2))
        elif args.format == "md":
            print(render_markdown(report), end="")
        else:
            print(render_markdown(report))
            print("--- JSON ---")
            print(json.dumps(report, ensure_ascii=False, indent=2))

        return 0
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
