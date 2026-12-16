---
name: sdk-bsp-axhelix-ota
description: AX8860（AXHELIX SDK，X6_emmc，仅 Buildroot rootfs）OTA A/B 升级 — SWUpdate 升级包生成与签名、sw-description 定制、板端安装、BCB/AB 状态解读、首次启动验证、失败回退与同步恢复诊断。以使用者提供的 AXHELIX SDK 当前源码为准。
metadata:
  short-description: AXHELIX OTA A/B 打包、升级与回退诊断
  tags: [ax8860, axhelix, ota, swupdate, ab, x6_emmc]
---

# AXHELIX OTA A/B

面向 AXHELIX SDK 中基于 SWUpdate 的 OTA A/B 升级。SDK 文档声明目前仅 `X6_emmc` 工程的 Buildroot rootfs 支持 OTA A/B，Debian rootfs 不支持；所有流程、配置和命令以使用者提供的 SDK 当前源码为准。

## When to use

- 生成、签名、检查 SWU；定制 `sw-description`（分区清单、压缩、差分、回读、文件写入、黑白名单）。
- 板端执行本地或 Web 升级，判断安装是否完成、升级是否真正成功。
- 解读 BCB `stage`/`status`、A/B metadata 和实际启动槽；排查反复重启、回退、同步/恢复复制失败。
- 布局检查失败、验签失败、硬件不兼容、版本拒绝、差分失败、首次启动验证等问题定位。
- 部分分区升级、Web 上传、开启防回滚后的 A/B 回退等边界判断。
- 修改 OTA 脚本、handler、挂载或分区时确认影响范围。

