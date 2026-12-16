# AX637 HSM 加载与 Linux Cipher

## 来源和适用范围

基线：AX637 SDK V2.16.0（目录 `Axera_AX637_SDK_V2.16.0_20261013230251`）。用户分析及实测反馈确认下表；agent 本次仅核对源码，未执行板端测试。以下路径相对于目标 AX637 SDK 根目录。

## ONLY_NAND 与 ONLY_EMMC 的区别

| 平台 | 默认 HSM 固件存放方式 | 用户确认的 Linux 使用方案 |
| --- | --- | --- |
| ax637_demo_only_nand | SBL 打包时将 HSM 固件嵌入 sbl_signed.img | 无需新增 hsm 分区，Linux HSM/Cipher 功能正常 |
| ax637_demo_only_emmc | 普通 EMMC/mmc 分支不将固件嵌入 SBL | 需在分区表补充 hsm 并确保固件打包、烧录位置与头部偏移一致 |

NAND：`SBL_FLASH=W25N04LW`，flash_type=nand；`build/scripts/imgsign/sbl_sign.py` 生成 0x40000（256 KB）镜像，将 firmware 写入偏移 0x20000。当前非 AB 分区表的 sbl 为 512 KB，固件就在 sbl 分区内部。`SUPPORT_HSM_FW_LOAD=1` 后，SBL 按头部 fw_flash_offset/fw_size 读取加载，不需要查独立 hsm 分区。

普通 EMMC：`SBL_FLASH=EMMC`，flash_type=mmc；当前非 AB fw_flash_offset=0x20000，脚本只填偏移，不将 firmware 拷入 SBL。默认 sbl 为 128 KB、后接 spl；因此应在 sbl 后、spl 前补 hsm（例如 128 KB），保持位置和头部偏移一致，并将 eip130_fw.bin 对应固件打包到该分区。当前 axp_make.sh 已设置 HSM_PATH，但仅生成文件不代表正确烧录。修改会移动后续分区，需重新生成并部署配套分区表和镜像。以上非 AB 位置不自动推广到 AB。`mmc_boot` 是另外的内嵌分支，不能与普通 mmc 混同。

## U-Boot 后备加载

U-Boot `drivers/soc/axera/cipher/eip130_drv.c:ax_cipher_probe()` 先检查 FIRMWARE_ACCEPTED，已就绪直接复用；普通 U-Boot（非 SPL）未就绪时通过 Eip130Init 加载自身 eip130_fw.h 中的固件。启动 common.c 的 AX_CIPHER 初始化还按 OP-TEE 配置/异常级配置 TRNG。

因此，U-Boot 可用只能证明当时固件已就绪，不能单凭它证明 SBL 已加载成功；也不能据 U-Boot 后备逻辑抹去用户确认的 ONLY_EMMC 分区集成要求。判断 Linux 可用需检查完整启动路径和设备实测。

## Linux 接口和配置

当前 ax637-tiny_defconfig 已启用 CONFIG_CRYPTO_DEV_AXERA、CONFIG_AX_CIPHER_CRYPTO、CONFIG_AX_CIPHER_MISC；平台 DTS 的 cipher 为 okay，依赖默认启用的 CONFIG_M57_SAFETY_GLOBAL_CTRL。AX_CIPHER 用户态经 /dev/ax_cipher，kernel Crypto API 是另一入口。

无 CONFIG_OPTEE 时，当前 AX637 ax_cipher_device.c 在 probe、ce_init 和 enable_irq 后调用 cipher_trng_init，经 Mailbox 4 配置 TRNG；失败仅记录日志，不阻止 probe。该行为不同于先前 M57 源码基线，不能跨平台套用。CONFIG_TEE 决定选择 secure/non-secure IRQ。

普通 Linux Cipher 不要求打开 SECURE_BOOT、ENABLE_CIPHER 或 ATF/OP-TEE；ENABLE_CIPHER 在平台配置中用于启动镜像加密打包。最终验证 /dev/ax_cipher、firmware/trng 错误日志和 msp/sample/cipher 的 sample_cipher。设备节点存在不证明所有算法和随机数测试通过。

## 源码证据

- `build/platforms/axera/ax637_demo_only_nand/config.mk`、`ax637_demo_only_emmc/config.mk` 及各自 `partitions_without_ab.json`。
- `SafetyIsland/board/include/sbl/sbl_demo.h`、`SafetyIsland/sbl/build/sbl/Makefile` 的 -fw 参数。
- `build/scripts/imgsign/sbl_sign.py` 的 nand/mmc/mmc_boot 分支；`build/scripts/axp_make.sh`。
- `SafetyIsland/sbl/boot/boot.c:hsm_fw_init`。
- `boot/uboot/u-boot-2022.10/drivers/soc/axera/cipher/eip130_drv.c`、`arch/arm/mach-axera/m57/common.c`。
- `kernel/linux/linux-6.1.83/drivers/crypto/axera/ax_cipher_device.c`、`eip130_drv.c`；`arch/arm64/configs/ax637-tiny_defconfig`。
