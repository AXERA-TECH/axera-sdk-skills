---
name: sdk-bsp-security
description: Axera M57/AX637 BSP Security 配置、接口选型与诊断。用于 OP-TEE/CA/TA、AUTOSAR MCAL Crypto、HSM/Cipher 算法与密钥存储、Secure Debug、SoC Firewall、安全外设、SELinux、eFuse 通用操作和 Anti-Rollback。启动镜像签名、固件解密及 dm-verity 转交 sdk-bsp-secure-boot。
metadata:
  author: Axera BSP Team
  tags: [axera, m57, security, optee, crypto, hsm, efuse, anti-rollback]
  data-classification: public
---

# Axera BSP Security

## Purpose

基于目标 SDK 的实际实现，完成安全功能说明、配置修改、接口选型、测试或诊断。区分运行域、编译开关、运行时策略和硬件永久状态；将结论关联到源码或目标设备证据。

## When to use

- 开发/验证 CA/TA、TEE 安全存储、MCAL Crypto 或 Linux/MSP 密码接口。
- 确认某 API 的算法、模式、padding、曲线、密钥生命周期或硬件加速边界。
- 配置/诊断 Secure Debug、SoC Firewall、安全外设、登录面、SELinux、Anti-Rollback。
- 规划 eFuse 通用操作、永久关闭接口，或核对模型保护、FDE、日志加密的设备侧能力。

启动信任链、签名镜像、启动固件加解密、PKH/Root Key/FEK provisioning 和 dm-verity 使用 `sdk-bsp-secure-boot`；若该 skill 不可用，说明需要的启动链资料，不凭本包补写流程。跨领域问题只对相关子任务使用对应 skill。

## Routing

1. 在 SDK 根目录按 [routing.yaml](routing.yaml) 从上到下匹配；显式 `platform=m57` 仍需检查 SDK 路径。AX637/AX637R RT-Thread 标志优先进入未验证分支，不以共有的 `mach-axera/m57` 路径认定为 M57 SDK。
2. 报告识别结果和依据；命中 M57 时读取 [platforms/m57.md](platforms/m57.md)。AX637 分支先确认目标源码，再读取 [AX637 已核对范围](platforms/ax637.md)，当前覆盖 HSM 加载、OP-TEE 使能、Linux Cipher 算法及密钥烧写工具；其余主题及其他平台按源码分析，不继承 M57 配置、eFuse map 或算法结论。
3. 按问题读取 [参考索引](reference/m57/_index.md) 指向的主题段落。源码调查覆盖待判断的调用入口、配置和失败路径，按需加载参考资料。

## Instructions

1. **固定目标**：说明性问题可直接按已识别 SDK 回答。修改配置或执行构建前，确认 `PLAT`、存储介质、SDK 分支/版本、运行域与相关工具链；已有信息足够时继续，不重复询问。缺失项会改变结果时合并为一次简短提问，同时可继续只读调查。
2. **找实际 owner**：按平台表定位入口、配置、驱动和 sample。存在 codegraph 时用于语义与调用关系；未索引或不可用时使用 `rg` 与源码。SoC Firewall 查 ATF/TEE/MCAL；Crypto 分别查 MCAL job、TEE provider、kernel 注册项、MSP library。
3. **证明能力**：算法能力按 API 实际分发/注册核实；枚举、sample 文案或硬件手册不能独立证明某 API 支持。说明算法与模式/padding/曲线、相关构建开关，以及软件回退。Crypto 的具体边界见 FAQ Q19。
4. **执行请求范围**：修改前选择最小有意义验证，沿用目标 SDK 的 Make/Kconfig/MCAL 生成配置流程。功能开关启用后，核对运行时依赖、metadata/TA/rootfs、设备或策略；FAQ 的 demo 值不是产品默认值。
5. **按风险验证**：算法用已知向量及真实失败条件验证；存储验证重启持久化；debug/rollback 覆盖主备 metadata 与重启；Firewall 覆盖权限与 region 边界。硬件测试只在指定设备和授权范围内执行，eFuse/RTK/SHE 测试先检查实际副作用。
6. **交付证据**：给出改动、源码文件/符号、实际验证结果和未核实项。区分源码确认、软件测试通过和目标硬件通过；文档同步或 Git 发布按用户请求和可用工具执行。

## Safety

Secure Debug 的永久关闭、维护放行、即时生效或 Linux 直接访问问题，先读 [Secure Debug 参考](reference/m57/secure-debug.md)，区分接口永久位、BondOpt0 bit 21 sec 访问控制、运行时 gate 与启动初始化。

- eFuse write/lock、RPMB key provisioning、永久 debug/download gate 可能不可逆。先确认芯片 revision、完整分配表、当前锁定状态、恢复路径和具体操作授权；没有授权时完成可审阅方案，不执行写入。已有明确授权可沿用，无需反复确认。
- eFuse `Protect` 需按实现区分：当前 Safety/TEE 的 `protect(blk, enable)` 操作 `PORT_EN_SET/CLR` 控制寄存器，不能等同于烧写永久 Lock。Linux 包装只传 enable=1。接口与当前路径见 [eFuse 参考](reference/m57/efuse.md)。
- `sample_efuse -u` 可能写 block 4；只读检查使用已核实的读接口。未知 block、timeout、write-twice、fault 或 already-locked 时停止写入并保留状态，不盲目重试。
- 密钥经 HSM/TEE 或批准的 provisioning 流程处理；排查使用脱敏状态和错误码。私钥、明文 key/HUK/RTK、KeyBlob 和认证材料不进入日志、工单或提交。
- 保留 TEE/SMC 边界、mailbox owner 与 handle/asset 生命周期；不同运行域的编号不可互换。写 metadata 时限制范围并保护相邻策略数据。
- 功能验证期间保留经验证的恢复/维护通道；修改永久 gate 前先证明恢复方案。SELinux permissive、日志加密、sample PASS 各自只证明对应行为。

## Completion

只读问答以源码证据和适用边界闭环；修改任务以目标差异、最小验证和未验证条件闭环。缺少硬件/firmware/芯片规范时明确限制，不将文档推断写成已通过测试。
