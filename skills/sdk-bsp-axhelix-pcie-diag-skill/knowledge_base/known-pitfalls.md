# AXHelix PCIe 高频已知坑点映射库

本表沉淀 AXHelix 源码实证与实测验证过的高频陷阱，用于快速匹配“症状 → 校验点 → 根因 → 修复”。

| ID | 现象 / 报错特征 | 快速核验方式 | 根因 | 正确处理 |
| --- | --- | --- | --- | --- |
| **P1** | RC 驱动 probe 报 `missing ctrl-id` | 检查板级 DTS 属性名 | 误沿用旧文档中的 `ctl-id` | 改为源码真实属性名 **`ctrl-id`** |
| **P2** | `pcie0_rc`（x8）与 `pcie1_rc` 同时启用报 `-EBUSY` 或先建链路断开 | 检查 DTS `num-lanes` 与启用的端口组合 | `PCIe5_0` x8 占用 PHY0+PHY1，与 `PCIe5_1` 共享 PHY1 | 跑 `PCIe5_0` x8 时禁用 `PCIe5_1`；需双口时将 `PCIe5_0` 设为 x4 |
| **P3** | `pcie3_rc` probe 报 `ComboPHY is owned by another function` | 检查板级 DTS 中 ComboPHY 外设节点 | `PCIe3` 与其他外设共享 ComboPHY 互斥锁 | 同一板级配置中仅保留一个 ComboPHY 功能为 `okay` |
| **P4** | `pcie3_rc` 建链日志反复尝试 Gen4/Gen5 或警告未达目标 | 检查板级 DTS `&pcie3_rc` 的 `max-link-speed` | `axhelix.dtsi` 默认写了 `<5>`，超出 Gen3 物理上限 | 在板级 DTS 显式覆写 `max-link-speed = <3>;` |
| **P5** | RC 下游旧 PCIe 设备中断注册失败或 `irq=0` | `lspci -vvv` 查设备是否支持 MSI/MSI-X | AXHelix RC 无 INTx `interrupt-map`，`map_irq` 返回 `0` | 确保下游驱动启用 MSI / MSI-X |
| **P6** | 仅停在 Gen1 误判为链路故障 | 确认当前是 ROM 还是 SPL/Linux 阶段；查两端 `LnkCap` | ROM 阶段刻意锁 Gen1；或对端自身 `LnkCap` 低于目标速率 | 在 SPL/Linux 阶段验证，并对照两端 `LnkCap`/`LnkCtl2` |
| **P7** | `lspci` 看到 `32c9:1000` USB 设备而无 `1f4b:8860` | `lsusb` + 卡端串口 | 卡处于 ROM USB 下载模式而非 NOR 启动 | 检查启动拨码/模式并用 AXDL 正确烧写 `AXHelix_card` AXP 后恢复 NOR 启动 |
| **P8** | Host 找不到 `/proc/ax_proc/pcie/host/.../mmio` 或 `dma` | `ls /proc/ax_proc/pcie/host/card0/dev0/` | 新版 Host 驱动已重构为 `msg/` 与 `hdma/`（或 `axdma/`），由 `core`+`xfer` 直接挂载 | 使用新路径；Slave 侧 `/proc/ax_proc/pcie/ep/` 仍为 `mmio/` 和 `dma/` |
| **P9** | 仅 `rmmod ax_pcieh_xfer` 再 `insmod` 后设备一直 `DOWN` | `cat /proc/ax_proc/pcie/host/card0/dev0/status` | 卸载 `xfer` 触发物理复位并将 `core` 状态置 `DOWN`，不支持仅重载 `xfer` | 完整逆序卸载 `vnet→dbg→xfer→core` 后再按序重载 |
| **P10** | x86 开启 `intel_iommu=on` 后报 `Device-TLB Invalidation Time-out Error` / `soft lockup` | `lspci -vvv` 查 `ATSCtl: Enable+`；检查 `/sys/class/iommu` | IOMMU + PCIe ATS 同时启用触发 Device-TLB 失效超时 | 保留 IOMMU，在 Host GRUB 追加 **`pci=noats`**（全局生效，须重启确认） |
| **P11** | VFIO 虚拟机启动报 `spl_dma_failed=-110`，宿主机报 `INTR-REMAP` | 对比 guest `dmesg` 与宿主机 `dmesg` | 旧版 Host 驱动使用虚拟缓存 MSI-X 地址，未读取物理 MSI-X 路由 | 升级为支持 VFIO 物理 MSI-X 路由读取的 Host 驱动并匹配 guest 内核编译 |
| **P12** | VFIO 虚拟机卸载驱动报 `device_reset_failed ret=-25` 或热复位后 `MalfTLP`/`DPC` | 检查宿主机与虚拟机 `lspci -vvv` MPS 及 `pcieh_reset` 日志 | 虚拟桥 SBR 返回 `-ENOTTY`；非标准 chip reset 会把 EP MPS 重置为 512B 与 256B 上游冲突 | 使用包含 VFIO SBR ROM 确认逻辑的驱动；保持 SBR 路径与两端 MPS 一致 |
| **P13** | 修改 VNet MTU 到 9000 返回 `EINVAL` 或大包丢包 | 核查两端修改顺序与当前 MTU | EP 驱动 `change_mtu` 会校验 Host 共享 MTU | 先两端 DOWN → **先改 Host MTU → 再改 EP MTU** → 两端 UP |
| **P14** | 加载 `ax_pcieh_vnet` 报错 `ret=-11`（`-EAGAIN`） | 检查 Host `devN/status` | Slave 尚未进入 `READY` | 等 `status` 为 `READY` 后再 `insmod ax_pcieh_vnet.ko` |
| **P15** | 改了 SPL `link_speed` 却未生效，或 Gen3 写错成 Gen4 | 检查 `pcie.c` `pcie_ctrl_info_table[]` 与是否重烧 AXP | 1) 未重烧 NOR AXP（仅替换 PAC 不更新 SPL）；2) 把 Gen3 误写成 `(1<<2)=4` | 速率为编号 1..5；修改 SPL 后必须重新编译并烧录 AXP 到 NOR |
| **P16** | `pcie_tool dma --check full` 通过但误以为校验了每次传输 | 查看 `pcie_tool --help` 说明 | `dma --check crc32\|full` 每个 task 仅在结束时校验最终 buffer 一次，不逐次独立校验 `--count` 每帧 | 需要严格数据完整性验证时结合多轮独立随机 seed 与低 count 组合验证 |
| **P17** | `status` 仍显示 `ready`，但 `handshake`/`hdma/regs` 全 `0xFFFFFFFF`、`time_sync` 报 `ret=-71` | `lspci -d 1f4b: -nn -vvv` 查 `Control: Mem- BusMaster-` 与上游桥 `SDES+` | 子卡静默复位/断链导致 PCI Config Space 清零，而 `keepalive enabled=0` 未触发状态转 `DOWN` | 查卡端串口定位复位原因，再按完整逆序卸载驱动 + remove/rescan + 按序重载 |
