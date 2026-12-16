# AXHELIX 启动匿名案例

以下案例仅提炼可公开复用的技术特征与判断边界。案例标签不是工单号，不能替代当前设备的原始日志、工程宏配置、构建 commit 和 A/B 对照证据。

## 使用规则

- 必须同时匹配工程形态/启动介质、版本与宏配置关系、首个异常和复现条件后，才可将案例列为高可信候选方向。
- 历史案例不代表当前板卡具有相同根因；若当前环境缺少对应开关或特征，必须显式排除。
- 必须核对各阶段镜像（`spl`、`atf`、`optee`、`uboot`、`kernel`、`rootfs`）是否来自同一次构建。

## AXHELIX-BOOT-CASE-A：开启启动优化或 Secure Debug 后的串口静默

- **现象**：板上电后串口无 BL1/ATF/OP-TEE/U-Boot 或 Linux 早期输出，或仅在错误时打印寥寥数行；同一套固件未开启优化/安全调试时打印正常。
- **代码机制**：
  1. `AX_BOOT_OPTIMIZATION_SUPPORT=TRUE` 使 `boot/bl1/common/include/printf.h` 定义 `DEBUG 0`，屏蔽 `info`/`debug`/`printf`，仅保留 `err`/`warn`。
  2. `SUPPORT_SECURE_DEBUG=TRUE` 时，`boot/bl1/driver/secure/secure_debug.c` 在 `serial_initf` 之前应用静态调试策略；若 eFuse（`CPFD_SYS_BOND_OPT0`）或静态/动态策略未放行 `AX_SD_PORT_UART0`，BL1、ATF（`axera_console_enabled()`）、OP-TEE（`plat_console_init()`）与 U-Boot（`ft_system_setup()` 删除 `stdout-path` 并追加 `console=ttynull`）会逐级关闭 UART0 输出。
  3. 若启用 `DDR_DIAGS_EN`，`axhelix_ddr.c` 会将波特率从 `115200` 切至 `2000000`，终端未同步切换会表现为乱码或无有效字符。
- **验证**：核对 `build/projects/<PROJECT>/project.mak` 中 `AX_BOOT_OPTIMIZATION_SUPPORT`、`SUPPORT_SECURE_DEBUG`、eFuse `BOND_OPT0` 状态与串口波特率；使用不开启上述选项的对照固件或检查 UART2/USB/网络/PCIe 状态确认系统是否实际已跑起。

## AXHELIX-BOOT-CASE-B：混刷 SPL / ATF / U-Boot 导致 IRAM ABI 或启动异常

- **现象**：仅单独替换 SPL、ATF BL31 或 U-Boot 后启动卡死或触发 panic（例如 ATF 打印 `anti-rollback: bad iram magic/abi_size/status/flags`，或 U-Boot 出现 `bootinfo`/`ota_ab_info`/`ar_get_iram_versions` 报错），刷回成套镜像即恢复。
- **机制候选**：SPL、ATF BL31、OP-TEE、U-Boot 通过 `IRAM_BASE + 0x22C00` 处的 `struct iram_misc_info`（含 `bootinfo`、`ddrinfo`、`ota_ab_info`、`ax_ar_iram_info`、`debugpolicy`）跨阶段传递参数。跨版本混刷会导致结构体字段偏移、枚举宽度或 `AX_AR_IRAM_INFO_ABI_VERSION`（当前为 `4`，`size=288`）不一致。
- **验证**：核对 `boot/bl1`、`boot/atf`、`boot/optee`、`boot/uboot` 实际打包 commit 与 `kernel/osdrv/ext_drv/include/ax_iram_misc_info.h`、`ax_ar_iram_abi.h` 布局差异，并用同一套构建产物做 A/B 验证。若成套同版本镜像仍复现，应推翻 ABI 混刷方向。

## AXHELIX-BOOT-CASE-C：PCIe Boot (card / pcie_nor) 卡在 DDR 后握手或超时复位