U-Boot `axera_ota`（TFTP）升级、启动链本身、Secure Boot/eFuse、分区与内存规划不属于本技能，分别交给对应技能；边界见 [diagnosis.md](references/diagnosis.md#与-u-boot-tftp-升级的边界)。

## Resource paths

`<SKILL_ROOT>` 表示本文件所在目录，`<SDK>` 表示使用者提供的 AXHELIX SDK 根目录；源码路径相对 `<SDK>`。

| 任务 | 参考资源 |
| --- | --- |
| 配置、构建、打包、签名、sw-description 定制 | [references/build-and-package.md](references/build-and-package.md) |
| 板端入口、安装阶段、BCB 状态、启动检查状态机、复制、abc/bcb | [references/runtime-and-state.md](references/runtime-and-state.md) |
| 证据收集、排查表、文档与代码差异、验收分层 | [references/diagnosis.md](references/diagnosis.md) |
| 源码定位 | [references/source-map.md](references/source-map.md) |

按问题读取所需资源，再定位源码。参考文档中的行为与当前源码不一致时，以源码为准，说明差异；无源码证据的行为标为待核验。

## Routing

1. 先区分完整 SDK 与用户提供的日志、升级包或源码片段。处理片段时，从用户列出的文件或工作目录的实际清单取证；缺少的材料列为待补证据。完整 SDK 可通过 `build/project.mak`、`build/tools/ota/swu_make.sh`、`third-party/swupdate/package/tools/ota_check.lua` 和 `build/projects/X6_emmc/project.mak` 确认实现，读取前先核对路径。
2. 目标工程由用户参数或任务上下文确定。用户指定 `X6_emmc` 以外的工程，或要求 Debian rootfs 的 OTA 时，说明文档声明的支持范围，只做只读分析，不修改配置、不生成 SWU。SDK 中残留的 Debian OTA 文件（`rootfs_debian_ota/`、`debian_rootfs_ota.filelist` 等）不构成支持声明。
3. 有效配置从 `build/config.mak` 和 `build/projects/<PROJECT>/project.mak` 读取。各子仓库可能有本地修改，用 `git -C <SDK>/build status --short` 和 `git diff` 区分默认值与本地改动。`build/out` 的产物不能作为默认配置或目标选择的依据。
4. 只有缺失信息影响下一步时，集中询问一次；其余只读核对继续完成。

## Platform and target confirmation

- 构建或修改前确认：工程、`ROOTFS_FLAVOR`（X6 默认 `debian`；OTA 必须为 `buildroot`）、`SUPPORT_OTA_AB`（X6 按 flavor 取值：`debian` 为 `FALSE`，其他为 `TRUE`，默认 flavor 下关闭；OTA 构建每条命令都显式传 `ROOTFS_FLAVOR=buildroot SUPPORT_OTA_AB=TRUE`，不要对 Debian 强制传 `TRUE`）、Alt Boot、RSA 位数、密钥来源、`RESUME`/`SYNC`、是否差分及基线 AXP、`SUPPORT_ANTIROLLBACK`（X6 默认 `FALSE`）。
- 板端操作前确认：当前槽、当前/目标版本、包与板端布局是否配套、公钥是否配对、`/etc/hwrevision` 是否在包的兼容列表中、是否已授权写入和重启。
- 只读咨询直接回答，不要求先提供与问题无关的部署参数。

## Instructions

1. **确定范围**：完成路由与目标确认，记录 SDK 子仓库版本、本地修改、主机工具（`python3` 含 `libconf`、`openssl`、`unzip`；差分需 `rdiff`；X6 buildroot 默认 dm-verity 需 `veritysetup`）。

2. **区分问题层次**：包生成/签名、`ota_update.sh` 入口、SWUpdate core 与 handler、包内 `ota.sh`/`custom_ota.sh`、启动时 `ota_check.lua`、A/B 选槽（abc + SPL）、内容复制（`copy_part.sh`）。分层见 [runtime-and-state.md](references/runtime-and-state.md#分层与职责)。

3. **收集最小证据**：BCB `stage`/`status`、`abc -p`、`boot-slot` 三类状态分别读取，结合日志交叉核对。离线可用 `scripts/parse_ota_state.py` 解析。区分已证实原因与待验证假设。

4. **核对升级包契约**：`ota_env.txt` 的 `PARTITION`/`AXP_PATH`/`ROOTFS_FLAVOR`/`ROOTFS_IMG`/`VERSION` 与本次产物一致，`ROOTFS_FLAVOR` 须为 `buildroot`；`stable.A`/`stable.B` 对称，A/B 表示要写入的目标槽；签名与板端公钥配对；`hardware-compatibility` 覆盖板端 `/etc/hwrevision` 的 revision；默认每个目标槽写全部启动镜像和 rootfs/soc/opt，缺项要有逐字节一致的证据（见[部分升级](references/build-and-package.md#部分升级)）。用 `scripts/inspect_swu.py`、`scripts/check_layout.py` 做确定性检查。

5. **确认写前保护**：`ota.sh preinst` 在写入前把目标槽标为 unbootable 并写 `state=2`；SWUpdate 先执行全部 preinst 再写 images。新增 `installed-directly`、自定义 handler 或擦除条目时，重新确认保护先于写入，错误可中止。

6. **保持成功判据**：安装返回 0 只代表目标槽 active、`state=1`；重启进入目标槽且首次验证通过后才标 successful 并清理 BCB。测试脚本缺失时默认通过，不代表业务已验证。

7. **定位失败与恢复**：按 [状态机](references/runtime-and-state.md#启动检查状态机-ota_checklua) 判断所处分支。复制（同步/恢复）失败与 A/B 选槽分开处理；保护失败目标槽，不禁用正在运行的旧 successful 槽。参照 [排查表](references/diagnosis.md#常见问题排查表)。

8. **实施与验证**：最小修改；构建使用确定参数的现有 make 入口；脚本改动按目标 rootfs 的 shell/lua 行为验证。板端写入、重启、故障注入只在用户授权的测试设备上执行。

9. **报告结果**：给出工程与有效配置、修改文件、包 SHA256、已执行检查、上板结果和未验证项；源码核对、离线检查、构建和实板验证分别记录。

## Safety

- 验签失败、布局不符、差分基线不明、可能覆盖唯一可启动槽时停止写入并说明阻碍；不以关闭验签、删除布局检查、写死设备号或跳过版本检查作为修复。
- 不清空 BCB、不强制标记 successful 或 active 来“消除”重启循环，先确认哪个槽具有完整可启动镜像。
- `SYNC=1` 会覆盖另一槽旧版本；`erase`/黑白名单/`ota_erash` 是破坏性操作；`mmcblk0boot0` 同时存放两份 SPL，不做整设备擦除或复制。
- 开启防回滚时，新槽首次验证通过、`stage` 清理之前，不执行 `sample_rollback -u`、`-e` 或写 eFuse base；这些操作不可逆，会让旧槽失去回退资格。注意 Buildroot 的 `S32antirollback` 每次启动都会执行 `-b` 抬高最低版本，OTA 首次验证失败后旧槽可能无法启动（见[防回滚冲突](references/runtime-and-state.md#与-ota-失败分支的冲突)）。BondOption1 bit16 已烧写的设备不做整片擦除（eraseall）。不以 `-H`、删除兼容列表或 `NO_DOWNGRADE=0` 绕过检查，除非使用者明确把它作为发布策略。
- 私钥、口令不进入日志、工单或输出；不读取私钥内容。SDK 自带密钥不能作为量产密钥。
- 在编译主机上不执行板端擦除、复制或重启命令。

## 资源矩阵

| 资源 | 用途与边界 |
| --- | --- |
| `references/` | 流程与源码导航；执行时重新核对当前实现 |
| `scripts/inspect_swu.py` | 只读检查 SWU 结构、sha256、A/B 对称；可选用板端公钥验签（`--pubkey`）、核对 `/etc/hwrevision`（`--hwrevision`）、按 `ota_env.txt` 检查槽位分区是否齐全（`--env`）；不解压、不校验板端布局 |
| `scripts/check_layout.py` | 按 `partition_check` 规则比较板端布局与包内 PARTITION；不读取设备 |
| `scripts/parse_ota_state.py` | 解析板端 BCB/AB/槽位输出并按 `ota_check.lua` 分支推断下一步；推断不是观测 |
| `README.md` | 安装、调用示例与脚本说明 |
| `evals/`、`tests/`、`ci/` | 维护本技能使用的行为评测、离线测试和 CI；普通 SDK 任务无需读取 |

脚本示例：`python3 <SKILL_ROOT>/scripts/inspect_swu.py <swu> --pubkey <public.pem>`。脚本只使用 Python 3 标准库（验签需要 `openssl`）。
