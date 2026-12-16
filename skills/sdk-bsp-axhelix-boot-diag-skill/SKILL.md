---
name: sdk-bsp-axhelix-boot-diag-skill
description: 面向AXHELIX（AX8860/X6） SDK/BSP 的系统启动诊断 skill。根据 ROM/BL1(SPL)、LPDDR5 初始化、PCIe Boot(EP/Card)、存储镜像加载(eMMC/SPI NAND/SPI NOR/NVMe SSD)、ATF BL31、OP-TEE BL32、U-Boot、Linux 启动日志与源码证据判断启动故障；证据不足时标为待验证并给出下一步取证建议。适用于启动卡死、串口无日志/Secure Debug 屏蔽、镜像加载与验签失败、OTA A/B 槽位回退停机、Anti-Rollback/IRAM ABI 异常、dm-verity/bootargs/DTB 问题和启动后立即复位，不用于无启动链路依据的泛化硬件猜测。
---

# AXHELIX 系统启动诊断

当前 AXHELIX 工作区基线为：`boot/bl1`、`boot/atf/arm-trusted-firmware-lts-v2.8.36`（`plat/axera/axhelix`）、`boot/optee/optee_os-4.6.0`、`boot/uboot/u-boot-2026.01`、`kernel/linux/linux-6.18.33` 与 `kernel/osdrv/ext_drv/include`。涉及驱动、接口或启动行为时，只引用工作区实际存在的文件、宏与符号。

全程用中文回答；命令、路径、宏名、日志原文和代码标识符保持原样。目标是把问题定位到“已由证据确认的结论”“高可信但待验证的方向”或“无法判断”，不为缺少证据的启动失败强行指定根因。

## 适用边界

- 只针对本仓库可见的 AXHELIX 启动链路、工程目录配置（`build/projects/AX8860_*`）和用户提供的实际镜像/日志。
- 不把历史案例标签、最后一行日志或“偶发”描述直接当作根因。
- 诊断阶段只读分析并给出低风险验证步骤，保持 `boot/`、`kernel/` 源码与镜像不变。
- 若问题明确属于 LPDDR5 training、DDRMC/DDRPHY 参数或内存稳定性，引导用户改用 `sdk-bsp-ddr-diag-skill`，不在本 skill 中重复展开 DDR 寄存器调优。

## 证据规则

每条结论至少绑定一种可核验证据：日志原文及时间顺序、工作区当前源码文件/行号、工程宏开关（`project.mak`/构建参数）、镜像构建版本或可复现 A/B 结果。缺少证据时标为“待验证”，不补写未核实的修复版本、寄存器位定义或硬件结论。

优先定位**首个异常**，再解释后续级联失败、A/B 回退或 watchdog 复位。启动阶段必须区分：ROM/BL1-SPL（`init_sequence_f` / 时钟与 PLL）、SPL-DDR（LPDDR5）、PCIe Boot（EP/RC 握手）、存储初始化与镜像加载、ATF BL31、OP-TEE BL32、U-Boot BL33（`axera_boot` / `dm-verity`）、Linux 6.18.33 与 Userspace（`rcS` / `S32antirollback` / `S90secure-debug`）。

## 诊断流程

1. **闭合输入**：确认板型与工程目录（如 `build/projects/AX8860_emmc`、`AX8860_nand`、`AX8860_nor`、`AX8860_ssd`、`AX8860_ssd_m2`、`AX8860_card`、`AX8860_SLT`、`AX8860_haps`）、AXHELIX 具体型号/revision、启动介质与 PCIe 启动形态、SDK 版本与安全配置（`AX_BOOT_OPTIMIZATION_SUPPORT`、`SUPPORT_OPTEE`、`SUPPORT_ANTIROLLBACK`、`SUPPORT_SECURE_DEBUG`、`SUPPORT_OTA_AB`）、串口参数及冷启动/复位对照；收集首个异常前后至少 20~50 行原始日志。
2. **确定最后成功阶段**：用日志锚点判断是否到达 `init_sequence_f`、`[0x...]` 槽位打印、`spl version`、`flash_type = ...` / `The system boot from ...`、`axhelix_ddr_init completed!`、`PCIe: DDR init done`、`atf` / `optee` / `uboot` 加载与验签、ATF `axhelix bl31_setup`、OP-TEE 启动、U-Boot `boot_reason` / `enter do_axera_boot` / `booti`、Linux early console 或 userspace `init.d` 脚本。
3. **匹配已知代码行为**：按 [code-map.md](references/code-map.md) 的入口核对工作区源码，确认实际触发路径与编译宏分支。
4. **检索案例**：按芯片工程、启动介质、首个异常和复现条件匹配 [known-cases.md](references/known-cases.md)；仅在条件与关键证据同时命中时作为高可信候选。
5. **输出结论**：按 [response-template.md](references/response-template.md) 输出“结论等级、故障阶段、结论、依据、机制、客户可验证、边界、下一步”。若关键输入缺失，一次只追问最影响判断的一项。