- **现象**：PCIe 形态设备在 SPL 打印 `PCIe: DDR init done, notify host` 后无后续动作，或打印 `PCIe: wait boot_flag timeout` 后触发 WDT 复位，但本地并未调用存储加载。
- **代码边界**：根据 `boot/bl1/driver/pcie/pcie-boot.c`，当 `plan.img_from_host` 为真（如 `FLASH_TYPE_PCIE_NOR` 或卡模式）时，SPL 在 DDR 初始化后将 `priv_pcie_mem_info->pcie_boot_i.status`（位于 `CPFD_SYS_IRAM_BASE + 0x23000`）置为 `DDR_INIT_DONE`，随后通过 `pcie_boot_wait_flag(PCIE_BOOT_FLAG_READY, ...)` 阻塞等待 Host RC 通过 DMA 传输镜像并置位 `boot_flag`。此时并不经过 `spl_load_images()`。
- **验证**：区分工程目录是否为 PCIe Boot 模式（如 `build/projects/AX8860_card` 或 `FLASH_TYPE=pcie_nor`），核对 Host RC 侧固件加载日志、BAR0/BAR1/BAR4 iATU 映射及 IRAM `pcie_boot_info.status` / `boot_flag` 实时值；不可把 Host 侧 DMA/握手超时直接判为 EP 端 Flash 损坏。

## AXHELIX-BOOT-CASE-D：OTA A/B 槽位不一致触发 255 次重启保护停机

- **现象**：启用 `SUPPORT_OTA_AB` 的设备反复快速软件重启后彻底停机，串口最后输出 `Misaligned slot choice between Main and romcode`、`Loop slot%d to limit 255` 及 `android_ab_manage failed: -16, WDT disabled, halt`。
- **代码边界**：`boot/bl1/common/android_ab_manage.c` 在 `spl_load_images()` 阶段比对 `ROM_BOOT_SLOT`（`TOP_CHIPMODE_GLB_BACKUP0` bit 0）与 `misc` 分区 BCB 计算出的 `slot`；若两者不一致且两个槽位状态无法在尝试次数内收敛，SPL 会通过 `CPU_SYS_DUMMY_SW2_REG` 累加重启计数并在达到 `CONFIG_AB_MANAGE_LOOP_LIMIT`（255）时主动关闭 WDT 停机，防止无限重启。
- **验证**：记录首次出现 `Misaligned slot choice` 前后的 `romcode_slot`、`boot_slot`、`remaining_tries`、最后一次 OTA 升级或 `S99checkboot` 执行记录，以及 `misc`/`metadata` 分区原始读写校验。

## AXHELIX-BOOT-CASE-E：存储加载失败、dm-verity 拦截与 Linux 6.18.33 SPI NAND ECC 异常

- **现象 1（SPL/U-Boot 加载与校验）**：eMMC / SPI NAND / SPI NOR / NVMe SSD 启动时出现 `flash:<name> init failed`、`%s image load failed`、`%s image verification failed`、`kernel image read failed` 或 `dm-verity: rootfs verification failed`。
- **现象 2（Linux SPI NAND ECC）**：进入 `kernel/linux/linux-6.18.33` 挂载 rootfs 时出现 `spinand_check_ecc_status: status = 0x30 (err = -22)`（`-EBADMSG`）与页读错误。
- **代码边界**：
  - `spl_load_image()` 依次经过介质读、头 magic/checksum 校验、GZIPD 解压、签名/AES 解密与数据校验；`axera_dm_verity()` 会依次核对 eMMC ext4 superblock、verity header、RSA-2048/3072 签名与 `blkdevparts`/GPT 分区号一致性。任一步不匹配都会拦截启动，不代表存储硬件必然损坏。
  - Linux 6.18.33 `drivers/mtd/nand/spi/core.c` 中 `spinand_check_ecc_status()` 优先调用器件驱动 `eccinfo.get_status(spinand, status)`，缺少专用实现时才按通用 `STATUS_ECC_MASK`（`0x30`）判定。不同厂商（如 Winbond、GigaDevice、Macronix、Dosilicon 等）寄存器 bit 定义不同，不能脱离 NAND 料号与对应驱动解释 `0x30`。
- **验证**：区分加载层（`init` vs `read` vs `verify`/`dm-verity`）；获取镜像 SHA256、分区表/GPT 与镜像头一致性检查；对 SPI NAND 补充具体器件 ID/料号、对应 `drivers/mtd/nand/spi/*.c` 实现、异常块 data/OOB 及降频/只读单变量 A/B 结果。
