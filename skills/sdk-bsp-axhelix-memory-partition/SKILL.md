---
name: sdk-bsp-axhelix-memory-partition
description: AX8860（AXHELIX）BSP 内存与存储分区规划、变更及审计。用于 Linux/OS 与 CMM 划分、DDR 预留区或 64 位物理地址重叠、eMMC/SPI NAND/SPI NOR/NOR+NVMe 分区增删扩容、rootfs 容量、A/B 布局，以及源码、AXP/OTA 产物与板端分区不一致的排查。仅适用于 AX8860（AXHELIX）平台；不覆盖其他芯片平台的布局、DDR 训练或通用文件系统管理。
metadata:
  data-classification: public
---

# AX8860 BSP 内存与存储分区

## 选定目标

从 SDK 根目录用 `build/project.mak`、`build/projects/<PROJECT>/project.mak` 及其包含的 `partition.mak` 确认目标。`build/projects/` 同时包含多种板型，目录存在不代表它正在使用。优先采用用户给定的 `p=`、构建记录或匹配的固件/板端日志；记下 SDK 版本或相关子仓提交、板型、DDR 容量、启动介质和根文件系统介质、A/B 状态及 AXDL/OTA 交付方式。只有缺项会改变结论时才询问；可给通用排查入口，但不要用 eMMC 示例替代未知板型的精确地址或容量。

- **DDR／CMM**：读 [DDR 布局与生效链](references/ddr.md)，核算 `mem=`、`cmmpool=`、固件预留和加载区，按实际 DDR 档位验证。
- **Flash／rootfs**：读 [存储分区与固件传播](references/storage.md)，从选中项目的有效分区表起算，核对镜像、下载器和板端。若分区变化触及镜像加载地址或固件预留，再读 DDR 参考。

## 执行与验收

1. **展开当前布局**：从活跃分支的 Make 变量取值（只读命令见 [展开项目配置](references/storage.md#展开项目配置)）。区分 DDR 物理地址、介质字节偏移、GPT LBA、镜像或文件系统大小。用半开区间 `[start, end)` 列出地址、大小、归属、来源；不把不同介质或不同启动阶段的区间混为一谈。
2. **核算差异**：有变更时列出前后布局和受影响的消费者。确认 DDR 区间均在实际 bank 内、同一阶段无所有权冲突；确认存储对齐、容量、镜像展开后的大小和启动/槽位约束。没有介质容量或板端信息时，标注仅验证到哪一层。对分区增删，先证明 FDL/U-Boot 查找、打包、挂载和升级链能处理该变化；只有 `FLASH_PARTITIONS` 能表达新分区，不代表全链路支持。涉及 `anonymous` 时，明确说明它默认承接 CMM 剩余空间，不能当作可无条件删除的普通池；删除或调整前核对业务绑定与实际所有权。
3. **传播与取证**：仅在用户要求修改时改动必要的源配置。按变更重建相关固件和镜像，再核验有效 Make 值、生成头/DTB、包内实际 XML 或 OTA 配置；有目标板或板端日志时，再比较运行参数、分区表及实际挂载。`make axp` 单独执行只是打包，不能证明 U-Boot、FDL、DTB 或文件系统是新的。
4. **交付结论**：报告目标、布局和变更、需重建或部署的组件，以及“配置 / 生成产物 / 板端”分别通过、失败或未验证的证据。遇到不一致时，从第一个分叉点定位，不以一份新 XML 推断已生效或建议直接重刷。报告中只要建议刷写、部署、修改 bootargs 或重启，就同时写明需要用户明确授权，并给出备份与恢复方案。

默认做只读分析。刷写、擦除、重分区、修改持久化 U-Boot 环境、写内存热插拔节点或在线迁移文件系统之前，先明确目标板、将覆盖的范围、备份和恢复方案；只有用户已授权对应动作才执行。能先离线给出布局和受影响范围时，先完成这部分。

工作流参考 `references/ddr.md`、`references/storage.md` 与选定 AX8860 SDK 的 `partition.mak`；覆盖范围为 AX8860 BSP 的 Linux/CMM 内存划分与 eMMC/SPI NAND/SPI NOR/NOR+NVMe 存储分区。各项地址、变量和部署规则以选定 AX8860 SDK 为准。