每轮诊断都要完成闭环：明确最后成功阶段，指出首个异常，给出一条单变量、低风险的验证动作，并说明什么结果会推翻当前判断。

## AXHELIX 当前代码高信号规则

- **无日志或串口静默不能直接判为未执行**：
  - `boot/bl1/common/include/printf.h` 在开启 `AX_BOOT_OPTIMIZATION_SUPPORT` 时将 `DEBUG` 设为 `0`，使 `debug`/`info`/`printf` 编译为 `NOOP`（仅保留 `err`/`warn`）。
  - 开启 `SUPPORT_SECURE_DEBUG` 时，`boot/bl1/driver/secure/secure_debug.c` 在 `serial_initf` 之前执行 `secure_debug_apply_static()`，若 eFuse（`CPFD_SYS_BOND_OPT0`）或静态/动态策略禁用 UART0，SPL、ATF（`axera_console_enabled()`）、OP-TEE（`plat_console_init()`）与 U-Boot（`ft_system_setup()` 注入 `console=ttynull` 并禁用 UART0 DTB 节点）会逐级抑制串口输出。
- **SPL 早期初始化与时钟切换**：`boot/bl1/spl/spl_main.c` 的 `main()` 按 `init_sequence_f[]` 执行 `wdt_init`（WDT0 24 MHz，10 s 超时）、`chip_init`（`soc_refclk_init` 与 `chip_freq_config`）、`pinmux_init`、`serial_initf`（同时使能 `UART0_BASE` 与 OP-TEE 调试串口 `UART2_BASE`）和 `boot_mode_init`；任一步失败会打印 `init_sequence_f[%d] ret fail` 并死循环等待 WDT 复位。
- **LPDDR5 初始化与诊断波特率切换**：`spl_dram_init()` 调用 `boot/bl1/driver/ddr/axhelix_ddr/axhelix_ddr.c` 中的 `ddr_init()`；失败打印 `ddr init fail` 并死循环。PHY training firmware 轮询位于 `aks_ddrphy_setup_user_wait_firmware_done.c`（失败输出 `FIRMWARE EXCUTE FAILED!` 或 `polling timeout`）。若启用 `DDR_DIAGS_EN`，UART 波特率会从 `115200` 切换至 `2000000` 并关闭 WDT，切勿误判为乱码死机。
- **PCIe Boot 与本地启动分支**：`boot/bl1/driver/pcie/pcie-boot.c` 在 DDR 前运行 `pcie_boot_early_init()`，DDR 后运行 `pcie_boot_post_ddr()` 写入 `DDR_INIT_DONE` 到 `priv_pcie_mem_info->pcie_boot_i.status`（`CPFD_SYS_IRAM_BASE + 0x23000`）。仅当 `plan.img_from_host` 为真（如 `FLASH_TYPE_PCIE_NOR`）时等待 Host 写 `boot_flag = PCIE_BOOT_FLAG_READY`，超时或校验失败打印 `pcie_boot_post_ddr failed, loop till wdt reboot`；本地介质工程则回退 `PCIE_BOOT_CONTINUE_LOCAL` 继续 Flash 启动。
- **存储初始化与镜像加载分层**：`spl_load_images()` 按 `images_to_load[]` 顺序加载 `atf`、可选 `optee`、`uboot`、可选 `ramdisk`；`flash:<name> init failed`、`partation reinitial fail`、`load img_header failed`、`%s image verification failed` 和 `%s image load failed` 对应不同环节，不能合并为“存储坏”。启用 `SUPPPORT_GZIPD` 时还涉及 `gzipd` 解压流水线错误。
- **OTA A/B 槽位一致性与死循环保护**：`boot/bl1/common/android_ab_manage.c` 比对 `TOP_CHIPMODE_GLB_BACKUP0` 中的 `ROM_BOOT_SLOT` 与 `misc` 分区 BCB 选槽结果，不一致时会触发 `chip_rst_sw()` 切槽重启，并在 `CPU_SYS_DUMMY_SW2_REG` 累加次数；达到 `CONFIG_AB_MANAGE_LOOP_LIMIT`（255）会关闭 WDT（`wdt_enable(0)`）并打印 `android_ab_manage failed: %d, WDT disabled, halt`。
- **IRAM 共享 ABI 与 Anti-Rollback 四级链路**：`kernel/osdrv/ext_drv/include/ax_iram_misc_info.h` 与 `ax_ar_iram_abi.h` 定义了位于 `IRAM_BASE + 0x22C00` 的 `iram_misc_info` 及 `ax_ar_iram_info`（magic `0x41584952`，ABI v4，288 字节）。混刷不同版本的 SPL/ATF/OP-TEE/U-Boot 会导致 ATF BL31（`bl31_plat_setup.c`）触发 `anti-rollback: bad iram ...` panic，或 U-Boot `ar_get_iram_versions()` / `bootinfo` / `ota_ab_info` 解析错误。开启 `SUPPORT_ANTIROLLBACK` 时，SPL、ATF、U-Boot（`rollback.c`）及 rootfs（`S32antirollback`，失败执行 `halt -f`）均会独立拦截低版本或无效 metadata。
- **AXHELIX 跳转链与 U-Boot `axera_boot`**：AXHELIX 的 BL1 `boot_next_stage()` 设置 `BOOT_KERNEL_FAIL`（`TOP_CHIPMODE_GLB_BACKUP1`）后统一通过 `startup_atf()` 进入 ATF BL31，再由 BL31 引导可选 OP-TEE BL32 与 U-Boot BL33。U-Boot `axhelix.c` 在 `print_boot_reason()` 中打印并清除 `CPFD_SYS_GLB_24M_CSR_POR_OFFSET` 复位源（`wdt0/1/2`、`thm`、`swrst`、PCIe 复位及 `reset sub-reason`）；`do_axera_boot()` 负责从 eMMC/NVMe SSD/NOR/NAND 读取 `kernel`/`dtb`（或 `_b`）、验签解压、`axera_dm_verity()` 校验（eMMC ext4 + verity signature）及 `booti` 跳转。
- **Linux 6.18.33 SPI NAND ECC**：`kernel/linux/linux-6.18.33/drivers/mtd/nand/spi/core.c` 中 `spinand_check_ecc_status()` 优先调用器件专用 `eccinfo.get_status`，仅在缺失时退回通用 `STATUS_ECC_MASK`；日志出现 `status=0x30` 等原始状态字时，必须结合具体 SPI NAND 厂商驱动（如 `winbond.c`、`gigadevice.c`、`macronix.c`、`dosilicon.c` 等）解释，不能脱离器件型号固定下结论。

