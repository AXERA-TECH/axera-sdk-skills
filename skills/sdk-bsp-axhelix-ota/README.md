# sdk-bsp-axhelix-ota

面向 AXHELIX SDK 的 OTA A/B 升级（SWUpdate）：升级包生成与签名、`sw-description` 定制、板端升级、状态解读、首次启动验证、失败回退与同步恢复诊断。

SDK 文档声明目前仅 `X6_emmc` 工程的 Buildroot rootfs 支持 OTA A/B，Debian rootfs 不支持。所有流程、配置和命令以使用者提供的 AXHELIX SDK 当前源码为准，源码定位见[源码索引](references/source-map.md)。

## 功能范围

- 核对 X6_emmc 的 OTA 构建参数（`SUPPORT_OTA_AB`、`ROOTFS_FLAVOR`、Alt Boot、dm-verity、密钥）和打包链路。
- 解释和定制 `sw-description`：A/B 目标槽、handler、压缩、差分、回读、文件写入、黑白名单。
- 指导板端本地或 Web 升级，区分“安装完成”与“升级成功”。
- 解读 BCB `stage`/`status`、A/B metadata 与实际启动槽，按启动检查状态机定位回退、恢复与同步问题。
- 说明硬件兼容（`/etc/hwrevision`）、版本规则、部分分区升级、Web 上传与重启、防回滚对 A/B 回退的影响。
- 提供三个只读脚本：SWU 检查、布局比较、状态解析。

U-Boot `axera_ota` TFTP 升级不在范围内，只说明边界。

## 适用环境

目标工程 `X6_emmc`，eMMC，Buildroot rootfs（Debian rootfs 不支持 OTA）。文档描述的源码布局包括 SWUpdate 2026.05.1、Linux `linux-6.18.33`、U-Boot `u-boot-2026.01`；执行前核对实际源码。

X6_emmc 默认 `ROOTFS_FLAVOR=debian`，此时 `SUPPORT_OTA_AB=FALSE`；`ROOTFS_FLAVOR=buildroot` 时自动为 `TRUE`。OTA 构建须在每条 make 命令中显式传 `ROOTFS_FLAVOR=buildroot SUPPORT_OTA_AB=TRUE`。Buildroot 默认开启 dm-verity。

脚本只需要 Python 3 标准库；`inspect_swu.py --pubkey` 验签需要 `openssl`。

## 安装与使用

将本目录完整放入支持 `SKILL.md` 的代理技能目录，保留 `references/`、`scripts/`、`agents/` 的相对位置，然后按客户端要求重新加载。也可以让代理直接读取 [SKILL.md](SKILL.md)。

示例：

```text
使用 $sdk-bsp-axhelix-ota 检查我提供的 AXHELIX SDK。
目标工程 X6_emmc，ROOTFS_FLAVOR=buildroot。
只读核对 OTA 构建参数和 sw-description，列出生成 SWU 的命令与主机依赖。
```

```text
使用 $sdk-bsp-axhelix-ota 分析升级后的状态：
boot-slot 为 A，bcb stage 为 "OTA"，status 为 "3:1:0:1:0"，附串口日志。
判断当前处于哪一步、哪个槽可用、下一步会发生什么，不要在板上执行写操作。
```

## 只读脚本

在本目录执行，将占位路径替换为实际文件：

```bash
python3 scripts/inspect_swu.py /path/to/update.swu --pubkey /path/to/public.pem \
    --hwrevision hwrevision.txt --env /path/to/ota_env.txt
python3 scripts/check_layout.py --board get_part.txt --package /path/to/ota_env.txt
python3 scripts/parse_ota_state.py --stage stage.txt --status status.txt \
    --boot-slot boot-slot.txt --abc abc.txt --romcode romcode.txt
```

`parse_ota_state.py` 的参数也可写成 `text:<内容>`。

| 脚本 | 退出码 |
| --- | --- |
| `inspect_swu.py` | 0 未发现错误（`warnings` 仍需人工核对，含槽位缺分区、版本与 `ota_env.txt` 不一致）；1 发现错误（`sw-description` 位置或语法、占位符、哈希、缺签名、A/B 写同一设备、验签失败、公钥无法加载、缺兼容列表、板端 revision 不兼容）；2 输入不可读，或不是 cpio、包被截断 |
| `check_layout.py` | 0 布局一致；1 不一致或无法解析；2 输入错误 |
| `parse_ota_state.py` | 0 已解析；2 输入错误 |

脚本不写设备、不读取私钥。`inspect_swu.py` 不解压载荷、不校验板端布局；`parse_ota_state.py` 的 `predicted_ota_check` 是按编写时 `ota_check.lua` 分支顺序的推断，不是观测结果。脚本通过不代表升级可安全执行。

## 文档导航

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | 代理入口、目标确认和执行边界 |
| [构建与打包](references/build-and-package.md) | 配置、命令、打包流程、模板、签名 |
| [运行与状态机](references/runtime-and-state.md) | 部署、入口、安装阶段、BCB、启动检查、复制、abc/bcb |
| [诊断](references/diagnosis.md) | 证据、排查表、文档差异、验收分层 |
| [源码索引](references/source-map.md) | SDK 路径 |

## 使用边界

技能不附带密钥材料。板端写入、重启和故障注入只在获授权的测试设备上执行。技能检查或脚本通过，不能替代目标版本在实板上的双向升级、首次验证、失败回退和同步恢复验证。

## 评测与离线自测

| 入口 | 覆盖范围 |
| --- | --- |
| [evals/suite.yaml](evals/suite.yaml) | 模型行为场景：目标确认、安装与成功区分、中断、布局差异、测试脚本、同步失败、差分、换钥、正常状态、Alt Boot 复位、缺证据、包不对称、硬件兼容、部分升级、防回滚门禁与验证失败冲突 |
| [evals/README.md](evals/README.md) | 判定方式与正文审阅量表 |
| [tests/](tests/) | 脚本正负例与评测断言自测 |

在仓库根目录运行离线自测（验签用例需要 OpenSSL）：

```bash
python3 -m unittest discover -s tests -v
```

离线测试、模型行为评测、SDK 构建和实板验证分别报告，不能相互替代。
