---
owner: BSP
name: sdk-bsp-axhelix-pcie-diag-skill
description: AX8860（AXHelix）Linux SDK PCIe 配置指导与故障诊断：用于 RC/EP 模式 DTS 与 SPL 配置、单芯/Switch/C2C 拓扑、枚举失败、PCIe-NOR Boot 卡死、链路降速或掉链、REFCLK/SRIS/PERST# 时钟时序、HDMA/MMIO/VNet 吞吐异常及 IOMMU/VFIO 排查。
---

# AXHelix PCIe 配置指导与故障诊断

本 Skill（`sdk-bsp-axhelix-pcie-diag-skill`）面向 AXHelix SDK 开发者与使用者，覆盖 **RC/EP 模式配置指导** 与 **分层故障诊断** 两大场景。

## 场景路由

芯片专属寄存器、SPL 与 DTS 配置以 AX8860 为适用边界；其他芯片请使用对应 SDK 的资料。

先识别用户意图与目标角色（x86/ARM Host、AXHelix RC、AXHelix EP），**仅加载命中的分支文件**：

| 用户场景 | 必读规则 | 按需查证知识库 |
| --- | --- | --- |
| RC/EP 模式使能、DTS/SPL 修改、Switch/C2C 多芯拓扑、Lane Reversal 接线、驱动编译加载与卸载 | `rules/config-rc-ep.md` | `knowledge_base/axhelix-hw-map.md` |
| 任意故障诊断入口（现场采集或离线日志分析） | `rules/triage-workflow.md` | 按漏斗命中分支继续加载下表 |
| `lspci` 枚举不到、PHY/ComboPHY 冲突、BAR/ReBAR 失败、PCIe-NOR Boot 卡死、热复位/卸载异常、IOMMU/ATS 或 VFIO 故障 | `rules/diag-enum-and-boot.md` | `knowledge_base/axhelix-hw-map.md`, `knowledge_base/ltssm-aer-codes.md`, `knowledge_base/known-pitfalls.md` |
| 链路起不来、掉链/抖动、降速/降宽、LTSSM/EQ 卡死、AER 报错、REFCLK/CC/SRIS/PERST#/CLKREQ# 时钟时序 | `rules/diag-link-clock-phy.md` | `knowledge_base/ltssm-aer-codes.md`, `knowledge_base/known-pitfalls.md` |
| HDMA/MMIO/VNet 吞吐偏低、带宽波动、丢包、数据校验失败、队列/ring/窗口瓶颈 | `rules/diag-throughput-and-xfer.md` | `knowledge_base/perf-baselines.md`, `knowledge_base/axhelix-hw-map.md`, `knowledge_base/known-pitfalls.md` |

## 配套工具（优先使用确定性脚本）

- **现场只读采集**：在目标机运行 `scripts/collect_pcie_diag.sh`（纯只读，自动兼容 Host / SoC RC / SoC EP 与新旧 `/proc` 目录），导出诊断目录或 `.tar.gz`。
- **离线自动体检**：对采集包或用户提供的 `lspci`/`dmesg`/`/proc`/DTS 文本运行 `scripts/parse_pcie_diag.py`，先获得结构化异常清单，再结合规则推理根因。

## 硬性门禁

1. **证据链闭环**：单条 `ABORT`、`ring_full`、`timeout` 或错误码不直接定性；至少交叉核对设备/链路状态、内核日志与 `/proc` 快照。证据不足时列出精确补采命令，并明确标注结论置信度（`Confirmed` / `Probable` / `Needs-Evidence`）。
2. **跨复位隔离**：分析 `/proc` 统计与事件环前核对 `device_generation` / `generation`；跨复位数据禁止合并解释。
3. **口径对齐**：评估吞吐前必须对齐 6 项基线（实际 Speed/Width、MPS/MRRS、物理机 vs VM、HDMA vs VNet vs MMIO、queue depth/流数、短批次 vs 长批次）。
4. **默认只读与变更确认**：诊断阶段保持只读；涉及修改 DTS/SPL、重烧 AXP、调整 GRUB 参数、卸载 `ax_pcieh_xfer` 触发卡复位或执行 `pcie_tool reboot` 前，必须先说明影响范围并获得用户确认。
5. **代码为真相源**：以当前 SDK 驱动源码与实机输出为准；若旧文档字段与实测不一致（如 `ctrl-id`、`msg/`、`hdma/`），直接采用源码定义并提醒用户。

## 完成判据

- **配置指导类**：交付物必须同时包含 `1) 精确配置修改点`、`2) 编译/烧录/加载顺序命令`、`3) 生效验证命令与预期输出`，按 `templates/diag-report-template.md` 配置模板组织。
- **故障诊断类**：交付物必须按 `templates/diag-report-template.md` 输出 `证据摘要`、`分级根因与置信度`、`最小修复或隔离步骤`、`复测验证判据` 以及 `未验证边界`。

## 参考文档

- 目录与维护说明：`README.md`
- 开发者使用指南：`guide/usage-guide.md`
- 输出模板：`templates/diag-report-template.md`
