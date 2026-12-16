# 构建与打包

路径相对 `<SDK>`。以下按编写时 `build` 仓库 HEAD 的源码记录；当前工作区可能有本地修改（`git -C <SDK>/build status --short`、`git -C <SDK>/build diff projects/X6_emmc/`），以实际有效值为准，并在报告中说明是默认值还是本地改动。

## 支持范围

`docs/.../sdk_usage_ota_ab.md` §16.1.1 声明：OTA A/B 暂时仅支持 `X6_emmc`。`build/tools/ota/config/` 下虽然还有 `AX8860_emmc`、`AX8860_ssd`、`AX8860_nand` 模板，`third-party/swupdate` 中也有 NAND/UBI/NVMe 分支，这些都不构成对应工程的支持声明；它们的 `project.mak` 中 `SUPPORT_OTA_AB := FALSE`。用户要求其他工程时，说明支持边界，只做只读分析或按明确授权单独设计。

`X6_emmc` 也只有 Buildroot rootfs 支持 OTA A/B（§16.2.2、§16.3.3），Debian rootfs 不支持。`build/projects/X6_emmc/` 下的 `rootfs_debian_ota/`、`debian_rootfs_ota.filelist`、`fstab_debian_otaab` 等 Debian OTA 文件仍在源码中，但不构成支持声明；不要为 Debian 生成或发布 SWU，也不要用命令行 `SUPPORT_OTA_AB=TRUE` 强制开启。不支持通过 OTA 在 Buildroot 与 Debian 之间切换，换形态需用 AXDL 烧录完整 AXP。

## X6_emmc 默认配置

| 配置 | 默认值（HEAD） | 位置 | 说明 |
| --- | --- | --- | --- |
| `ROOTFS_FLAVOR` | `debian` | `projects/X6_emmc/project.mak`：`ROOTFS_FLAVOR ?= debian` | `config.mak` 的 `?= buildroot` 只在工程未设置时生效；命令行值被 `config.mak` 规范化，只允许 `buildroot`、`debian`。OTA 必须用 `buildroot` |
| `SUPPORT_OTA_AB` | `FALSE`（因默认 flavor 为 `debian`） | `project.mak`：`ROOTFS_FLAVOR` 为 `debian` 时 `:= FALSE`，否则 `:= TRUE`；不受 `AX_BOOT_OPTIMIZATION_SUPPORT` 影响 | `ROOTFS_FLAVOR=buildroot` 时自动为 `TRUE`。命令行值仍能覆盖工程设置，所以 Debian 加 `SUPPORT_OTA_AB=TRUE` 也能构建，但不受支持。仍在每条 make 命令显式传 `ROOTFS_FLAVOR=buildroot SUPPORT_OTA_AB=TRUE`，不要只在 `swu` 步骤传 |
| `AX_BOOT_OPTIMIZATION_SUPPORT` | `FALSE` | 同上 | 保留 U-Boot 启动链；启动优化会跳过 OTA 依赖的链路 |
| `AXERA_EMMC_ALTBOOT` / `AXERA_EMMC_GPT` | `TRUE` / `TRUE` | 同上 | Alt Boot 时 SPL 在 `mmcblk0boot0`，不在 GPT；ALTBOOT 依赖 GPT |
| `ROOTFS_DMVERITY` | debian 为 `FALSE`，否则 `TRUE` | 同上；约束见 `config.mak` | dm-verity 只允许 `X6_emmc` + `buildroot` |
| `SIGN_USE_RSA3072` | `FALSE`（RSA-2048） | 同上 | 决定 `PRIV_KEY`/`PUB_KEY` 默认路径 |

`build/out` 下已有的 AXP/SWU 或 `ota_env.txt` 只说明某次构建用了什么参数，不能据此判断默认值，也不能替用户选择目标。

## 构建命令

在 `<SDK>/build` 执行；两步使用完全相同的工程、A/B、rootfs、密钥参数。

```bash
make p=X6_emmc SUPPORT_OTA_AB=TRUE ROOTFS_FLAVOR=buildroot all install axp
make p=X6_emmc SUPPORT_OTA_AB=TRUE ROOTFS_FLAVOR=buildroot swu
```

