# 枚举失败、BAR/ReBAR、PCIe-NOR Boot、热复位与虚拟化诊断

本规则用于定位 **L2（枚举与资源）** 与 **L3（启动、握手、热复位与虚拟化）** 故障。进入本规则前，先确认 L1 物理链路或枚举现象已采集。

## 1. 枚举失败排查（`lspci` 看不到目标设备）

### 1.1 AXHelix 作为 RC 扫不到下游 EP（NVMe/网卡/加速卡）

按顺序检查以下 6 点：

1. **检查 `dmesg` 探针错误**：
   - `missing ctrl-id` / `invalid ctrl-id` → DTS 属性写错（误写 `ctl-id`）或超出 `0..3`。
   - `failed to initialize PCIe PHY` 返回 `-EBUSY` → 检查是否同时启用了 `pcie0_rc`（x8）与 `pcie1_rc`（PHY1 冲突），或 `pcie3_rc` 与同组 ComboPHY 外设冲突（日志含 `ComboPHY is owned by another function`）。
   - `missing MSI IRQ` / `failed to get button reset` / `failed to get PCIe clocks` → 核对 `axhelix.dtsi` 对应节点时钟、复位、中断及 `phys` 引用是否被板级 DTS 误覆盖。
2. **核对 PERST# 与供电时序**：确认下游卡已上电、板级 `reset-gpios` 极性与 `pinctrl` 匹配（`pcie-axera.c` probe 时会先拉高逻辑断言 100 ms、停链 100 ms，初始化 PHY 后延迟 100 ms 释放并再等 100 ms）。
3. **核对空槽与超时**：`dw_pcie_wait_for_link()` 超时在 `pcie-axera.c` 中允许空槽继续完成 RC 初始化（不会导致 probe 失败），因此看到 `root complex initialized` 并不代表链路已通，必须确认日志中是否出现 `PCIe<N> link ready at Gen<X>`；若无该行，立即转 `rules/diag-link-clock-phy.md`。
4. **下游设备依赖 INTx**：AXHelix RC 仅支持 MSI/MSI-X（`map_irq` 返回 `0`）。若下游老设备驱动强依赖 legacy INTx，会出现中断申请失败或探测中断，需确认设备驱动已启用 MSI/MSI-X。
5. **U-Boot RC 阶段扫不到 SSD**：确认 `AXHelix_ssd` / `AXHelix_ssd_m2` 工程中 SPL 未把 `PCIe5_2` 配成 `PCIE_FIXED_RC` 或 `EXTRA_EP`；确认 U-Boot `pci enum` 日志及 PERST# 延迟是否满足特定 NVMe 盘的冷启动要求。

### 1.2 Host 扫不到 AXHelix EP 卡（`lspci -d 1f4b:` 为空）

1. **确认卡端启动模式与 NOR SPL**：
   - 核对板卡拨码/启动方式为 NOR 启动，且已通过 AXDL 烧录**对应 card 工程**的 AXP（含正确的 `spl`）。
   - 抓板卡串口日志，确认 SPL 已运行且打印 `PCIe early: init host_ep <N>`、`CHIP_INIT_READY` 与 `DDR_INIT_DONE`；若完全无输出，先查供电、拨码与 NOR 烧录，不要在 Host 端空查。
   - 若 Host 上出现 USB 设备 `32c9:1000`，说明卡停留在 ROM USB 下载模式而非正常 NOR 启动。
2. **确认 Host 端上电时机与热重扫**：
   - 若板卡晚于 Host BIOS 上电完成，BIOS 阶段未枚举到设备。确认卡已运行到 SPL 后，可在获得用户确认后执行桥端重扫：
     ```bash
     echo 1 > /sys/bus/pci/rescan
     lspci -d 1f4b: -vvv
     ```
3. **核对控制器与物理槽位一致**：SPL `default_host_ep` 必须指向实际接入金手指的控制器（如默认 `PCIE5_0`，`AXHelix_ssd_m2` 为 `PCIE5_1`）。
4. **仍不可见**：转 `rules/diag-link-clock-phy.md` 检查 REFCLK、CC/SRIS、Lane Reversal 与链路训练。

## 2. BAR / Resizable BAR（ReBAR）分配失败

常见现象：`dmesg` 出现 `rebar BAR0 mask=...`、`BAR 0: no space for`、`can't assign` 或 `ax_pcieh_core` probe 失败。

