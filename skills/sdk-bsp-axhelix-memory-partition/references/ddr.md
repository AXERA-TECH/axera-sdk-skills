# AX8860 DDR 布局与生效链

以下 SDK 路径均相对 SDK 根目录；用当前 checkout 搜索源树版本，示例取自 `build` 子仓 `42e25cb` 的 `AX8860_emmc`。

## 划分 Linux 与 CMM

- `build/projects/<PROJECT>/partition.mak`：落实 `SYS_DRAM_BASE` / `SYS_DRAM_SIZE[_L2]`、`OS_MEM_SIZE[_L2]`、`ADAPTIVE_MEM_SIZE` 及派生的 `CMM_START_ADDR[_L2]`、`CMM_POOL_PARAM[_L2]` 和 `KERNEL_BOOTARGS[_L2]`。`_L2` 是该项目的另一个 DDR 容量分支，不是通用的 128 GiB 开关：例如本基线 `AX8860_ssd_m2` 的 `_L2` 为 32 GiB。
- 对单段连续 DDR 的上述公式，`CMM 起点 = DRAM_BASE + OS_MiB × 2^20`，`CMM 容量 = DDR_MiB − OS_MiB`；`adaptive` 紧随 OS，`anonymous` 接在 `adaptive` 后，默认占 CMM 剩余空间。先确认实际 DDR 和生效 bootargs，再按目标分支调整 `OS_MEM_SIZE` 或 `OS_MEM_SIZE_L2` 等源变量；用派生结果检验两档，不独立改某个下游地址掩盖公式不一致。
- 保留 64 位物理地址；DT 的两个 cell 用 `(hi << 32) | lo` 合成。验证 `cmmpool=name,flag,start,size[:...]` 的池名、地址、`K`/`M` 单位、页对齐及 `adaptive` 所需的内存热插拔块对齐。新增/删除命名池前核对业务绑定；不要把 `anonymous` 当成可无条件删除的普通池。

| eMMC 示例档位 | DDR 区间（不含末地址） | OS 配额 | CMM 池：起点 / 容量 |
| --- | --- | --- | --- |
| 默认 | `[0x4000000000, 0x5000000000)` | 16 GiB | `adaptive` `0x4400000000` / 1 GiB；`anonymous` `0x4440000000` / 47 GiB |
| `_L2` | `[0x4000000000, 0x6000000000)` | 64 GiB | `adaptive` `0x5000000000` / 1 GiB；`anonymous` `0x5040000000` / 63 GiB |

OS 配额不是 `/proc/meminfo` 的 `MemTotal`：需要考虑保留区、内核自身开销及热插拔状态。若 `adaptive` 已转给 Linux，以实际所有权为准，不能同时算作 CMM；排查时可只读 `mem_cmm_adaptive_add`（若当前驱动存在）中的 `in_cmm` / `os_owned` 状态，不触发热插拔。

## 预留区与镜像生命周期

1. 查 Linux DTS `kernel/linux/<kernel>/arch/arm64/boot/dts/axera/<PROJECT>.dts` 及 `.dtsi`；核对 `memory`、`reserved-memory`、`/chosen/bootargs`、`cmmpool` 和动态 CMA。eMMC 的 ATF/OP-TEE 预留在低 DDR，由 `ATF_RESERVED_*`、`OPTEE_RESERVED_*` 派生；同步检查 SPL、ATF、OP-TEE 的加载、链接和共享内存参数。OP-TEE carveout、共享内存与安全区的归属要按实现确定，不重复扣减。
2. 对 DTB、内核、sysdump、U-Boot、固件头和解压暂存区分别记录起点、最大占用、阶段。eMMC 示例中 SPL 通过 `UBOOT_IMG_HEADER_BASE[_L2]` 选择 DDR 高端加载位置；这是启动阶段的占用，不能直接当成运行期 CMM 重叠或永久 carveout。核对 U-Boot relocation、在 sysdump 路径是否仍需保留，以及 Linux 接管后是谁拥有该范围。对每个阶段，区分故意的父子包含与独立所有者重叠。
3. 查 `boot/bl1/spl/Makefile`、`boot/{atf,optee}/Makefile`、U-Boot `include/configs/axhelix_common.h`、`cmd/axera/{include/axera_ddr.h,boot/axera_boot.c,download/fdl_engine.c}`。一起核对内建 bootargs、按 DDR 档位选择的版本和持久环境；板端 `/proc/cmdline` 是 Linux 实际收到的参数，不能用静态 DTB `/chosen` 替代。
   - **OS 超过 DT 已描述的内存**：当前 eMMC 静态 DTS 的 `memory` 为 64 GiB；U-Boot 即使探测到 128 GiB，`AX8860_emmc_defconfig` 默认关闭 `CONFIG_ARCH_FIXUP_FDT_MEMORY`，此时 `fdt_fixup_memory_banks()` 是空实现。ARM64 Linux 的 `mem=` 只限量、不新增 bank（`arch/arm64/mm/init.c`）。例如给 128 GiB 版 Linux 分 72 GiB，除 `OS_MEM_SIZE_L2` 和 CMM 外，还须验证送入 Linux 的 FDT 有足够内存，必要时用板型专属 DTB 或验证过的运行时修正；不能把共享 DTS 无条件改为 128 GiB，影响 64 GiB 板。
4. CMM 实际配置见 `kernel/osdrv/private_drv/sys/cmm/src/ax_cmm_mem.c`：`cmm_config_en=0` 时优先 kernel cmdline；未取到才用 `insmod` 参数，参数为 `none` 时读 DTS。`cmm_config_en=1` 跳过 cmdline。比较包内 `soc` 的 `scripts/auto_load_all_drv.sh` 与源码；`AX8860_emmc/Makefile` 会在生成 `soc` 时替换脚本参数，不能只改模板。调整 OS/CMM 边界时不以改加载脚本代替同步 `mem=`。

## 取证

- **离线**：从当前构建取未签名 `.dtb`，用 `dtc -I dtb -O dts "$dtb"` 或 `fdtget -t s "$dtb" /chosen bootargs`，并核对 `reserved-memory` 的实际 `reg` 与生成头。对签名/加密镜像用匹配的未签名产物交叉检查；检查 DDR `_L2` 路径不能只看 DTB 的默认 bootargs。
- **板端只读**：收集 DDR 探测及 U-Boot 选择日志、`cat /proc/cmdline`、`cat /proc/iomem`、`cat /proc/meminfo`、`cat /proc/ax_proc/mem_cmm_info`；需要时解析 `/sys/firmware/fdt` 或 `/proc/device-tree`。把 `/proc/iomem` 和 CMM 打印的闭区间末地址换成 `end = last + 1` 再比较；必要时使用具备可见权限的日志，不把被屏蔽的地址当成零地址。`/proc/iomem` 的 `System RAM` 起点可能因 ATF/OP-TEE 预留而高于 DDR base（如 `0x4000500000` 对应 5 MiB 预留），不要把这部分缺口当成内存丢失。以池名、64 位起点、大小及当前所有权验收。

SDK 参考：`docs/external/source/zh-CN/media_docs/module_guides/{sys_control,sys_debug}.md`。
