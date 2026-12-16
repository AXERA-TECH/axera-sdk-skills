# AX8860 存储分区与固件传播

以下 SDK 路径均相对 SDK 根目录。介质分支和示例核对自 `build` 子仓 `42e25cb`；实际项目以生效配置与硬件为准。

## 展开项目配置

在可信 SDK 根目录运行。下面只读取 GNU Make 展开值，不运行 SDK 构建或打包目标；把 `proj` 和命令行开关换成原构建使用的值。命令行临时覆盖只能用于验证假设，不代替检查各子模块、XML 生成器是否使用同一配置。

```bash
proj=${proj:-AX8860_emmc}
make -s --no-print-directory -C build -f config.mak -f - p="$proj" libc=glibc layout <<'MAKE'
fields := PROJECT CHIP_TYPE ARCH LIBC FLASH_TYPE ROOTFS_FLAVOR SUPPORT_OTA_AB SUPPORT_OPTEE
fields += AXERA_EMMC_GPT AXERA_EMMC_ALTBOOT NAND_SIGN_TYPE USE_INITRAMFS_SOURCE
fields += SYS_DRAM_BASE SYS_DRAM_SIZE SYS_DRAM_SIZE_L2 OS_MEM_SIZE OS_MEM_SIZE_L2
fields += CMM_POOL_PARAM CMM_POOL_PARAM_L2 FLASH_PARTITIONS NOR_FLASH_PARTITIONS SSD_FLASH_PARTITIONS
fields += AUTO_FIT_PARTITION ROOTFS_PARTITION_SIZE ROOTFS_DEV ENV_DATA_FLASH_BASE
fields += KERNEL_BOOTARGS KERNEL_BOOTARGS_L2
$(foreach field,$(fields),$(info $(field)=$(strip $($(field)))))
.PHONY: layout
layout: ; @:
MAKE
```

## 介质分支

| 项目或配置 | 计算和取证入口 |
| --- | --- |
| `AX8860_emmc` | `FLASH_PARTITIONS`；该基线默认 `blkdevparts=mmcblk0:`，若实际 U-Boot/FDL `.config` 启用了 `CONFIG_AXERA_EMMC_GPT`，以 GPT 为分区事实，并检查 FDL 对 `blkdevparts` 的处理。`CONFIG_AXERA_EMMC_ALTBOOT` 会把 SPL 访问切到 eMMC Boot1，和 UDA 不在同一地址空间；不要用 `X6_emmc` 的默认配置替代。 |
| `AX8860_nand` | `mtdparts=spi-nand0:`，`ubi.mtd=rootfs`、`ubi0:rootfs`。项目 `Makefile` 的 `NAND_SIGN_TYPE` 区分 2 KiB 页 / 128 KiB PEB 与 4 KiB 页 / 256 KiB PEB；仍要用实物校验。核算 PEB、LEB、EC/VID 开销、坏块与 UBI 预留，检查 `.ubi`、卷名、挂载和 `modify_ubiattach.sh`。 |
| `AX8860_nor` | `mtdparts=nor0:`、`root=/dev/mtdblockN`、JFFS2。核对实际 erase size、分区编号、镜像内容和擦除单元，而非沿用 NAND 或 m57 的数值。 |
| `AX8860_ssd` / `AX8860_ssd_m2` | `NOR_FLASH_PARTITIONS` 和 `SSD_FLASH_PARTITIONS` 分属两个介质；`FLASH_PARTITIONS` 合并用于打包，不是一个连续的物理地址空间。分开校验 NOR 启动偏移及 NVMe GPT 分区名、可用 LBA 和 `root=/dev/nvme0n1pN`。 |
| `AX8860_card` / HAPS / Zebu / SLT 或其它派生板 | 查本项目的实际启动参数与打包目标；例如 `AX8860_card` 该基线是 `pcie_nor`，不是 eMMC 下载布局。 |

## 核算与修改

1. **布局**：`build/projects/<PROJECT>/partition.mak` 给出 `*_PARTITION_SIZE`、顺序和分支；`build/projects/partition_tbl.mak` 拼装分区 token。按实际介质计算 `[offset, end)`，校验相邻边界、空洞、重复名称、对齐及剩余空间；K/M 按 1024 换算。GPT 另核对起始 LBA、gap、逻辑扇区、保留头尾，不能把 Make 累加得到的 Flash offset 当 GPT 的起点。将 `calculate_flash_base` 派生的启动镜像、环境、`misc`、`metadata` 等偏移与消费端分别比对，尤其是 A/B、SPL 固定偏移和介质切换。
2. **镜像**：对 `rootfs`、`soc`、`opt`、`param` 等同时检查分区容量、文件系统生成参数和产物；稀疏 ext4 用展开大小或文件系统块数 × 块大小，不能仅用 `stat` 的 sparse 包大小。删除或新增分区前，核对镜像映射 `build/projects/package.mak`（`get_axp_parms` / `PAC_*`）、XML 的节点策略、FDL/U-Boot 的分区 ID 查找及固定引用。同时检查 `root=`、`ubi.mtd=`、`fstab`、`fw_env.config`、初始化脚本及 OTA 对分区名和槽位的引用。先明确旧数据如何迁移；无法证明链路支持时仅交付可审阅方案。
   - 新分区默认生成 `flag="1" select="1"` 的 `<Img>`；`make_axp.py` 以 `flag` 的 bit 0 判断是否需要输入文件，单改 `select=0` 不会取消要求。空分区要显式核对 `XML_IMG_OPTION`、最终 `flag/select/Type` 和 AXDL 行为，确认不会默认写入或擦除；带镜像的分区要证实文件映射和挂载路径都成立。
