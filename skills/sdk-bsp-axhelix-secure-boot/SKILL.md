---
name: sdk-bsp-axhelix-secure-boot
description: AX8860_emmc / X6_emmc Secure Boot — 签名与加密启动链、RSA 密钥替换、eFuse PKH/HUK/EFEK 规划、AXP 镜像核对，以及各启动阶段的失败诊断。以使用者提供的 AXHELIX SDK 当前源码为准。
metadata:
  short-description: AXHELIX 安全启动配置、镜像核对与诊断
  tags: [axhelix, secure-boot, rsa, aes, efuse, hsm]
---

# AXHELIX Secure Boot

面向 `AX8860_emmc` 和 `X6_emmc` 两个 eMMC 工程。所有启动链、配置项、工具接口和命令参数以使用者提供的 AXHELIX SDK 当前源码为准。

## When to use

- 配置或验证安全启动、软件验签测试和固件加密。
- 生成或更换签名镜像、RSA 密钥，核对 AXP 的实际镜像选择。
- 规划安全启动所需的 PKH、HUK、EFEK 及控制位。
- 诊断 SPL、FDL、U-Boot 的公钥、签名或解密失败。
- 核对 rootfs 完整性、防回滚与安全启动的实际依赖及适用条件。

与安全启动无关的 eFuse 操作、TEE 应用开发或普通镜像构建不属于本技能范围。

## Resource paths

`<SKILL_ROOT>` 表示本文件所在目录，`<SDK>` 表示使用者提供的 AXHELIX SDK 根目录；源码路径相对 `<SDK>`，技能资源路径相对 `<SKILL_ROOT>`。

| 任务 | 参考资源 |
| --- | --- |
| 配置、构建、签名、加密和 AXP 镜像选择 | [references/build-and-images.md](references/build-and-images.md) |
| 密钥替换、PKH/HUK/EFEK 和 eFuse 工具 | [references/keys-and-efuse.md](references/keys-and-efuse.md) |
| 信任链、日志诊断和板级验收 | [references/diagnosis.md](references/diagnosis.md) |
| 源码定位与验证边界 | [references/source-map.md](references/source-map.md) |

按问题读取所需资源，再定位对应源码。参考文档中的路径、行号和行为用于导航；与当前源码不一致时，重新跟踪配置来源、实际调用和打包选择，说明差异后再操作。没有源码证据的行为标为待核验。

## Routing

1. 先枚举目录或匹配候选路径确认存在，再读取文件；精简 SDK 缺少 `boot/` 等目录时记录缺失，不对不存在路径发起读取。检查 `build/project.mak`、`build/projects/AX8860_emmc/project.mak`、`build/projects/X6_emmc/project.mak`、`boot/bl1/` 和 `boot/uboot/`，确认 SDK 家族与目录结构；组件版本从当前目录及构建规则读取。
2. 以一句话说明识别到的 SDK 和路径依据。目标限定为 `AX8860_emmc` 或 `X6_emmc`，由用户参数或已有任务上下文确定；尚未指定时使用 `<PROJECT>`，先确认具体工程。
3. 从 `build/project.mak` 确认 `p/project` 到 `PROJECT` 的实际解析方式，再定位 `build/projects/<PROJECT>/project.mak` 及其 include/覆盖链。
4. 按 Resource paths 选择任务资源；目标 SDK 缺少相关源码时，说明缺失项和未核验范围。仅在缺失信息影响下一步时集中询问一次，继续完成独立的只读核对。

## Platform and target confirmation

- 修改前确定目标工程、SDK 版本、eMMC 分区布局及 SPL 所在区域；`X6_emmc` 还需核对 `ROOTFS_FLAVOR`、`AXERA_EMMC_ALTBOOT` 和 `AXERA_EMMC_GPT`。
- 配置签名或加密时，结合已有上下文确认 eFuse 状态、RSA 位数、是否加密、是否包含 OP-TEE，以及 A/B、rootfs 完整性等实际要求。只询问影响操作的缺失项。
- 识别 SDK 不等于已选择工程。仅修改已确定目标的配置，保留用户已有改动。
- 只读咨询直接回答本题所需的机制、证据或命令，不要求提供与问题无关的部署参数。
- 构建前核对当前 Make 入口、目标架构、libc、交叉工具链和产物目录；组件版本与工具路径从源码读取。

## Instructions

1. **确认安全状态**：记录工程、SDK 版本、介质、slot、eFuse 状态、RSA 位数与加密要求。区分软件测试、硬件强制验签和可选完整性机制，保留匹配密钥的恢复包。

