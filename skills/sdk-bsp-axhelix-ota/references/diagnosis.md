# 诊断、取证与验收

## 先分清问题类型

1. **非 SDK 问题**：工程或 rootfs 不在支持范围（Debian rootfs 不支持 OTA）、参数不一致（分步构建漏传 `SUPPORT_OTA_AB=TRUE` 或 `ROOTFS_FLAVOR=buildroot`）、包与板端布局不配套、公钥与私钥不配对、未重启就判断结果、临时空间不足、并发运行 swupdate。
2. **产品集成问题**：未实现真实业务检查、新增分区未接入挂载或同步策略、参数分区跨槽数据设计。
3. **SDK 实现问题**：只有在排除以上两类，并有日志、状态和源码证据时才定论；参考 [runtime-and-state.md](runtime-and-state.md#已知实现行为按编写时源码)。

证据不足时结论写“无法定论”，列出最小补采项，不猜根因。

## 信息收集清单

按现象选取，概念问答不要求先收齐。

- 环境：SDK 各子仓库 revision 与本地修改、工程（目前只有 `X6_emmc` 受支持）、`ROOTFS_FLAVOR`（只有 `buildroot` 受支持）、`SUPPORT_OTA_AB`、Alt Boot、RSA 位数、`SUPPORT_ANTIROLLBACK`、当前/目标版本。
- 包：SWU 文件名与 SHA256、对应 `ota_env.txt`、`RESUME`/`SYNC`/`OLD_AXP`、`inspect_swu.py` 输出。
- 安装：`ota_update.sh` 完整输出与返回值、swupdate 日志、`custom_ota.sh` 输出。
- 启动：从复位开始的串口日志（含 SPL 选槽、`ota_check` 打印）、syslog。
- 状态：BCB `stage`/`status`、`abc -p`、`boot-slot`、`romcode_boot_info`，同一次启动内采集。
- 存储：`ls -l /dev/link`、`get_part.sh`、`/proc/mounts`、`df -h`（含临时目录）。
- 验证：最终 rootfs 中实际存在的测试脚本及返回值。只收公钥指纹，不收私钥。

## 只读取证命令

```sh
cat /proc/ax_proc/hwinfo/boot-slot
cat /proc/ax_proc/version
cat /etc/hwrevision
cat /proc/cmdline
cat /proc/mounts
ls -l /dev/link
/usr/lib/swupdate/get_part.sh
/usr/lib/swupdate/ota_update.sh info
abc -d /dev/link/misc -d /dev/link/misc_bak -p
bcb -d /dev/link/misc -d /dev/link/misc_bak -p stage
bcb -d /dev/link/misc -d /dev/link/misc_bak -p status
cat /sys/bus/platform/drivers/ax_hwinfo/soc:hwinfo/romcode_boot_info
ls -l /etc/swupdate /usr/lib/swupdate
dmesg | tail -100
```

保留原始输出。不要为了“干净状态”先清 BCB、强制标记成功或随意 `abc -a`；恢复操作前先确定哪个槽有完整可启动镜像，避免禁用正在救援的旧 successful 槽。

离线分析脚本：

| 脚本 | 输入 | 输出 |
| --- | --- | --- |
| `scripts/parse_ota_state.py` | stage、status、boot-slot、可选 abc、romcode | BCB/AB/实际槽分开的 JSON，以及按 `ota_check.lua` 分支顺序推断的下一步 |
| `scripts/check_layout.py` | 板端 `get_part.sh` 输出、`ota_env.txt` 或 PARTITION | 是否与 `partition_check` 结果一致，缺失/多余/大小/顺序差异 |
| `scripts/inspect_swu.py` | `.swu`；可选板端 `public.pem`、`/etc/hwrevision`、`ota_env.txt` | 结构、占位符、sha256、A/B 对称、验签结果、硬件兼容、槽位分区是否齐全 |

脚本结果只覆盖其说明的检查项，不能代替上板验证。

## 常见问题排查表

| 现象 | 可能原因 | 操作 |
| --- | --- | --- |
| `ota_update.sh` 返回 0 / 网页显示成功，就认为升级完成 | 混淆安装完成与验证完成；X6 模板 `reboot = false` | 安排重启；确认运行版本、`boot-slot`、当前槽 successful、`stage` 已退出 OTA、业务检查通过 |
| `unknown boot slot` | 当前内核只输出 A/B；出现时多为 proc 读取失败或非 SDK 内核 | 读 `boot-slot` 原文和 `dmesg`；确认初始烧录为 A/B AXP；不要强制指定槽位 |
| 验签失败 / `public key ... not found` | 板端 `public.pem` 与签名私钥不配对；换钥只重做了 SWU；`PUB_KEY` 格式错误 | 用 `inspect_swu.py --pubkey` 离线核对；换钥需重做 rootfs/AXP；不关闭验签 |
| `Partition check failed` | 实体布局不同；插着带 GPT 名称的 SD/NVMe 被 `get_part.sh` 计入；包来自其他工程或非 A/B 构建 | `check_layout.py` 对比；拔掉额外命名磁盘后复查；布局不同则重烧匹配的完整 AXP。不删除检查、不写死设备号 |
| `SW not compatible with hardware` | 板端 `/etc/hwrevision` 的 revision（第 2 个字段）不在包的 `hardware-compatibility` 中；文件缺失或少于两个字段 | 用 `inspect_swu.py --hwrevision` 对比；新板型要同时改 rootfs 文件和模板列表，列表保留旧设备的 revision。不删列表、不用 `-H` 绕过 |
| `No downgrading allowed` / 版本被拒绝 | 包版本小于当前运行版本（相等是允许的）；`/proc/ax_proc/version` 格式不符 | 核对 `build/version.mak` 的 `SDK_VERSION` 与板端版本；降级是发布策略，不要用 `EXTRA_ARGS` 绕过 |
| Web 页面点重启后板子没重启 | 未配置 `postupdatecmd`，`/restart` 只返回提示 | 由维护流程执行 `sync; reboot` |
| 只升级部分分区后新槽异常 | 未写入的分区保留目标槽旧内容，与新镜像不配套 | `inspect_swu.py --env` 查缺项；改用全量包 |
| 开启防回滚后，升级重启停在 `Rootfs anti-rollback check failed` | `S32antirollback` 在 `ota_check` 之前执行并 `halt -f`；新 rootfs 的 `version.mk`、`sample_rollback` 或 metadata 异常，或版本低于最低版本 | 保留串口日志和 `state`；回退依赖外部复位和 SPL tries，`ota_check` 不会执行。不在首次验证前执行 `sample_rollback -u` |
| 开启防回滚后，首次验证失败，回到旧槽却反复停在 `anti rollback check failed: spl version ...` | 新槽首次启动时 `S32` 的 `sample_rollback -b` 已把最低版本抬到新版本；旧槽是 successful，SPL 不递减 tries | 见 [防回滚冲突](runtime-and-state.md#与-ota-失败分支的冲突)。重烧不低于新版本的 AXP；bit16 已烧写时禁止 eraseall。不把 `S32` 挪到 `ota_check` 之后 |
| 首次验证失败回到旧槽时多复位一次 | `ota_check` #0 对齐 RomCode（`abc -u` 写入的槽位仍是失败槽） | 正常现象，以串口日志确认最终进入 #2 |
| `swupdate is already running` | Web 服务或其他安装进程仍在 | 确认无写入后停止旧进程 |
| `raw_fs copy2file failed` | 临时空间不足（需容纳解压后的 sparse 输入）、输入或哈希错误 | 查 `df` 与完整日志；`TMPDIR` 不能迁移 Lua `os.tmpname()` |
| 擦除失败 / 设备忙 | 目标仍挂载、有 holder，或链接误指当前系统 | 查 `/proc/mounts`、`/dev/link`；不绕过保护 |
| 重启后版本没变 | 未重启、首次验证失败回退、目标不可启动（#4） | 联查串口 `ota_check` 打印、`status`、`abc -p` |
| `state=2` 留在 BCB | 安装或复制中断（断电） | 下次启动转 `state=3` 处理；`RESUME=1` 时会用当前槽恢复目标槽。保留证据，不清 BCB 后盲目重试 |
| 新系统反复重启 | 首次验证失败、RomCode/U-Boot 槽不一致、复制失败循环 | `parse_ota_state.py` 判断分支；查测试脚本返回值、`copy_part.sh` 退出码 |
| B 为默认槽时多一次复位 | SPL 首次切槽软复位（正常） | 日志 `Firstly try to switch romcode abc ...`；不据此判失败 |
| 同步报错（`copy_part.sh` 4/5/6，空间不足） | 复制问题，与 A/B 选槽无关 | 区分新槽是否已 successful；查对侧容量、链接与源挂载；不重写 AB metadata 解决复制问题 |
| 切槽后参数变旧值 | `param`/`param_bak` 独立，不在 `*_b` 同步集合 | 产品决定参数迁移或共享策略 |
| 业务异常但 ota_check 判通过 | 测试脚本缺失默认通过；默认 `custom_test.sh` 只返回 0 | 在新 rootfs 安装真实 `/etc/swupdate/custom_test.sh` |
| 差分包失败 | 基线不是逐字节一致；`rdiffbase` 未指向当前槽；`old_` 文件名不匹配 | 可写 ext4（rootfs/soc/opt）不做差分；用全量包 |
| 新增分区有链接但未挂载 | 链接和挂载是两步 | 扩展 `ota_mount` |
| 生成 SWU 失败：`veritysetup` 或 rootfs verify | buildroot 默认 dm-verity，主机缺工具或 AXP 内 rootfs 未签名 | 安装 `veritysetup`；重做 `all install axp` |
| 生成 SWU 失败：`SWU OTA requires SUPPORT_OTA_AB=TRUE` / `single ROOTFS_FLAVOR` | 参数缺失或多 flavor | 显式传参，一次只打一种 rootfs |

## 文档与代码的已知差异

`sdk_usage_ota_ab.md` 是用户指南，以下几点按源码为准：

1. 文档未提 dm-verity：X6 + buildroot 默认 `ROOTFS_DMVERITY=TRUE`，SWU 内 rootfs 为 `rootfs_signed_sparse.ext4`，生成时需要 `veritysetup`，dm-verity 元数据也用 `PRIV_KEY` 签名。
2. 文档称镜像工作目录通常为 `images/`；实际解包和生成在 `out/X6_emmc_glibc/objs/ota/`。
3. 文档称生成器给旧 AXP 文件加 `old_` 前缀；实际由 `swu_make.sh` 解包改名，且使用替换后的实际文件名（如 `old_boot_signed.bin`）。
4. 文档功能表把黑白名单写成“需主动配置”；X6 模板已配置这两个条目，只是 `skip = "1"`。
5. 文档要求当前槽“不能是 Unknown”；当前内核不会输出 Unknown。
6. 文档说 `S00ota_link` 和 `*-by-name.sh` 由启动/设备事件调用；X6 只在启动时调用一次。
7. 文档未说明 `raw_fs` 不处理 `force_ro`、命令失败不被检测、复制中断不重试等实现行为（见 runtime 文档）。
8. `third-party/swupdate/README.md` 称禁用 Lua/webserver/download/SSL，与 defconfig 不符。
9. `msp/sample/rollback/README*.md` 称 X6_emmc 已开启防回滚；`build/projects/X6_emmc/project.mak` 中 `SUPPORT_ANTIROLLBACK := FALSE`。以有效配置为准。README 把 `-b` 描述为同步主备，实际还会把 upgrade 版本改成当前版本。
10. 文档未说明 `hardware-compatibility` 与 `/etc/hwrevision` 的配套关系，也未说明 Web 页面的重启按钮在当前配置下不会重启。

## 验收分层

分别记录，不互相替代：

1. **源码/配置核对**：有效参数、模板 A/B 对称、包内脚本、部署文件。
2. **离线检查**：`inspect_swu.py` 结构与验签、`check_layout.py` 与目标板布局、单元测试。
3. **构建**：使用确定参数的 `all install axp` 与 `swu` 输出、SWU SHA256。
4. **实板（需授权测试板）**：A→B、B→A 各一次，跨重启验证 successful 与 BCB 清理；`SYNC=1` 时检查二次切槽与对侧内容；负向场景（错误密钥、布局不符、首次验证失败、安装中断、复制失败）确认保留旧可启动槽及恢复路径。

## 与 U-Boot TFTP 升级的边界

U-Boot `axera_ota` 命令（`boot/uboot/u-boot-2026.01/cmd/axera/tftp_update/axera_ota.c`，环境变量 `ota_server_ip`、`ota_xml`、`ota_repartition`）是另一条升级入口，不经过 SWUpdate、BCB OTA 阶段和 `ota_check.lua`。本技能不覆盖其诊断；用户指定该入口时先读当前源码。`ota_repartition` 会改写分区，不能因示例而默认开启。
