# Changelog

## v1.1.0

本版收录 37 个独立技能，较 v1.0.0 新增 9 个、更新 1 个。

### 新增

- `sdk-bsp-axhelix-build`：准备 AX8860 SDK 环境，构建 BSP 和固件，并核对构建产物。
- `sdk-bsp-axhelix-boot-diag-skill`：根据启动日志定位 AX8860 从 ROM、BL1 到 Linux 的启动故障。
- `sdk-bsp-axhelix-memory-partition`：规划和核对 AX8860 的 DDR、CMM 和存储分区。
- `sdk-bsp-axhelix-pcie-diag-skill`：排查 AX8860 的 PCIe RC/EP 配置、枚举和链路问题。
- `sdk-bsp-axhelix-secure-boot`：核对 AX8860 安全启动的签名、加密及镜像验证结果。
- `sdk-bsp-axhelix-network-card-skill`：排查 AX8860 网卡初始化、PHY 握手、链路抖动和丢包。
- `sdk-bsp-axhelix-ota`：支持 X6_emmc Buildroot 的 A/B 升级包核对、首次启动验证和回退诊断。
- `sdk-bsp-security`：覆盖 M57 / AX637 的 BSP 安全接口选型、Secure Debug 和 SoC Firewall 排查。
- `sdk-bsp-sleep-wakeup`：帮助定位 M57 和 AX637R 的挂起、恢复及唤醒源问题。使用 AX637 安装族时仍包含该技能，但不对 AX637 主线执行休眠唤醒流程。

### 更新

- `sdk-bsp-sys-diag-skill`：增加 AX8860 的 SYS/CMM/Pool 排查场景，按芯片区分 API 和取证步骤；安装筛选范围更新为 AX615 和 AX8860。

### 安装与文档

- 安装器支持按 `AX8860` 或 `AXHELIX` 筛选；修复目录名前缀重叠时的指纹校验问题。

## v1.0.0

收录 28 个独立技能，覆盖 AX615、AX620、M57、AX637 / AX637R 系列芯片的 BSP、音视频、数据流与 camera-kit 开发与排障场景。

### 新增

- AX615 / AX620 系列技能（18 项）：`sdk-audio-aec-diag-skill`、`sdk-axck-app`、`sdk-axck-config`、`sdk-axck-diag`、`sdk-axck-test`、`sdk-bsp-aov-diag-skill`、`sdk-bsp-boot-diag-skill`、`sdk-bsp-build`、`sdk-bsp-ddr-diag-skill`、`sdk-bsp-fast-boot-skill`、`sdk-bsp-network-card-skill`、`sdk-bsp-sd-card-skill`、`sdk-bsp-sys-diag-skill`、`sdk-dataflow-analysis`、`sdk-ivps-venc-diagnose`、`sdk-tx-analyse`、`sdk-venc-rc-config-audit`、`sdk-vo-analysis`。
- M57 / AX637 系列 BSP 技能（10 项）：`sdk-bsp-boot`、`sdk-bsp-can-safety`、`sdk-bsp-fusa`、`sdk-bsp-memory-partition`、`sdk-bsp-nand-fs`、`sdk-bsp-ota`、`sdk-bsp-rpmsg`、`sdk-bsp-sdk-build`、`sdk-bsp-sdk-environment`、`sdk-bsp-secure-boot`。

### 安装与文档

- 提供中英文 README、技能与用途思维导图（SVG）、47 秒中英文介绍视频及纯 Python 标准库一键安装脚本 `install.sh`（支持按 `--chip` 筛选安装与完整性指纹保护）。