2. **核对信任链**：从 `boot/bl1/spl/spl_main.c` 的镜像列表和 `core/boot/boot.c` 的校验入口跟踪 SPL 对 ATF、可选 OP-TEE 和 U-Boot 的加载，再跟踪 U-Boot 对 Kernel/DTB 的检查。BootROM 行为需匹配芯片定义或板测证据。详细检查点见 [diagnosis.md](references/diagnosis.md)。

3. **准备与替换密钥**：读取各组件规则实际选中的 PEM 路径、位数和解析格式。所述实现使用 PKCS#1 PEM 和 SHA-256/RSA-PKCS#1-v1.5；替换时同步签名输入、设备 PKH 和全部相关镜像。加密材料的文件格式以 `img_aes.py` 的读取逻辑为准，流程见 [keys-and-efuse.md](references/keys-and-efuse.md)。

4. **规划 eFuse**：核对当前 PKH/EFEK 读取点、控制位和 sample 工具真实写入行为。所述实现消费 PKH blocks15–22、EFEK blocks23–30，通过设备 HUK 派生 KEK 并建立 FEK Asset。`sample_efuse_secure` 与通用 `sample_efuse` 的写入保护不同，按源码逐项确认，不能仅凭工具正常返回认定已经烧写。

5. **配置安全启动**：核对 `SUPPORT_SECURE_BOOT`、`SUPPORT_SW_SECURE_BOOT_TEST` 和 `SIGN_USE_RSA3072` 的有效值，以及 U-Boot 配置映射与最终 `.config`。同时检查 U-Boot `secureboot.c` 的 `SECURE_BOOT_TEST` 保持注释，避免绕过设备 PKH；该源码宏不同于 `SUPPORT_SW_SECURE_BOOT_TEST`。软件测试头位和硬件强制位分别验证；`*_signed` 文件名不能证明设备正在强制验签。

6. **构建与核对镜像**：按当前工程 Makefile 构建、install 和打包，使用实际调用的 `build/tools/imgsign/img_sign.py`。检查每个组件的镜像头、payload 范围、RSA 位数和公开 PKH。加密时核对 `img_aes.py`、设备 FEK Asset 和最终 `PAC_*` 映射；生成 `_enc_signed` 文件不等于 AXP 已选择它。A/B 别名和分区覆盖也须核对，详见 [build-and-images.md](references/build-and-images.md)。

7. **核对可选机制**：rootfs 完整性、防回滚和 Secure Debug 分别读取当前配置约束和调用路径。所述构建层将 `ROOTFS_DMVERITY` 限定于 `X6_emmc` + `ROOTFS_FLAVOR=buildroot`；目标源码变化时重新核验。普通启动链的头公钥与 rootfs 元数据验签公钥分开跟踪。

8. **分阶段验证与诊断**：先验证可逆的软件签名链，再在获授权测试设备上验证硬件信任根、篡改拒绝和恢复流程。FDL1 的后级验签条件须单独核对；不能从普通启动的软件测试推定 Download 已强制验签。保留从复位开始的日志，以最早失败点定位。

9. **报告结果**：给出目标工程、源码版本、修改文件、有效配置、实际包映射、镜像 SHA256、已完成的检查及未验证项。只做源码核对时明确标注，不将脚本通过或正常启动成功等同整条安全链通过验收。

## Safety

- eFuse 写入、锁定和 HUK 固化前，先提供目标芯片、当前状态、块/位、公开 PKH、镜像清单和恢复验证结果，仅执行已明确授权的不可逆操作。
- 密钥从获授权的受控路径获取。私钥、AES/FEK、HUK 和 EFEK 不进入源码、日志或工单，生产输入与示例材料分开管理。
- 镜像头公钥 hash 自校验不能替代设备 PKH 信任约束；软件测试不能替代 BootROM 硬件强制验证。
- 上板验证前准备好镜像与命令，遵循环境中的板卡预约规范，按用户约定在验证完成后释放；任务明确要求保留及续租时，遵循该约定。

## 资源矩阵

| 资源 | 用途与边界 |
| --- | --- |
| `references/` | AXHELIX 流程与源码导航；执行时重新核对当前实现 |
| `scripts/inspect_image.py` | 只读检查所述 `0x400` 镜像头、公钥 hash 和范围；不验证 RSA 签名、解密或设备信任 |
| `README.md` | 安装、调用示例和脚本使用说明 |
| `evals/`、`tests/`、`ci/` | 维护此 Skill 时使用的行为评测、离线测试和 CI；普通 SDK 任务无需读取 |

脚本示例：`python3 <SKILL_ROOT>/scripts/inspect_image.py <image>`。SDK 镜像头布局有变化时先适配并验证脚本，再用于该版本产物。
