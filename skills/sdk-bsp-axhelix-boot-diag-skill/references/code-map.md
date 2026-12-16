# AXHELIX 启动代码地图

以下路径均相对于 AXHELIX SDK 工作区根目录；行号应以当前分支实际文件为准，不假设固定绝对路径。

基线组件：`boot/bl1`、`boot/atf/arm-trusted-firmware-lts-v2.8.36`（`plat/axera/axhelix`）、`boot/optee/optee_os-4.6.0`、`boot/uboot/u-boot-2026.01`、`kernel/linux/linux-6.18.33` 与 `kernel/osdrv/ext_drv/include`。

| 阶段 | 文件 | 可确认行为 | 关键日志 / 证据 |
|---|---|---|---|
| BL1 串口开关 | `boot/bl1/common/include/printf.h` | `AX_BOOT_OPTIMIZATION_SUPPORT` 置 `DEBUG=0`，将 `info`/`debug`/`printf` 变为 `NOOP` | `project.mak` 宏开关、实际镜像是否重编 |
| BL1 串口与 Secure Debug | `boot/bl1/spl/spl_main.c`、`boot/bl1/driver/secure/secure_debug.c` | `init_sequence_f` 中先静态应用调试口策略，再初始化 `USE_UART` (`UART0_BASE`) 与 `UART2_BASE`；加载镜像后再读动态授权 | `CPFD_SYS_BOND_OPT0`、`secure-debug: no valid authorization...`、`AX_SD_MAGIC` |
| BL1 时钟 / PLL / WDT | `boot/bl1/board/board.c`、`boot/bl1/driver/wdt/wdt.c` | `wdt_init()` 配 WDT0 为 10 s 复位；`chip_init()` 切 NPU/INTCNT/LJ 100 MHz 与 CPU PLL 1650/1200 MHz | `init_sequence_f[%d] ret fail`、PLL wait 超时、10 s 周期重启 |
| 启动介质识别 | `boot/bl1/spl/spl_main.c` | `boot_mode_init()` 读 `TOP_CHIPMODE_GLB_SW`，`setup_boot_mode()` 写入 `iram_misc_info->bootinfo` | `flash_type = %d`、`The system boot from eMMC / NOR / NAND / PCIe nor` |
| LPDDR5 初始化 | `boot/bl1/driver/ddr/axhelix_ddr/axhelix_ddr.c`、`phyinit/user/aks_ddrphy_setup_user_wait_firmware_done.c` | 多 DDRSYS 初始化与 PHY training firmware 轮询；`DDR_DIAGS_EN` 会切 2000000 波特率并关 WDT | `axhelix_ddr_init completed!`、`ddr init fail`、`FIRMWARE EXCUTE FAILED!`、`polling timeout` |
| PCIe Boot 握手 | `boot/bl1/driver/pcie/pcie-boot.c`、`boot/bl1/driver/include/pcie.h` | `pcie_boot_early_init()` 建 EP/down_rc；`pcie_boot_post_ddr()` 写 `DDR_INIT_DONE` 到 `CPFD_SYS_IRAM_BASE + 0x23000`，host 传镜像时等 `boot_flag` | `PCIe: DDR init done`、`PCIe: wait boot_flag timeout`、`pcie_boot_post_ddr failed` |
| BL1 镜像加载与验签 | `boot/bl1/spl/spl_main.c`、`boot/bl1/core/boot/boot.c` | `loader->init()`、`partation_initial()`、逐项加载 `atf`/`optee`/`uboot`/`ramdisk`，校验头(`0x55543322`)、gzipd、checksum/RSA/AES | `flash:%s init failed`、`partation reinitial fail`、`load img_header failed`、`%s image verification failed`、`%s image load failed` |
| OTA A/B 槽位管理 | `boot/bl1/common/android_ab_manage.c`、`boot/bl1/common/boot_misc.c` | 比对 `ROM_BOOT_SLOT` 与 `misc` BCB 槽位；不一致触发 `chip_rst_sw()`，计数存于 `CPU_SYS_DUMMY_SW2_REG`，达 255 停机 | `Misaligned slot choice`、`Loop slot%d to limit 255`、`android_ab_manage failed: %d, WDT disabled, halt` |
| IRAM 共享 ABI | `kernel/osdrv/ext_drv/include/ax_iram_misc_info.h`、`ax_ar_iram_abi.h` | `IRAM_BASE + 0x22C00` 存放 `bootinfo`、`ddrinfo`、`ota_ab_info`、`antirollback` (`0x41584952`, ABI v4, 288B)、`debugpolicy` | 各阶段头文件版本一致性、ATF/U-Boot IRAM 校验日志 |
| Anti-Rollback 校验 | `boot/bl1/core/atf/atf.c`、`ax_ar_metadata.c`、`boot/uboot/u-boot-2026.01/arch/arm/mach-axera/axhelix/rollback.c` | SPL 校验 eFuse1 + metadata 并发布到 IRAM；ATF BL31 校验 ATF 版本；U-Boot 经 OP-TEE PTA 校验 `optee`/`uboot` | `anti-rollback: check ... failed`、`anti-rollback: bad iram ...`、`import IRAM metadata blob failed` |
| ATF BL31 / OP-TEE BL32 | `boot/atf/.../plat/axera/axhelix/bl31_plat_setup.c`、`boot/optee/.../plat-axera/main.c` | BL31 校验 `atf_bl_params`、初始化 GICv3/Firewall、引导 BL32(OP-TEE) 与 BL33(U-Boot)；均受 UART0 调试策略控制 | `axhelix bl31_setup`、`axera_console_enabled()`、OP-TEE `plat_console_init()` |
| U-Boot 复位原因与安全调试 | `boot/uboot/u-boot-2026.01/arch/arm/mach-axera/axhelix/axhelix.c`、`secure_debug.c` | `print_boot_reason()` 读并清除 `CPFD_SYS_GLB_24M_CSR_POR_OFFSET`；`ft_system_setup()` 按调试策略禁用 UART0 并注 `console=ttynull` | `boot_reason:0x...`、`reset sub-reason: ...`、FDT `/chosen/bootargs` |
| U-Boot 内核加载与 dm-verity | `boot/uboot/u-boot-2026.01/cmd/axera/boot/axera_boot.c`、`dm_verity.c` | 从 eMMC / NVMe SSD / NOR / NAND 读 `kernel`/`dtb`（或 `_b`），安全验签、解压、校验、`axera_dm_verity()`、改写 `bootargs` 并 `booti` | `kernel image read failed`、`kernel image secureboot checked failed`、`dm-verity: rootfs verification failed` |
| 下载启动 FDL | `boot/bl1/fdl/fdl_main.c` | 读 `COMM_SYS_DUMMY_SW0` 区分 `DL_CHAN_UART`/`DL_CHAN_USB`，DDR init 后进入 FDL 下载 | `enter download mode`、`ddr init fail` |
| Linux SPI NAND ECC | `kernel/linux/linux-6.18.33/drivers/mtd/nand/spi/core.c` 及同目录厂商驱动 | `spinand_check_ecc_status()` 优先调用器件 `eccinfo.get_status`，缺省时才按 `STATUS_ECC_MASK` 判断 | `spinand_check_ecc_status`、具体厂商 `.c`（如 `winbond.c`/`gigadevice.c`） |
| Userspace 启动门禁 | `build/projects/AX8860_emmc/rootfs/etc/init.d/rcS`、`S32antirollback`、`S90secure-debug`、`AX8860_nand/.../S99checkboot` | `rcS` 挂载 `pstore` 与驱动；`S32antirollback` 校验 rootfs 版本失败执行 `halt -f`；`S99checkboot` 维护 A/B `bootable` 寄存器 | `Rootfs anti-rollback check failed`、`secure-debug: boot count update failed` |