- **机制说明**：`ax_pcieh_core` 支持模块参数 `bar0_size_mb`（必须为 2 的幂，默认 `1` MiB），通过 ReBAR 能力重设 BAR0/BAR2/BAR4 大小并重新分配资源。
- **排查步骤**：
  1. 用 `lspci -s <BDF> -vvv` 检查 `Capabilities: ... Physical Resizable BAR` 与当前 `Region 0/2/4` 分配结果（是否显示 `[unassigned]` 或 `[disabled]`）。
  2. 检查 Host BIOS 是否开启 **Above 4G Decoding** 与 **Resizable BAR Support**；部分旧主板或虚拟桥窗口较小，放大 `bar0_size_mb` 会因上游桥 64-bit prefetchable window 不足而失败。
  3. 检查内核参数是否包含 `pci=realloc` / `pci=nocrs` 影响，或回退到默认 `insmod ax_pcieh_core.ko bar0_size_mb=1` 验证是否为大 BAR 窗口受限。
  4. **Chip Reset 后 BAR 清零**：若板卡经过 chip reset 而 Host 未 remove/rescan，EP 配置空间 BAR 会归零导致访问全 `0xFFFFFFFF`，必须先移除设备再 rescan 让内核重新编程 BAR。

## 3. PCIe-NOR Boot 卡死与握手失败

正常状态迁移链：`CHIP_INIT_READY → DDR_INIT_DONE → SYSTEM_BOOT_DONE → READY`。

| 卡住位置 / 现象 | 关键取证点 | 常见根因与处理 |
| --- | --- | --- |
| 卡在 `INIT` / 未达 `DDR_INIT_DONE` | 卡端串口 SPL 日志 | NOR SPL 启动失败或 DDR 初始化异常；排查板卡 DDR/SPL 镜像而非 Host 驱动 |
| `pac_not_found` | Host `dmesg` | 检查 `/lib/firmware/axcl/axhelix_card.pac` 文件是否存在、软链目标是否有效、权限可读，以及是否与板卡 AXP 来自同一次构建 |
| `spl_dma_failed=-110`（超时） | Host `dmesg` + 宿主机 DMAR/INTR-REMAP 日志 + `/proc/ax_proc/pcie/host/cardN/devN/irq` | 优先检查 MSI/MSI-X 中断是否被阻塞（物理机核对 IRQ，VFIO 虚拟机必查宿主机 `INTR-REMAP` 报错，见第 5 节）与 `bar` 映射是否有效 |
| PAC 下载完成但未达 `SYSTEM_BOOT_DONE` | 卡端串口 U-Boot / Kernel 日志 | 内核/DTB/rootfs 启动异常、PAC 镜像损坏或不匹配 |
| 卡已起 Linux 但 Host 未达 `READY` | Host `handshake` + `keepalive` + `lifecycle`；Slave `lsmod` 与 `/proc/ax_proc/pcie/ep/dev0/handshake` | Slave 未加载 `ax_pcieep_core`/`ax_pcieep_xfer`；Slave `pcieep_runtime` DTS 中 `ctrl-id`/`host-chip-remap`/`c2c-map` 与 SPL 不一致；或 `ax_pcieep_core` `backend_mode` 与拓扑不匹配 |
| 多芯 C2C 仅 Root 就绪、Child 缺失 | Host `card0/topology`、`card0/devices`、`mcap`；Root Slave 串口日志 | SPL `n_downstream` 数量错误、`c2c_map` 拓扑与硬件连线不一致，或下游链路未训练成功 |

> **关键约束**：SPL 中若已由 ROMCode 建链，绝对禁止重复调用初始化重置链路，否则会破坏 Host 已映射的 BAR/iATU 通道。

## 4. 驱动卸载、热复位与生命周期异常

1. **单卸 `ax_pcieh_xfer` 后重载失败**：
   - 现象：仅执行 `rmmod ax_pcieh_xfer && insmod ax_pcieh_xfer.ko` 后设备保持 `DOWN` 无法恢复。
   - 根因：卸载 `ax_pcieh_xfer` 会触发物理复位并将 `ax_pcieh_core` 侧状态置为 `DOWN`，当前生命周期不支持仅重载 `xfer`。
   - 处理：使用完整逆序卸载（`vnet → dbg → xfer → core`）再按序加载（`core → xfer → dbg → vnet`）。
