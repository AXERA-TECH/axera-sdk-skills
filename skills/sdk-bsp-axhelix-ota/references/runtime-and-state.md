# 设备运行与状态机

路径：设备侧文件按最终 rootfs 中的位置描述，源码位于 `<SDK>/third-party/swupdate/package/`（见 [source-map.md](source-map.md)）。内容按编写时源码记录，目标版本以实际文件为准。

## 分层与职责

| 层 | 负责 | 不负责 |
| --- | --- | --- |
| SWU 生成（主机） | 变量替换、artifact、签名 | 设备写入、首次验证、选槽 |
| `ota_update.sh` | 读配置、选目标槽、拼 swupdate 命令 | 重启、成功判定 |
| SWUpdate core + handler | 验签、哈希、版本、硬件兼容、调度 scripts/images | A/B 选槽算法 |
| 包内 `ota.sh` / `custom_ota.sh` | 布局检查、写前保护目标槽、BCB 阶段、安装后 active | 标记 successful |
| `ota_check.lua`（启动时） | 首次启动验证、成功标记、失败回退、同步/恢复复制、清理 BCB | 选槽算法本身 |
| abc（A/B metadata）+ SPL | priority/tries/successful、选槽、RomCode 槽切换 | OTA 阶段状态 |

BCB 中的 OTA 阶段状态（`stage`、`status`）、A/B metadata（`abc -p`）与实际启动槽（`/proc/ax_proc/hwinfo/boot-slot`）是三类信息，必须分别读取，不能互相推断。

## 部署

OTA A/B 只支持 Buildroot rootfs。SDK 中残留的 X6 Debian systemd 单元（`ax-ota-*.service`、mount generator）不在支持范围内，不作为部署或排查依据。

| 功能 | Buildroot |
| --- | --- |
| 设备链接 | `/etc/init.d/S00ota_link` |
| 非 OTA 启动标记 successful | `/etc/init.d/S20abc` |
| 启动检查 | `/etc/init.d/S79ota_check` |
| 按槽挂载 `/param`、`/soc`、`/opt` | `/etc/init.d/ota_mount`（`rcS` 最先执行；fstab 对这些分区设 `noauto`） |

挂载规则：A 槽用 `param`、`soc`、`opt`；B 槽用 `param_bak`、`soc_b`、`opt_b`。槽未知时 `ota_mount` 跳过。

OTA 工具在 rootfs 的位置：`/usr/bin/{swupdate,abc,bcb,ota_erash,ota_zero}`、`/usr/lib/swupdate/`（`ota_update.sh`、`ota_update.conf`、`ota_check.lua`、`ota_utils.lua`、`copy_part.sh`、`get_part.sh`、`axera_test.lua`、`custom_test.sh`、`public.pem` 等）、`/usr/local/share/lua/5.4/swupdate_handlers.lua`、`/etc/swupdate.cfg`、`/etc/axera/*-by-name.sh`。

### 设备链接

`S00ota_link` 在启动时扫描一次（X6 没有配置 mdev 热插拔，启动后新出现的设备不会自动建链接）：

- eMMC/NVMe 分区：`mmc-by-name.sh` 用 sysfs `PARTNAME` 建 `/dev/link/<name>` 与 `/dev/link/ota_<name>`，都指向同一个 `/dev/mmcblkXpN`。
- Alt Boot：`mmc-boot-by-name.sh` 只处理 `mmcblk0boot0`；当根设备在 `mmcblk0` 且 GPT 中没有 `spl` 分区时，`spl`、`spl_b`、`ota_spl`、`ota_spl_b` 都指向 `mmcblk0boot0`。A 槽 SPL 偏移 0，B 槽偏移 256K，各 256K。不要对整个 `mmcblk0boot0` 擦除或整盘复制。
- MTD/NAND 分支属于共享实现，X6 不使用。

上层逻辑只用 `/dev/link/...`，不写死 `/dev/mmcblk0pN`。

## 升级入口 ota_update.sh

```sh
/usr/lib/swupdate/ota_update.sh info
/usr/lib/swupdate/ota_update.sh -n file /path/update.swu
/usr/lib/swupdate/ota_update.sh file /path/update.swu
/usr/lib/swupdate/ota_update.sh web [-p 8080]
```