## 禁止瞎猜与升级条件

不要仅凭以下现象给出确定结论：无日志、`init_sequence_f` 失败、`ddr init fail`、`flash init failed`、`image load failed`、`anti-rollback` 失败、`dm-verity` 失败、黑屏、自动重启。至少补齐当前阶段、首个异常、工程配置/启动介质、镜像版本与一份稳定/失败对照。

若三轮低风险取证仍无法定界，输出证据清单与硬件/驱动交接建议，不继续扩展猜测。需要硬件或产线介入时，明确指出还缺少串口波特率、工程配置（`project.mak`）、`boot_reason` 寄存器值、上电/复位波形、存储原始读校验或完整镜像哈希中的哪几项；不要用“概率性”“偶现”替代复现率、触发条件和对照组。

## Eval 与发布门禁

- `evals/suite.yaml` 与 `evals/cases/` 覆盖串口静默（优化/Secure Debug）、PCIe Boot 握手、SPL/ATF/U-Boot IRAM ABI 混刷、OTA A/B 槽位死循环保护和 Linux 6.18.33 SPI NAND ECC 五类诊断边界；CI 驱动评测输出 `out/response.txt`，由 `assert.sh` 校验阶段定界与取证方向。
- `scripts/check_public_content.sh` 检查个人绝对路径、内部工单号、内部站点和客户标识；提交与发布前必须通过。