2. **`rmmod` 报错 Module is in use**：
   - 检查 `/proc/modules` 引用计数，先停用依赖该驱动的进程（`pcie_tool`、上层应用、VNet 网卡 `ip link set <dev> down`）再按逆序卸载。
3. **心跳超时与跨复位 `generation` 变化**：
   - 读取 `/proc/ax_proc/pcie/host/cardN/devN/keepalive`（`enabled`/`timeout_ms`/`missed`/`timeout_count`）与 `lifecycle`（`generation`/`first_error_reason`）。
   - 执行 `pcie_tool reboot --device 0` 后，必须使用 `pcie_tool wait-ready --device 0 --previous-device-generation <old_gen>` 等待新一代设备就绪；上层句柄与旧 session 在 `generation` 变化后必须重建。
4. **子卡静默复位 / PCI Config Space 丢失（高隐蔽陷阱）**：
   - **典型现象**：当 `keepalive` 处于 `enabled=0` 时，若子卡发生意外复位或 Surprise Down，`cardN/devN/status` 可能仍滞留 `state=ready`，但 `lspci -d 1f4b: -nn -vvv` 显示 `Control: Mem- BusMaster-`、`MSI-X: Enable-`、`CommClk-`，上游桥出现 `UESta: SDES+`，且 `cardN/devN/handshake` 与 `hdma/regs` 全部读回 `0xFFFFFFFF`，`dmesg` 周期出现 `time_sync ... periodic_failed ret=-71`。
   - **处理**：切勿仅凭 `status=ready` 误判卡正常；先核查卡端串口定位复位诱因，再经用户确认后按完整逆序卸载驱动（`vnet→dbg→xfer→core`）、必要时执行设备 remove/rescan 后按序重载。

## 5. x86 IOMMU / ATS 与 KVM/VFIO 虚拟机透传排查

### 5.1 x86 开启 IOMMU 后出现 Device-TLB Timeout / Soft Lockup

- **特征现象**：Host 内核参数含 `intel_iommu=on`（或已启用 DMAR），`lspci -vvv` 显示设备 `ATSCtl: Enable+`，运行中 `dmesg` 出现 `Device-TLB Invalidation Time-out Error` 或 `watchdog: BUG: soft lockup`。
- **判定注意**：确认 IOMMU 是否生效不能只看 `/proc/cmdline` 是否没有 `intel_iommu=off`，必须直接检查 `/sys/class/iommu/` 与 `/sys/bus/pci/devices/<BDF>/iommu_group` 是否存在。
- **处理方案**：保留 IOMMU，在 Host GRUB 内核启动参数中追加 **`pci=noats`** 并重启（需用户确认，注意该参数对主控所有 PCIe 设备全局禁用 ATS）。重启后核对 `lspci -vvv` 中 `ATSCtl: Enable-` 且 DMAR fault 为 0。

### 5.2 KVM / QEMU / VFIO 透传典型问题

1. **宿主机 `INTR-REMAP` 拦截（`spl_dma_failed=-110`）**：
   - 现象：虚拟机内 SPL DMA 超时，但通道硬件已停止且剩余字节为 0；宿主机 `dmesg` 报 `INTR-REMAP` 错误（如 compatibility-format interrupt blocked）。
   - 排查：核对 Host 驱动是否为支持 VFIO 物理 MSI-X 路由读取的修复版本（使用最新 SDK Host 驱动重编并匹配 guest 内核版本）。
2. **卸载驱动触发 SBR 报 `-ENOTTY`（-25）**：
   - 现象：虚拟桥打印 `Data Link Layer Link Active not set in 100 msec` 或旧驱动报 `device_reset_failed ret=-25`。
   - 排查：确认使用包含 QEMU/VFIO SBR ROM 状态确认逻辑的 `ax_pcieh_xfer` 驱动；若驱动日志显示 `[reboot] reset_rom_confirmed` 与 `ret=0`，则虚拟桥的 100 msec 提示可忽略。
3. **Reset 后 MPS 失配导致 MalfTLP / DPC / VM 暂停**：
   - 现象：在虚拟机中执行非标准 chip reset 后，EP 物理 MPS 恢复为 512B，而上游物理/虚拟端口仅支持 256B，随后 DMA 触发 `Malformed TLP` 或 `DPC` 导致虚拟机挂起。
   - 处理：优先保留标准 SBR 复位路径；排查时务必用 `lspci -vvv` 对照物理宿主机与虚拟机内 EP 与上游桥的 `DevCtl: MaxPayload` 保持一致。