- 配置顺序（后者覆盖前者）：脚本默认值 → `/usr/lib/swupdate/ota_update.conf` → `/etc/swupdate/ota_update.conf` → `-c <file>` → `-p`。配置文件用 shell `.` 加载，只能由可信管理员维护。
- 默认值：`SWU_CFG=/etc/swupdate.cfg`、`KEY_PATH=/usr/lib/swupdate/public.pem`、`SOFTWARE_SET=stable`、`LOG_LEVEL=6`、`NO_DOWNGRADE=1`、`WEB_ROOT=/var/www/swupdate`、`WEB_PORT=8080`、`DEFAULT_SWU` 为 tmpfs 下的 `update.swu`、`EXTRA_ARGS` 空。
- 目标槽：读 `boot-slot`，A→`stable,B`，B→`stable,A`，其他值退出。
- 版本：`NO_DOWNGRADE=1` 时从 `/proc/ax_proc/version` 取第 2 列，去掉 `V`、去掉 `_时间戳`，作为 `-N` 下限。SWUpdate（`core/parser.c`）只在包版本**小于**下限时报 `No downgrading allowed` 并拒绝；版本相等时允许安装，所以同一 `SDK_VERSION` 重新构建的包可以重装。降级需要在 `/etc/swupdate/ota_update.conf` 设 `NO_DOWNGRADE=0`，这是发布策略，要由使用者明确决定；开启防回滚时还受[防回滚](#与防回滚的关系)限制。
- 命令：`swupdate -v -f $SWU_CFG -l $LOG_LEVEL -k $KEY_PATH -e "$SOFTWARE_SET,<目标槽>" [-N <ver>] $EXTRA_ARGS (-i <swu> | -w "-r $WEB_ROOT -p $WEB_PORT")`，最后 `exec`。
- `info` 不检查 swu 文件；`-n` 在检查完配置、槽位、公钥和 swu 存在后打印命令退出，不验证签名、内容和布局。
- 已有 `swupdate` 进程时拒绝运行。
- 脚本和 X6 模板（`reboot = false`）都不重启；安装返回 0 后由维护流程安排 `sync; reboot`。Web 模式在启动服务时就选定了目标槽，跨重启不能复用旧进程；该入口无 HTTPS、无认证。

### Web 模式

- 页面根目录为 `WEB_ROOT`（默认 `/var/www/swupdate`，来自 SWUpdate 自带的 `examples/www/v2`）。
- 上传接口为 `/upload`，multipart 表单，例如 `curl -F file=@update.swu <板端地址>:8080/upload`（curl 默认使用 HTTP）。后续验签、硬件兼容、版本和安装流程与 file 模式相同。
- 页面的重启按钮调用 `/restart`（POST），由它执行 `postupdatecmd`。`/etc/swupdate.cfg` 和 `ota_update.sh` 都没有配置 `postupdatecmd`，所以接口会返回 `Device will reboot now`，但板子不会重启。重启仍然要由维护流程执行。
- `/etc/swupdate.cfg` 里的 `download`、`suricatta`、`identify` 段是上游示例值（含示例 URL 和账号）。`ota_update.sh` 不使用 `-d` 下载模式，defconfig 也没有开启 suricatta。需要远程拉取或接入服务端时另行设计，不要直接使用这些示例值。

## 安装阶段

SWUpdate 依次：验签 `sw-description` → 硬件兼容、版本（`-N`）→ 全部 scripts 的 preinst（`whitelist`/`blacklist` handler、`custom_ota.sh preinst`、`ota.sh preinst`）→ images → postinst。

`ota.sh preinst` 写 `status=2:<目标槽>:0:<RESUME>:<SYNC>`、`abc -u <目标槽>`、`stage=OTA`；`postinst` 执行 `abc -a <目标槽>`、RomCode 指向目标槽、`state=1`。安装返回成功只代表写入阶段完成，目标槽此时是 active 但不是 successful。

### handler 与擦除

| handler | 实现 | 要点 |
| --- | --- | --- |
| `raw`（C） | SWUpdate 内置 | X6 用于启动镜像；写入前后对 eMMC boot 分区切换 `force_ro`；支持 `offset` |
| `raw_fs`（Lua） | `swupdate_handlers.lua` | 先 `copy2file` 到 `os.tmpname()` 临时文件（需要临时空间），再 `ota_erash erase <device>`，再按 Android sparse（RAW/FILL/DONT_CARE/CRC32）或原始数据写入；**不处理 `force_ro`**，不要用于 boot 分区 SPL |
| `erase` / `whitelist` / `blacklist` | `swupdate_handlers.lua` → `ota_erash` | 只在 preinst 执行；`skip = "1"` 跳过；名单写到临时文件，精确路径匹配，不是通配；作用于运行系统可见路径，不自动映射到目标槽 |
| `rdiff_image`、`readback` | SWUpdate 内置 | 模板默认不启用 |

`ota_erash`（工具名确实是 erash）：块设备检查无挂载、无 holder 后 `blkdiscard -f`，失败回退 `ota_zero`；boot 分区 SPL 只擦对应槽的 256K；MTD 先卸载并 detach UBI；普通路径 `rm -rf`，拒绝 `/`。破坏性工具，不脱离升级状态机单独执行。

## BCB 状态

`bcb -d /dev/link/misc -d /dev/link/misc_bak -p stage|status`：

```text
stage:  "OTA"（处于 OTA 流程）或空
status: "state:slot:sync:enable_resume:enable_sync"
```

| 字段 | 值 | 含义 |
| --- | --- | --- |
| `state` | 1 | 已安装或复制完成，等待首次启动验证（不是成功） |
| | 2 | 正在安装或复制；启动时看到即视为中断 |
| | 3 | 失败或回退处理 |
| `slot` | 0/1 | OTA 记录的目标槽索引，A=0，B=1 |
| `sync` | 0 | 尚未进入复制流程 |
| | 1 | 成功后的同步复制流程 |
| | 2 | 失败后的恢复复制流程 |
| `enable_resume` | 0/1 | 打包时 `RESUME`：失败后内容恢复复制，不是下载续传 |
| `enable_sync` | 0/1 | 打包时 `SYNC`：成功后整槽同步 |

离线解析：`python3 <SKILL_ROOT>/scripts/parse_ota_state.py --stage <f> --status <f> --boot-slot <f> [--abc <f>] [--romcode <f>]`。

## 启动检查状态机 ota_check.lua

入口：`S79ota_check`（boot-slot 为空时跳过）。cur = 当前启动槽，tgt = BCB `slot`，other = 非当前槽。“清理”指 `bcb -C`，清空整个 BCB（stage 与 status）。

| # | 条件 | 动作 |
| --- | --- | --- |
| 0 | U-Boot 槽 ≠ RomCode 槽（先于 stage 检查） | RomCode 对齐到实际启动槽，reboot |
| — | `stage ≠ OTA` | 退出 0，不处理（`S20abc`/`ax-ota-abc` 先于 `ota_check` 运行，非 OTA 时已把 cur 标为 successful，OTA 时跳过） |
| 1 | `state=3` 且从 tgt 启动 | `abc -u cur`，reboot |
| 2 | `state=3` 且从旧槽启动 | `abc -u other`，再按 sync 处理： |
| 2a | └ `sync=1` | 打印“OTA 成功，同步失败”，清理 |
| 2b | └ `sync=2` | 打印“恢复失败”，清理 |
| 2c | └ `sync=0` 且 `enable_resume=1` | `status=2:<other>:2`，复制 cur→other（见下） |
| 2d | └ `sync=0` 且未开启 resume | 打印“恢复未开启”，清理 |
| 3 | `state=1`，未从 tgt 启动，`abc -b tgt` 为 bootable | RomCode 指向 tgt，reboot |
| 4 | `state=1`，未从 tgt 启动，tgt 不可启动 | `state=3`，`abc -u other`，reboot |
| 5 | `state=1` 且从 tgt 启动，验证通过 | `abc -m cur -F 1`，再按 sync 处理： |
| 5a | └ `sync=1`/`2` | 打印同步/恢复完成，清理 |
| 5b | └ `sync=0` 且 `enable_sync=1` | `abc -u other`，`status=2:<other>:1`，复制 cur→other |
| 5c | └ `sync=0` 且未开启 sync | 清理 |
| 6 | `state=1` 且从 tgt 启动，验证失败 | `state=3`，`abc -u cur`，reboot |
| 7 | 其他 state（含 2） | `state=3`，RomCode 指向 cur，reboot |
| C1 | 复制全部成功 | `abc -a other`，`state=1`，reboot → 在 other 上再走 #5，进入 5a |
| C2 | 任一复制失败 | `state=3`，reboot → 再走 #2，进入 2a/2b |

推论（按上表）：

- 安装中断（`state=2` 留在 BCB）：#7 → #2；`RESUME=1` 时把当前槽整槽复制到中断的目标槽，成功后切到该槽验证。最终运行的是旧版本内容的副本，新版本需重新升级。
- `SYNC=1` 成功后会再切到另一槽验证，最终槽可能与第一次启动的新槽不同。
- 复制中断后 `sync≠0`，下次只报告失败并清理，不重试复制；对侧槽内容不可信。
- `SYNC=1` 后旧槽被覆盖，不能再作为旧版本回退副本。
- 首次验证失败（#6）回到旧槽时，可能多复位一次：`abc -u <当前槽>` 会把 RomCode 启动信息写成“该槽 + abort”（`board_abc.c` `safety_abc_setup`），而 `ota_utils.lua` 的 `romcode_slot` 只读槽位那一位。如果 SPL 之后这个值仍是失败槽，旧槽上的 `ota_check` 会先走 #0 对齐 RomCode 并重启，再进入 #2。是否发生取决于 ROM/SPL，以串口日志为准，最终结果相同。

### 首次启动验证

`ota_check.lua` 选择第一个存在的脚本并执行，返回 0 为通过：

1. `/etc/swupdate/axera_test.lua`
2. `/etc/swupdate/axera_test.sh`
3. `/usr/lib/swupdate/axera_test.lua`
4. `/usr/lib/swupdate/axera_test.sh`

**一个都不存在时默认通过**。默认 `axera_test.lua` 只做 CPU 运算检查，再调用 `/etc/swupdate/custom_test.sh` 或 `/usr/lib/swupdate/custom_test.sh`（都不存在则跳过）；仓库默认 `custom_test.sh` 只打印并返回 0。产品业务检查应安装为新 rootfs 中可执行的 `/etc/swupdate/custom_test.sh`，有超时上限，不依赖不稳定的外部网络。默认通过不代表业务已验证。

### 复制（同步/恢复）

- 枚举 `ls /dev/link/ota_*_b`，去掉 `_b` 得到基名，两侧都存在才复制；方向由当前槽决定。X6 集合为 spl（Alt Boot）、uboot、atf、optee、dtb、kernel、rootfs、soc、opt。`param_bak`、`misc_bak`、`metadata_bak` 不以 `_b` 结尾，不参与。
- 范围由实际链接决定，不由本次 SWU 的 `images` 决定。
- `copy_part.sh <src> <dst>`：Alt Boot SPL 按槽偏移读写并回读比较；带签名头的镜像按头长度，ext 按超级块长度（dm-verity 时含元数据与哈希树，由 `verity_image_size.lua` 计算），FIT 按最大数据结束位置，否则整分区；源为 rw 挂载的 ext 时先 `fsfreeze`，结束后解冻，复制后对 ext4 用 `clear_ext4_flags.lua` 清恢复标记。退出码：3 读失败，4 写失败（含解冻失败），5 不支持（如 dm-verity 源以 rw 挂载），6 临时文件失败。
- 复制期间业务可能被冻结阻塞；这些脚本不是通用备份工具。

## abc / bcb

| 命令 | 效果 |
| --- | --- |
| `abc -d misc -d misc_bak -p` | 打印每槽 `Priority`、`Tries Remaining`、`Successful Boot` |
| `abc ... -S -a <槽>` | 该槽 priority 15、tries 7、successful 0；另一槽 priority 15 时降为 14 |
| `abc ... -S -u <槽>` | 该槽 priority、tries、successful 全部清 0 |
| `abc ... -S -m <槽>` | successful 1、tries 7 |
| `abc ... -b <槽>` / `-s <槽>` | 打印 bootable（priority≠0 且 tries≠0）/ successful |
| `abc ... -F 1` | 把 `reserved1[0]` 置 0，SPL 视为允许一次“首次切槽”软复位；工具打印 `A/B flags set to 0` |
| `abc ... -g -S` | 两槽重置为默认（`S20abc` 在 `-p` 失败时使用） |
| `bcb ... -p <字段>` / `-s <字段> <值>` / `-C` | 读 / 写 / 清空 BCB |

- 槽参数接受 `0/1` 或 `A/B`。`-S` 同步写 misc 与 misc_bak；bcb 每次只写一份（按序号选较新有效副本读取）。
- 只给一个 `-d` 且没有 `-A` 时工具不写入但仍返回成功。
- 当板上存在 `romcode_boot_info` 时，`-m/-a/-u` 同时改写 RomCode 启动信息。

非 OTA 状态下手动执行 `abc -a <另一槽>` 再重启，进入该槽后 `S20abc` 会直接把它标为 successful，不经过 `ota_check` 的首次验证。所以手动切槽不是受控回退：`SYNC=1` 之后两槽内容相同；开启防回滚时旧版本可能被拒绝。确实需要切槽时，先确认另一槽内容和版本，并只在授权测试板上执行。

SPL（`boot/bl1/common/android_ab.c`、`android_ab_manage.c`）按 priority、successful、tries 选槽，选中未 successful 的槽时 tries 递减；RomCode 槽与元数据槽不一致且 `rom_slot==0`、首次切槽标志有效时，改 RomCode 后软复位。因此 B 为默认槽时，启动多一次软复位属于正常切槽，日志为 `Firstly try to switch romcode abc from 0 to 1. Rebooting...`。ROM 层行为（A 槽 SPL 损坏时自动换槽）无源码，需按芯片规格和板测确认。复杂启动问题交给启动类技能。

## 与防回滚的关系

防回滚（`SUPPORT_ANTIROLLBACK`）是独立功能，X6_emmc 默认 `FALSE`。开启后与 OTA A/B 存在已知冲突，可能导致首次验证失败后两个槽都无法启动。下面按编写时源码记录，SDK 尚未解决该冲突。

### 各级检查与失败处理

| 阶段 | 位置 | 失败处理 |
| --- | --- | --- |
| SPL | `boot/bl1/spl/spl_main.c`（`ax_ar_context_prepare`、`ax_ar_check_current`）；选槽和递减 tries 在检查之前 | `while(1)`，等 SPL 开启的看门狗（约 10 秒）复位 |
| ATF | `boot/atf/.../plat/axera/axhelix/bl31_plat_setup.c` | `panic()`，看门狗复位 |
| OP-TEE、U-Boot | `boot/uboot/.../mach-axera/axhelix/rollback.c`（`EVT_LAST_STAGE_INIT`） | `hang()`，看门狗复位 |
| kernel | `kernel/.../drivers/soc/axera/rollback/rollback.c` | `panic()`，`CONFIG_PANIC_TIMEOUT=5` 后重启 |
| rootfs | `/etc/init.d/S32antirollback`：`sample_rollback -c`、`-r`、`-b` | `halt -f`，靠内核看门狗复位（推断 90～180 秒） |

- 最低版本 = max(eFuse base, metadata 中的 upgrade 版本)。upgrade 版本存在 `metadata`/`metadata_bak` 偏移 0x400，**两个槽共用、只增不减**。
- 各级 `*_SW_VERSION` 默认都由 `SDK_VERSION` 编码（`build/version_code.mak`，`0xMMmmppbb`），一次版本升级会同时抬高六个阶段。
- OTA 脚本（`ota.sh`、`ota_check.lua`、`copy_part.sh`）不调用 `sample_rollback`。但 **`S32antirollback` 每次启动都执行 `-b`**，它会把六个阶段的 upgrade 版本改成当前运行版本并写回 metadata（`msp/sample/rollback/sample_rollback.c` `antirollback_data_update`）。README 只写了“同步主备”，没有说明会抬高版本。
- 启动顺序：`S20abc` → `S32antirollback` → `S79ota_check`。

### 与 OTA 失败分支的冲突

以 A（V1，successful）升级到 B（V2）为例：

| 失败点 | `-b` 是否已执行 | 结果 |
| --- | --- | --- |
| 新槽在 SPL～kernel 或 `S32 -c` 被拒绝 | 否 | B 未 successful，每次复位递减 tries，约 7 次后回到 A，再走 `ota_check` #4 → #2。`S32` 失败时每轮要等内核看门狗，很慢 |
| **新槽通过 `S32` 后，首次验证失败，或 S33～S78 期间卡死、掉电** | **是，最低版本已是 V2** | 回到 A 后 A 的 SPL 版本过低，`while(1)`；A 是 successful，SPL 不递减 tries，每次仍选 A → **无限复位** |
| 升级成功后手动切回 A | 是 | A 的 SPL 被拒，tries 用完后自动回到 B |
| `SYNC=1` 或包版本相同 | — | 无冲突 |

- **救板**：AXP 不含 metadata 镜像，正常重烧不会降低最低版本，只能烧版本不低于 V2 的 AXP。**BondOption1 bit16 已烧写时不要做整片擦除（FDL `eraseall`）**：它会擦掉 metadata，而 SPL 在主备 metadata 都无效时直接失败（`boot/bl1/core/atf/ax_ar_metadata.c`），`-b` 也拒绝重建，板子永久无法启动。
- **不要把 `S32` 挪到 `ota_check` 之后作为修复**：验证失败的问题会好转，但新槽在门禁失败前已被标为 successful 且 BCB 已清理，SPL 会一直选它，无法自动回退；`SYNC=1` 时两个槽都会被覆盖；而且每次启动都会先运行 S33～S79 的服务再检查 rootfs 版本。
- 可选的修改方向（SDK 未实现，修改前先出方案并确认）：门禁保持在 `ota_check` 之前，BCB `stage=OTA` 时跳过 `-b`，等首次验证通过、BCB 清理后的正常启动再执行；OTA 首次启动（`state=1` 且当前槽为目标槽）门禁失败时，写 `state=3`、`abc -u <当前槽>`、`reboot -f`，交给旧槽的 `ota_check` #2 处理；非 OTA 启动仍 `halt -f`。
- 首次验证通过、`stage` 清理之前，不执行 `sample_rollback -u`、`-e`、`-t`，不烧 eFuse base。最低版本何时提升、是否保留旧槽作为回退副本，是产品策略。
- 降级包的版本低于最低版本时，即使 `NO_DOWNGRADE=0` 让 SWUpdate 安装了它，启动时也会被拒绝。

需在授权测试板确认：`halt -f` 后看门狗是否复位及耗时、ROM 在 SPL 卡死时是否自动换槽、AXDL 默认烧录是否会擦除 metadata。启动链细节交给启动类技能。

## 已知实现行为（按编写时源码）

用于解释现象，不是本技能默认要修的内容；用户要求修改时按最小改动处理并验证。

1. `ota_utils.lua` 的 `run_command` 只在 `popen` 失败时返回 false，不检查退出码。abc/bcb 执行失败时，`ota.sh` 与 `ota_check.lua` 仍按成功继续；排查时以板上实际 `abc -p`/`bcb -p` 结果为准。
2. `ota_check.lua` 复制失败分支调用 `set_ota_unbootable(update_slot_index)`，传入索引而不是槽名，这次标记不生效；下一次启动走 #2 时补做 `abc -u other`。
3. `bcb -p status` 字段不足 5 个时，`ota_check.lua` 抛错退出（非零），不重启；`bcb -p stage` 失败时按“不在 OTA”处理。
4. 内核 `boot-slot` 只输出 `Boot Slot: A` 或 `B`，缺 DT 属性时默认 A；脚本中对 `Unknown` 的判断在当前内核下走不到。非 A/B 布局会被当作 A。
5. `postfailure()` 只打印；安装失败后的状态由下次启动的 `ota_check.lua` 处理。