- `swu` 只打包，不编译镜像、不重做 AXP。修改镜像、分区、公钥、设备脚本后先重新 `all install axp`。
- 一次 SWU 只能携带一种 rootfs：`swu_make.sh` 检查 `ota_env.txt` 中 `ROOTFS_FLAVOR` 单词数大于 1 时报 `SWU needs a single ROOTFS_FLAVOR`。
- 首次启用 A/B、由非 A/B 切换、或修改实体布局后，先用 AXDL 烧录完整 AXP 建立两槽，不能用 SWU 转换布局。

主机依赖：`python3`（生成器 `import libconf`）、`openssl`、`unzip`；差分需要 `rdiff`；`ROOTFS_DMVERITY=TRUE`（即 X6 buildroot 默认）时 `swu_make.sh` 调用 `rootfs_sparse.py verify`，需要 `veritysetup`（可用 `VERITYSETUP` 环境变量指定）。

## 打包流程

```text
projects/X6_emmc/Makefile axp
  └─ 写 out/X6_emmc_glibc/images/ota_env.txt，生成 AXP
build/Makefile swu（要求 SUPPORT_OTA_AB=TRUE，否则 $(error)）
  ├─ 清空并创建 out/X6_emmc_glibc/objs/ota/images
  ├─ 复制 config/X6_emmc/custom_ota.sh、sw-description-source
  ├─ CERT_KEY=$(PRIV_KEY) 经环境传入，私钥不复制
  └─ tools/ota/swu_make.sh -n X6_emmc -l glibc
       ├─ source ota_env.txt；校验 VERSION 格式；单 flavor 检查；文件存在检查
       ├─ 按 IMAGE_MAP 把模板 filename 替换为 AXP 内实际文件名
       ├─ OLD_AXP（可选）解压后改名为 old_<文件名>；再解压新 AXP
       ├─ dm-verity rootfs：rootfs_sparse.py verify
       ├─ 生成 objs/ota/config（ota_env 全部变量 + VERSION + RESUME + SYNC）
       ├─ replace_file.py 展开包内 ota.sh 的 @@PARTITION@@/@@RESUME@@/@@SYNC@@
       └─ python3 -m swugenerator.main -s ... -a objs/ota/images -k RSA,$CERT_KEY -c config -o out/<AXP 基名>.swu create
```

工作目录是 `objs/ota/images/`（解压后的 AXP、`old_*`、包内脚本），`images/` 只放 `ota_env.txt` 和原始产物。输出为 `build/out/<AXP 文件名去掉 .axp>.swu`；不要按文件时间挑“最新包”，用 `ota_env.txt` 的 `AXP_PATH` 对应。

### ota_env.txt

由 `projects/X6_emmc/Makefile` 的 `axp` 目标写入（不依赖 `SUPPORT_OTA_AB`）：

| 字段 | 内容 |
| --- | --- |
| `PARTITION` | `UDA_DISK_PARTITIONS`；Alt Boot 时不含 `spl/spl_b`。包内 `partition_check` 与板端 `get_part.sh` 比较 |
| `SPL_B_OFFSET` | Alt Boot 为 `256K`，否则 `0`；填入模板 B 槽 spl 的 `offset` |
| `AXP_PATH` | 本次 AXP 绝对路径；buildroot 与 debian 的 AXP 不同 |
| `ROOTFS_FLAVOR` | 本次 flavor；OTA 包须为 `buildroot`，为 `debian` 时说明不受支持 |
| `ROOTFS_IMG` | buildroot：`rootfs_signed_sparse.ext4`（dm-verity）或 `rootfs_sparse.ext4`；出现 `debian_rootfs_sparse.ext4` 表示这是不受支持的 Debian 构建 |
| `VERSION` | `build/version.mak` 的 `SDK_VERSION` 去掉 `V`；`swu_make.sh` 要求 `N.N.N[.N][_14位时间戳]`，写入包时去掉时间戳。同一 `SDK_VERSION` 重新构建的包版本相同 |