3. **eMMC `rootfs` 的两个大小**：当前非 A/B 示例 `ROOTFS_PARTITION_SIZE=8192M` 决定初始 ext4 大小；`AUTO_FIT_PARTITION=ROOTFS` 要求 `rootfs` 最后，生成 AXP XML 时变成 `size="0xffffffff"`（不是字节数），由 FDL 按可用容量展开。保留该机制时，固定大小的新 `data` 只能放在 `rootfs` 之前，并重新核对 `root=` 索引及数据迁移。核对最小 eMMC 能容纳初始镜像、其余分区及保留空间；带 `USE_INITRAMFS_SOURCE=TRUE` 的内核救援 initramfs 才负责首启扩 ext4。看 `build/projects/AX8860_emmc/rescue_rootfs/README.md` 和启动日志，不把 `df` 等同于分区大小。A/B 分支不允许使用 `AUTO_FIT_PARTITION`；两个 `rootfs` slot 各核容量、镜像和槽位引用。

## 固件传播与板端对照

1. **源码 → 固件**：从 Make 追到 SPL 的启动镜像偏移、U-Boot/FDL 的生成配置与生效 bootargs、Linux DTB，以及项目 `Makefile` 生成的文件系统镜像和挂载配置。变更分区顺序或启动偏移时重建相关消费者，不复用旧 FDL/U-Boot/SPL。eMMC 非 GPT 的 FDL 重分区路径会重建 `blkdevparts` 列表，不能据此假设内建 `root=` 索引也会重算；查 `boot/uboot/<version>/cmd/axera/{download/fdl_engine.c,boot/axera_boot.c}`。
2. **固件 → AXP/OTA**：`build/tools/gen_axp_xml.py` 用 `<PROJECT>.xml` 模板和有效 `FLASH_PARTITIONS` 生成 XML，`build/tools/make_axp.py` 打包。只核表时可对临时路径生成 XML（要求已有 `lxml`，该脚本会在项目目录短暂生成临时 Makefile；不要用脚本隐式安装依赖）。要交付 AXP 时，用项目正常构建流程，从 `build/` 执行适用的 `make p=<PROJECT> … all install axp` 后核对 `build/out/<PROJECT>_<LIBC>/images/` 和实际 `.axp`：`unzip -Z1 "$axp"` 确认成员，`unzip -p "$axp" "$proj.xml"` 读取包内 XML。比较 `<Partitions unit=...>` 的 `id/size/gap`、`<Img>` 的目标与文件、签名/介质变体及真实产物版本；该基线 eMMC 的 XML `unit="2"` 是 KiB。对 OTA 同步检查 `ota_env.txt`、适用的描述文件/槽位和写入范围；普通 OTA 更新不等于执行重分区。AXDL `Repartition` 只在计划明确要改布局且已授权时使用；布局移动后，核对不默认选中的 `PARAM` / `METADATA*` 是迁移、重建还是保留，不能假设旧位置数据会自动跟随，也不默认清空。
3. **包 → 板端**：采集 U-Boot/FDL 串口日志、`cat /proc/cmdline`、`cat /proc/partitions`；块设备可用 `lsblk -b -o NAME,START,SIZE,LOG-SEC,PARTLABEL,FSTYPE,MOUNTPOINT` 和 GPT 只读表（如 `sfdisk --json <disk>`），注意 `lsblk -b` 的 `START` 仍需按该工具的扇区单位解释。NOR/NAND 用 `cat /proc/mtd`、必要时 `mtdinfo` 或 `ubinfo -a`。用 `findmnt /`、`df -h /` 以及 `/soc`、`/opt`、`/param` 的实际挂载/文件系统容量，核对名称、偏移、大小、挂载及选中槽位。若有自动扩容，区分“FDL 分区已变大”和“文件系统已扩容”，检查首启扩容结果。
4. **板端工具缺失时**：目标 rootfs 可能只有 BusyBox，没有 `lsblk`/`findmnt`/`sfdisk`。此时用 `cat /proc/partitions`、`/sys/block/<disk>/<part>/start|size`（按 512 B 扇区换算）、`cat /proc/mounts`、`df -h` 取证，并在报告里注明扇区单位。若 `cat /proc/mtd` 为空，说明内核未暴露该介质（常见于只由 U-Boot/FDL 使用的 NOR），不要据此判断 NOR 无分区；改用 U-Boot/FDL 串口日志和 AXP XML 核对，并检查 `/etc/fw_env.config` 是否仍指向不存在的 `/dev/mtdN`。eMMC 的 `fw_env.config` 通常指向 `/dev/mmcblk0pN`（env 分区）；`fstab` 的 root 条目可能只是带 `noauto` 的占位，以 `/proc/cmdline` 和 `/proc/mounts` 为准，但文件系统类型/挂载选项不一致仍要记录。

SDK 参考：`docs/external/source/zh-CN/tools_docs/axdl.md`、`docs/external/source/zh-CN/media_docs/module_guides/sdk_usage/sdk_usage_uboot_porting.md` 的 AXDL repartition 节。
