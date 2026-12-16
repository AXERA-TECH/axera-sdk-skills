# PCIe 分层诊断总流程（Triage Workflow）

本规则定义 AXHelix PCIe 故障诊断的统一执行顺序，确保从下到上收敛根因，不跳层盲猜。

## 1. 角色与现场判定（先定界，再查因）

先从用户输入或采集结果确认以下 4 项基本事实，缺失项直接向用户询问或用采集脚本确认：

1. **端侧角色**：
   - **Host 侧**（x86_64 或第三方 ARM64 主控，挂载 AXHelix EP 子卡，运行 `ax_pcieh_*`）；
   - **AXHelix RC 侧**（AXHelix 作为 Root Complex 挂载 NVMe SSD、网卡、Switch 或另一块 AXHelix EP，运行内核 `pcie-axera`）；
   - **AXHelix EP / Slave 侧**（`AXHelix_card` 或板卡 EP 模式，运行 NOR SPL + `ax_pcieep_*`）。
2. **连接拓扑**：单芯直连 / PCIe Switch 多芯 / C2C 级联（最多 4 芯）/ 混合拓扑。
3. **启动阶段**：ROM 阶段 / NOR SPL 阶段 / U-Boot RC 阶段 / Linux 内核枚举阶段 / 驱动加载与 PAC 下载阶段 / 运行态业务阶段。
4. **物理与虚拟化环境**：物理机裸机 vs KVM/QEMU/VFIO 虚拟机透传；IOMMU 与 ATS 状态。

## 2. 现场采集与离线解析流程

### 2.1 有设备只读执行权限时

优先在目标机运行只读脚本采集完整快照（不改硬件、不卸驱动、不写寄存器）：

```bash
bash scripts/collect_pcie_diag.sh --output /tmp/pcie_diag_bundle --tar
```

若需要检查 HDMA 硬件通道寄存器（慢节点，可能引入微秒级寄存器读取开销，仅在怀疑通道卡死或状态异常时开启）：

```bash
bash scripts/collect_pcie_diag.sh --output /tmp/pcie_diag_bundle --include-regs --tar
```

采集完成后，用解析脚本做第一轮确定性体检：

```bash
python3 scripts/parse_pcie_diag.py --input /tmp/pcie_diag_bundle --format md
```

### 2.2 仅有离线日志或零散输出时

直接把用户提供的文件交给解析脚本：

```bash
python3 scripts/parse_pcie_diag.py \
  --lspci lspci.txt \
  --dmesg dmesg.txt \
  --dts board.dts \
  --format md
```

## 3. 五级分层诊断漏斗

严格按 `L0 → L1 → L2 → L3 → L4` 逐层排除；低层未通过时，停止在高层调参。

| 层级 | 检查目标 | 最小通过判据 | 失败时跳转规则 |
| --- | --- | --- | --- |
| **L0 角色与拓扑** | 控制器选择、PHY 归属与接线匹配 | 控制器 ID 与硬件端口一致；无 `PCIe5_0 x8` 与 `PCIe5_1` 冲突；PCIe3 未与 USB3/SATA 抢占 ComboPHY | `rules/config-rc-ep.md` |
| **L1 物理链路与时钟** | REFCLK、CC/SRIS、PERST#/CLKREQ#、LTSSM 与速率宽度 | 链路进入 L0；`LnkSta` Speed/Width 达到预期且不回退；无持续 AER 报错 | `rules/diag-link-clock-phy.md` |
| **L2 枚举与资源** | 设备发现、BAR/ReBAR、MSI/MSI-X、IOMMU | `lspci -nn` 可见目标 BDF（AXHelix EP 为 `1f4b:8860`）；BAR 分配成功；MSI/MSI-X 正常；无 DMAR/ATS 错误 | `rules/diag-enum-and-boot.md` |
| **L3 启动与生命周期** | NOR SPL→PAC 启动、握手、心跳、热复位 | `/proc/ax_proc/pcie/host/cardN/devN/status` 显示 `state=READY`、`io_blocked=0`、`last_error=none`；`generation` 稳定 | `rules/diag-enum-and-boot.md` |
| **L4 数据面与吞吐** | HDMA、MMIO、VNet 功能校验与性能 | `pcie_tool` 数据校验 PASS；`req_error`/`aborts`/`ring_full`/`dma_error` 为 0；同口径吞吐达标 | `rules/diag-throughput-and-xfer.md` |

## 4. 四条证据门禁（强制执行）

1. **多源交叉印证**：单条异常日志只能作为线索。形成根因结论前，至少关联以下三类证据中的两类以上：
   - PCIe 配置空间与链路状态（`lspci -vvv` 的 `LnkCap`/`LnkSta`/`LnkCtl`/`DevCtl`/`AER`）；
   - 内核与启动日志（`dmesg`、SPL/U-Boot 串口日志）；
   - 驱动运行态快照（Host `/proc/ax_proc/pcie/host/`、Slave `/proc/ax_proc/pcie/ep/` 或 `/proc/pcie_net/`）。
2. **`generation` 一致性核验**：读取多份 `/proc` 文件或前后快照对比时，核对 `device_generation` / `generation`；若前后不一致说明中途发生过 reset/remove，必须按代次分段分析。
3. **置信度分级**：
   - `Confirmed`：现象、寄存器/统计证据与源码路径三者闭环印证；
   - `Probable`：核心现象高度吻合已知机制，但尚缺一项直接观测证据；
   - `Needs-Evidence`：仅见高层报错或缺失关键层数据，必须先给出补采命令再下结论。
4. **最小改动与风险告知**：提出修改建议前，区分“无副作用验证命令”和“会改动系统/触发卡复位的操作”（修改 DTS/SPL、重烧 AXP、修改 GRUB `pci=noats`、执行 `axhelix_unload.sh` / `rmmod ax_pcieh_xfer`、`pcie_tool reboot`、`echo 1 > /sys/bus/pci/rescan`）。后者必须明确告知副作用并等待用户确认。