`SUPPORT_OTA_AB=TRUE` 且 Alt Boot 时，`axp` 还检查 SPL 不超过 262144 字节，否则会覆盖 `spl_b`。

### 文件名映射（IMAGE_MAP）

模板 `filename` 按前缀替换：

| 模板前缀 | 替换为 |
| --- | --- |
| `spl` | `spl_X6_emmc_signed.bin` |
| `atf` | `atf_bl31_signed.bin` |
| `optee` | `optee_signed.bin` |
| `u-boot` | `u-boot_signed.bin` |
| `dt` | `X6_emmc_signed.dtb` |
| `kernel` | `boot_signed.bin` |
| `rootfs` | `ROOTFS_IMG` 指定的文件 |
| `soc` | `soc_sparse.ext4` |
| `set` | `opt_sparse.ext4`（模板写 `set.img`，对应 `opt` 分区） |

未匹配的名字（`custom_ota.sh`、`ota.sh`）原样保留，必须已在 `objs/ota/images`。新增镜像若使用新的占位名，要同步 `IMAGE_MAP`，或直接写 AXP 内的实际文件名。

## sw-description 模板（X6_emmc）

`build/tools/ota/config/X6_emmc/sw-description-source`：

- `version = "@@VERSION@@"`，`reboot = false`，`hardware-compatibility: ["1.0"]`（含义见[硬件兼容](#硬件兼容)）。
- 软件集合 `stable`，`A`/`B` 分别表示**要写入的目标槽**。板端运行在 A 时选 `stable,B`。
- images：`spl`、`atf`、`optee`、`uboot`、`dtb`、`kernel` 为 `raw`；`rootfs`、`soc`、`opt` 为 `raw_fs`；全部 `compressed = "zlib"`。设备为 `/dev/link/ota_<name>`（B 为 `_b`）。
- B 槽 spl 有 `offset = "@@SPL_B_OFFSET@@"`；A/B spl 在 Alt Boot 下指向同一个 `mmcblk0boot0`。
- raw 条目带 `properties.rdiffbase`（指向另一槽设备），`kernel` 下有注释的 `#type = "rdiff_image"`；每条都有注释的 `#readback = "1"`。
- scripts 顺序：`whitelist`、`blacklist`（均已配置但 `skip = "1"`）、`custom_ota.sh`（shellscript）、`ota.sh`（lua）。
- 修改时 A/B 两侧同时修改，合并进已有 `images`/`files`/`scripts` 列表，不重复定义属性。

`param/param_bak`、`misc/misc_bak`、`metadata/metadata_bak` 不在更新清单中。实际升级对象只由 `images`/`files` 决定。

### 硬件兼容

SWUpdate（`core/hw-compatibility.c`）在验签和解析 `sw-description` 之后、执行任何 script 之前做硬件兼容检查：

- 读取板端 `/etc/hwrevision`，按空白取前两个字段 `<board> <revision>`。X6 的文件来自 `build/projects/X6_emmc/rootfs/etc/hwrevision`，内容为 `X6 1.0`；Buildroot 由 `rootfs.filelist`（`$(PROJECT)/rootfs/etc/*`）安装。
- 只用 `<revision>` 与 `hardware-compatibility` 列表逐项比较：普通字符串要完全相等；以 `#RE:` 开头的按 POSIX 扩展正则匹配（不锚定）。`<board>` 不参与比较，所以该检查不能区分不同板型。
- 文件不存在、字段少于两个或列表中没有匹配项时，报 `SW not compatible with hardware`，安装不开始，板端状态不变。
- 新板型或新硬件版本：同时修改新 rootfs 的 `/etc/hwrevision` 和模板中的列表。已出货设备仍按它当前 rootfs 中的文件判断，所以新包的列表要包含旧设备的 revision，直到这些设备完成升级。不要靠删掉列表或在 `EXTRA_ARGS` 里传 `-H` 绕过检查。

离线核对：`inspect_swu.py <swu> --hwrevision <板端 /etc/hwrevision 内容文件>`。

### 部分升级

模板按目标槽写全部启动镜像和 rootfs/soc/opt。只保留部分条目（例如只写 kernel）时，包内 `ota.sh` 的行为不变：preinst 先把整个目标槽标为 unbootable，postinst 再把目标槽标为 active。没写入的分区保留目标槽原有内容；这些内容可能来自更早的版本，也可能是上次中断或失败留下的。启动目标槽时会把新 kernel 和这些旧内容组合在一起。

- 只有能证明目标槽其余分区与当前运行槽逐字节一致时（例如上次升级用 `SYNC=1` 且同步成功），部分升级才有意义；这需要设备侧证据，不能靠版本号推断。
- 默认使用全量包。确需部分升级时，A/B 两侧删除相同条目，并在发布说明中写明前提。
- 离线核对：`inspect_swu.py <swu> --env <ota_env.txt>` 按 `PARTITION`（Alt Boot 时加上 spl）列出每个目标槽缺少的分区，结果为警告，不判定为错误。

## 包内安装脚本 ota.sh（Lua）

`build/tools/ota/ota.sh` 内容是 Lua，在设备上由 SWUpdate 调用：

| 函数 | 动作 |
| --- | --- |
| `preinst` | `partition_check()` → BCB `status = "2:<目标槽索引>:0:<RESUME>:<SYNC>"` → `abc -u <目标槽>` → BCB `stage = "OTA"` |
| `postinst` | `abc -a <目标槽>` → RomCode 启动信息写 `(目标槽,0,0)` → `state = 1` |
| `postfailure` | 只打印，不做恢复 |

`partition_check` 把 `get_part.sh` 输出与 `@@PARTITION@@` 去空白后逐项规范化为 KiB（只接受 `<数字>K|M(<名字>)`），名字、大小、顺序都必须一致。`get_part.sh` 输出为空时回退读 `/sys/class/mtd`。离线比较可用 `scripts/check_layout.py`。

SWUpdate core（`core/installer.c` `install_images`）先运行全部 scripts 的 preinst，再写 images，最后 postinst；设置了 `installed-directly` 的镜像在流式解包时就已写入，早于 preinst。X6 模板没有使用 `installed-directly`；加入时须重新确认目标槽保护先于写入。

`custom_ota.sh` 按 `$1` 分发 preinst/postinst/postfailure，默认只打印；SWUpdate 执行前会 chmod，仓库中文件权限不影响执行。回调应以非零退出码报告错误，不要在回调中重启、清 BCB 或绕过 `ota.sh` 的状态设置。

## RESUME / SYNC / OLD_AXP

均为打包时环境变量（`make ... VAR=x` 或 `VAR=x make ...`），不是板端运行参数：

| 变量 | 默认 | 作用 |
| --- | --- | --- |
| `RESUME` | `1` | 写入 BCB `enable_resume`；失败后由可用槽恢复另一槽内容。不是下载断点续传 |
| `SYNC` | `0` | 写入 `enable_sync`；首次启动验证成功后把当前槽复制到另一槽，会覆盖旧版本 |
| `OLD_AXP` | 空 | 提供差分基线；不修改模板 `type` 就不会产生差分条目 |

## 生成器行为

`build/tools/ota/swugenerator/`（上游 swugenerator 0.4 的本地版本）：

- 先展开 `@@VAR@@`（变量来自 `objs/ota/config`），再用 libconf 解析。
- `compressed`：`zlib`（`gzip -9 -n --rsyncable`，文件名加 `.zlib`）或 `zstd`。
- `sha256` 写入最终产物（压缩或差分后）的哈希。
- rdiff：`type` 含 `rdiff` 时删除 `compressed`；在 `-a` 目录找 `old_<替换后的文件名>`（例如 `old_boot_signed.bin`），执行 `rdiff signature` + `rdiff delta`。
- readback：只处理 `readback = "1"`，在同一槽的 `scripts` 前部插入 `type = "readback"`，`size` 为原始文件大小、`sha256` 为原始文件哈希、`offset` 固定 `"0"`。sparse 镜像、带偏移的 B 槽 SPL 不能直接启用。
- 签名：`openssl dgst -sha256 -sign <PRIV_KEY> -out sw-description.sig sw-description`。生成器支持 `RSA,<key>,<口令文件>`，但 `swu_make.sh` 固定只传 `RSA,$CERT_KEY`，所以 `make swu` 路径不能使用带口令的私钥。
- 包为 cpio newc（crc），`sw-description` 在首位，签名第二。

只读检查生成的包：

```bash
python3 <SKILL_ROOT>/scripts/inspect_swu.py <SDK>/build/out/<name>.swu \
    --pubkey <rootfs 中的 usr/lib/swupdate/public.pem>
```

它检查结构、占位符、artifact 与 sha256、A/B 对称和 rdiffbase，并可用板端公钥验签；不解压、不校验板端布局。

## 签名与密钥

| 对象 | 来源 | 说明 |
| --- | --- | --- |
| `PRIV_KEY` | `projects/common.mak`：RSA-2048 为 `tools/imgsign/private.pem`，RSA-3072 为 `tools/imgsign/key_3072/private.pem` | 经 `CERT_KEY` 传给生成器；同一变量也用于镜像签名和 dm-verity 元数据签名 |
| `PUB_KEY` | RSA-2048 为 `tools/imgsign/public.pem`，RSA-3072 为 `tools/imgsign/key_3072/pubkey.pem` | PKCS#1（`BEGIN RSA PUBLIC KEY`） |
| 板端 `public.pem` | `third-party/swupdate/Makefile`：`openssl rsa -RSAPublicKey_in -in $(PUB_KEY) -pubout` | SubjectPublicKeyInfo（`BEGIN PUBLIC KEY`），装到 `/usr/lib/swupdate/public.pem` |

- `build/Makefile` 复制到 `objs/ota/public.key` 的文件不被使用；只重新 `make swu` 不会更新设备信任的公钥。
- 换钥要重新安装 swupdate、重做 rootfs 与完整 AXP，再做 SWU。设备仍持旧公钥时，新密钥签名的包应当被拒绝；过渡方案见 `sdk_usage_ota_ab.md` §16.6.9.3。
- SDK 自带密钥不能作为量产密钥；私钥不进入日志、工单或技能输出。不读取、不打印私钥内容。
- 不以关闭验签（`SIGNED_IMAGES`）作为修复。

## SWUpdate 编译配置

`third-party/swupdate` 只在 `SUPPORT_OTA_AB=TRUE` 时编译。功能开关以 `configs/ax8860_defconfig` 和 Makefile 的 `HAVE_*` 为准（`README.md` 中“禁用 Lua/webserver/download/SSL”的描述与之不符）：

- 开启：`SIGNED_IMAGES`（RSA，含 `HASH_VERIFY`）、`HW_COMPATIBILITY`、`LUASCRIPTHANDLER`、`SHELLSCRIPTHANDLER`、`RAW`、`RDIFFHANDLER`、`READBACKHANDLER`、`WEBSERVER`、`DOWNLOAD`、`DISKPART`、`BOOTLOADERHANDLER`（U-Boot env）等。
- `HAVE_LIBMTD=n`：依赖 MTD 的 `CFI`、`UBIVOL` 等即使写在 defconfig 也不会生效；`UBIATTACH` 显式关闭。
- 未开启 `ENCRYPTED_IMAGES`：SWU 只签名，不加密。

## 遗留目录

`build/tools/swupdate/`（`make_ota_pkg.sh`、`mkswu/`）没有被任何现行 Makefile 引用，引用的路径也不存在；不要使用其中的脚本或密钥。

## 分区增删

按 `sdk_usage_ota_ab.md` §16.5 联动修改 `partition.mak`/`partition_tbl.mak`、镜像目标与 `PAC_*`、模板 A/B 两侧、挂载（`ota_mount`）。注意：

- 改变实体布局后 `partition_check` 会拒绝旧设备，必须重烧完整 AXP；禁止删除布局检查。
- `ota_check.lua` 按 `/dev/link/ota_*_b` 枚举同步/恢复对象，新增 `xxx/xxx_b` 会自动进入整分区复制；`*_bak` 不在其中。保存独立数据的分区先设计同步策略。
