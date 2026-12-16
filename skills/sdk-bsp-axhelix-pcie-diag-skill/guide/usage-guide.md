# AXHelix PCIe 指导与诊断 Skill 使用指南

本指南面向 AXHelix SDK 开发者与板卡使用者，说明如何调用 `sdk-bsp-axhelix-pcie-diag-skill` 及配套脚本完成 RC/EP 配置与故障排查。

## 1. 适用场景与典型提问

安装或加载本 Skill（例如放置于 `~/.agents/skills/sdk-bsp-axhelix-pcie-diag-skill/` 或项目 `.agents/skills/`）后，在对话中直接描述需求或显式提及 `sdk-bsp-axhelix-pcie-diag-skill` 即可触发：

- **RC/EP 模式配置**：
  - “我要把 AXHelix 的 `PCIe5_2` 配成 RC 接一块 Gen4 NVMe SSD，DTS 和内核配置怎么改？”
  - “`AXHelix_card` 需要把 Host 直连端口从 `PCIE5_0` 切到 `PCIE5_1` 并限速 Gen3，SPL 和镜像怎么编烧？”
  - “4 芯 C2C 级联场景下，Root Slave 和 3 颗 Child Slave 的 SPL `n_downstream` 和 `pcieep_runtime` DTS 怎么配？”
- **枚举失败与启动排查**：
  - “插上 AXHelix 子卡后 x86 主控 `lspci -d 1f4b:` 看不到设备，怎么一步步查？”
  - “`ax_pcieh_xfer` 加载后报 `spl_dma_failed=-110`，或者一直停在非 `READY` 状态，帮我分析这份日志。”
  - “x86 打开 `intel_iommu=on` 后跑 PCIe 出现 soft lockup / Device-TLB timeout，怎么定位和绕开？”
- **链路、时钟与吞吐排查**：
  - “Gen4 x4 链路掉成 Gen4 x2 且 `lspci -vvv` 出现 `RxErr+`/`BadTLP+`，如何定位？”
  - “HDMA 带宽只跑到 2.8 GB/s，或者 VNet 改 MTU 9000 报 `EINVAL`，帮我检查原因。”

## 2. 现场采集与离线投喂工作流

### 步骤 1：在目标机运行只读采集脚本

脚本不修改任何硬件状态、不写入控制节点、不卸载驱动，可在 Host 物理机/虚拟机或 AXHelix SoC 上直接运行：

```bash
# 基本采集（自动导出目录并打包）
sudo bash scripts/collect_pcie_diag.sh --output /tmp/pcie_diag --tar

# 怀疑 HDMA 通道卡死时，追加采集慢节点 hdma/regs
sudo bash scripts/collect_pcie_diag.sh --output /tmp/pcie_diag --include-regs --tar
```

> 若无 root 权限也可直接执行，脚本会在 `limitations.txt` 中自动标注因权限缺失未能采集的项（如 `lspci -vvv` 扩展能力或 `dmesg`）。

### 步骤 2：运行离线自动体检

将生成的 `/tmp/pcie_diag.tar.gz` 拷贝到开发机，执行：

```bash
python3 scripts/parse_pcie_diag.py --input /tmp/pcie_diag.tar.gz --format md
```

也可以只分析手头已有的单个或多个文件（支持任意组合）：

```bash
python3 scripts/parse_pcie_diag.py \
  --lspci lspci.txt \
  --dmesg dmesg.txt \
  --dts board.dts \
  --format md
```

### 步骤 3：交给 Agent 输出根因与修复方案

将 `parse_pcie_diag.py` 摘要与原始采集包路径提供给 Agent，Agent 会按五级漏斗和四条证据门禁输出：
1. 明确置信度的根因结论（`Confirmed` / `Probable` / `Needs-Evidence`）；
2. 零副作用隔离步骤或补采命令；
3. 需要确认的配置修改、构建加载命令与验收判据。

## 3. 安全提示

- 卸载驱动请务必按完整逆序卸载 `ax_pcieh_vnet → ax_pcieh_dbg → ax_pcieh_xfer → ax_pcieh_core`，切勿只卸载并重装 `ax_pcieh_xfer`。
- 修改 SPL（如切换 EP 控制器、时钟源或目标速率）后，必须重新编译并烧录 **AXP** 到子卡 NOR；仅替换 Host 侧 **PAC** 不会更新 SPL。
- 涉及调整 GRUB（如 `pci=noats`）、重烧 NOR AXP、触发卡复位等影响系统的操作前，先做好备份并确认业务窗口。