## 推荐只读命令

```bash
rg -n "DEBUG|init_sequence_f|ddr init fail|flash:.*init failed|image load failed|BOOT_KERNEL_FAIL|android_ab_manage failed" \
  boot/bl1/common boot/bl1/board boot/bl1/spl boot/bl1/fdl boot/bl1/core
rg -n "ax_ar_check_transport|axhelix_bl31_early_platform_setup|axera_console_enabled" \
  boot/atf/arm-trusted-firmware-lts-v2.8.36/plat/axera/axhelix
rg -n "print_boot_reason|do_axera_boot|axera_dm_verity|ar_antirollback_check|ft_system_setup" \
  boot/uboot/u-boot-2026.01/arch/arm/mach-axera/axhelix boot/uboot/u-boot-2026.01/cmd/axera/boot
rg -n "spinand_check_ecc_status|eccinfo\.get_status|STATUS_ECC_MASK" \
  kernel/linux/linux-6.18.33/drivers/mtd/nand/spi
git -C boot/bl1 rev-parse HEAD
git -C boot/atf rev-parse HEAD
git -C boot/optee rev-parse HEAD
git -C boot/uboot rev-parse HEAD
git -C kernel/linux rev-parse HEAD
```

这些命令用于定位候选代码路径与各组件实际 commit，不能替代对当前工程 `project.mak` 宏开关、串口日志与运行镜像的一致性核对。
