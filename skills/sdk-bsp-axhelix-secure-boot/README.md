# sdk-bsp-axhelix-secure-boot

面向 AXHELIX SDK 的 `AX8860_emmc` 和 `X6_emmc` 工程，提供安全启动配置、构建、镜像核对和故障诊断指引。

AXHELIX 是本技能使用的 SDK 家族名称；`AX8860_emmc` 和 `X6_emmc` 保留源码中的实际工程名，构建参数和目录路径以当前 SDK 为准。

所有启动链、配置项、镜像格式和工具接口均以使用者提供的 AXHELIX SDK 当前源码为准，源码定位见[源码索引](references/source-map.md)。

## 功能范围

- 识别 AXHELIX 工程及启动介质，核对安全启动与软件测试配置。
- 核对 RSA-2048/3072 签名、固件加密和 AXP 实际镜像选择。
- 梳理 PKH、HUK、EFEK 与 FEK Asset 的依赖及工具行为。
- 按 SPL、FDL、U-Boot 等阶段定位验签或解密失败。
- 指导正常启动、篡改拒绝和恢复路径验证。
- 提供只读镜像头检查脚本。

普通启动链采用 `boot/bl1` SPL 和自定义镜像头。rootfs dm-verity、防回滚与 Secure Debug 具有各自的适用条件，不能仅凭启用安全启动推定其有效。

## 适用环境

目标工程为 `AX8860_emmc` 或 `X6_emmc`，启动介质为 eMMC。需要使用者提供 AXHELIX SDK 源码并明确选择其中一个工程。技能使用 SDK 相对路径，不依赖特定用户名或工作区位置。

文档描述的源码布局包括 ARM64/AArch64、glibc、Linux `linux-6.18.33`、U-Boot `u-boot-2026.01` 和 ATF `arm-trusted-firmware-lts-v2.8.36`。执行前应核对实际源码、配置与镜像格式；文档与当前源码不一致时以源码为准。

构建需要目标 SDK 所要求的交叉工具链及依赖；单独运行镜像头检查脚本只需要 Python 3 标准库。

## 安装与使用

将本仓库完整目录放入支持 `SKILL.md` 的代理技能目录，保留 `references/`、`scripts/` 和 `agents/` 的相对位置。例如，Codex 用户可将目录放入 `$CODEX_HOME/skills/sdk-bsp-axhelix-secure-boot`；未设置 `CODEX_HOME` 时使用 `~/.codex/skills/sdk-bsp-axhelix-secure-boot`。然后按客户端要求重新加载技能。

也可以直接让代理读取仓库中的 [SKILL.md](SKILL.md)，按其中指引执行。

`AX8860_emmc` 示例：

```text
使用 $sdk-bsp-axhelix-secure-boot 检查我提供的 AXHELIX SDK。
目标工程是 AX8860_emmc，启动介质为 eMMC。
先只读核对 RSA-2048 软件验签配置和 AXP 镜像映射，列出需要修改的文件。
```

`X6_emmc` 示例：

```text
使用 $sdk-bsp-axhelix-secure-boot 检查我提供的 AXHELIX SDK。
目标工程是 X6_emmc，启动介质为 eMMC，ROOTFS_FLAVOR=buildroot。
先只读核对软件验签、dm-verity、eMMC Boot 分区与 GPT 的配置和打包路径。
```

`X6_emmc` 当前默认选择 Debian；选择 buildroot 时，工程配置默认开启 dm-verity。两者的 rootfs 产物与打包选择不同，详见[构建与镜像](references/build-and-images.md)。

配置或板测任务应提供 SDK 位置、工程、介质、已知 eFuse 状态、RSA 位数和是否加密。只读咨询可直接提供问题、相关配置或日志，无需先完成全部部署参数。

## 只读镜像头检查

在本仓库根目录执行，将占位路径替换为实际镜像：

```bash
python3 scripts/inspect_image.py /path/to/image.bin
python3 scripts/inspect_image.py /path/to/container.bin --offset 0x1000
```

脚本输出 JSON，包括文件 SHA256、镜像类型、payload 大小、RSA 位数、软件验签/cipher 标志，以及头内公钥 hash 是否一致。

| 退出码 | 含义 |
| --- | --- |
| `0` | 脚本覆盖的检查未发现异常 |
| `1` | magic、payload 范围、公钥指数或公钥 hash 检查发现异常 |
| `2` | 文件读取或参数错误，包括镜像头不完整 |

脚本适用于文档描述的 `0x400` 镜像头布局；不修改文件、不读取密钥文件。它不检查 header/payload checksum，不验证 RSA 签名，不解密，也不验证设备 PKH 或 BootROM 策略。退出码为 `0` 不代表镜像可信或可以安全烧写。

## 文档导航

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | 代理入口、目标确认和执行边界 |
| [构建与镜像](references/build-and-images.md) | 配置关系、构建命令、产物和打包映射 |
| [密钥与 eFuse](references/keys-and-efuse.md) | PKH/HUK/EFEK、工具接口和不可逆操作条件 |
| [诊断与验证](references/diagnosis.md) | 分阶段日志、证据收集与验收 |
| [源码索引](references/source-map.md) | SDK 路径和验证边界 |
| [镜像头脚本](scripts/inspect_image.py) | 无第三方依赖的只读检查工具 |

## 使用边界

技能不附带签名密钥或设备密钥材料。eFuse 写入、锁定及 HUK 固化属于不可逆操作，需要针对目标芯片完成依赖检查并取得明确授权。技能检查或软件测试通过不能替代目标设备上的硬件信任根、篡改拒绝及恢复路径验证。

## Evals 与自测

本 Skill 提供基于 AXAP 协议的行为评测与离线单元测试。

| 入口 | 覆盖范围 |
| --- | --- |
| [evals/suite.yaml](evals/suite.yaml) | 六个模型行为场景：工程选择、镜像头边界、软件/硬件信任根、X6 dm-verity、U-Boot 配置失败、下载与启动差异 |
| [evals/README.md](evals/README.md) | 结构化断言、输入完整性检查及正文审阅标准 |
| [tests/](tests/) | 镜像头 CLI 的正负例和评测断言自测 |

运行离线单元测试：

```bash
python3 -m unittest discover -s tests
```

离线测试、模型行为评测、真实 SDK 构建及板上硬件验证分别报告，不能相互替代。运行时安装包只含 Skill 运行资源，不包含评测答案与断言。
