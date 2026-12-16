# 源码索引

## 适用工程与事实来源

目标工程为 `AX8860_emmc` 和 `X6_emmc`。所有技术行为以使用者提供的 AXHELIX SDK 当前源码为准。

文档描述的源码布局包括 Linux `linux-6.18.33`、U-Boot `u-boot-2026.01` 和 ATF `arm-trusted-firmware-lts-v2.8.36`。SDK 根目录由使用者指定，以下路径均相对此根目录。组件版本、函数和镜像布局可能随 SDK 更新变化；索引仅用于定位，执行时重新跟踪当前配置、调用和打包链路。

## 关键事实定位（相对 AXHELIX 根）

| 主题 | 文件/函数/检索点 |
| --- | --- |
| 工程参数 | `build/project.mak`：`p`/`project` → `PROJECT` |
| 输出/密钥路径 | `build/projects/common.mak:20`、`:50` |
| 工具链 | `build/cross_arm64_glibc.mak:1` |
| 工程配置 | `build/projects/AX8860_emmc/project.mak`、`build/projects/X6_emmc/project.mak` |
| eMMC 分区与打包 | 两个目标工程的 `partition.mak` 和 Makefile；`AXERA_EMMC_ALTBOOT`、`AXERA_EMMC_GPT`、`PAC_ROOTFS_IMG_PATH`、`SYSTEM_ROOTFS_SPARSE_IMG` |
| dm-verity约束 | `build/config.mak:137`–`:154` |
| 实际包映射 | `build/projects/package.mak:1`；目标Makefile中的覆盖与`get_axp_parms` |
| SPL对象列表 | `boot/bl1/spl/spl_main.c:71`：`images_to_load` |
| SPL签名/加密 | `boot/bl1/spl/Makefile:240`、`:352`、`:398` |
| BL1验签开关 | `boot/bl1/core/boot/boot.c:380`：`verify_img_data` |
| BL1公钥/PKH | `boot/bl1/driver/secure/secure.c:113`、`:174`：`public_key_efuse_verify`/`public_key_verify` |
| eFuse布局 | `boot/bl1/driver/include/secure.h:5`；`msp/sample/efuse_secure/efuse_secure_tool.c` 的块和bit宏 |
| HUK/FEK消费 | `boot/bl1/driver/secure/eip130_drv.c:991`：`get_fek_asset`；`secure.c:249`：`cipher_create_fek_asset` |
| FDL1后级验签 | `boot/bl1/core/fdl/fdl_engine.c:120`、`:183` |
| U-Boot生成配置 | `boot/uboot/Makefile.common:48`；`u-boot-2026.01/configs/axera_config_maps.txt`；`cmd/axera/Kconfig:47` |
| U-Boot签名与复用 | `boot/uboot/Makefile.common:73`、`:180`、`:203`；`boot/uboot/Makefile` |
| U-Boot公钥与RSA | `boot/uboot/u-boot-2026.01/cmd/axera/secureboot/secureboot.c:115`、`:246` |
| U-Boot加密Asset | 上述`secureboot.c:327`：`cipher_fdl_fek_prepare` |
| Kernel/DTB消费 | `boot/uboot/u-boot-2026.01/cmd/axera/boot/axera_boot.c:543`、`:1013`、`:1018` |
| 生产端容器 | `build/tools/imgsign/img_sign.py:174`：ctypes头；`:310`：`do_img`；`:529`：RSA签名 |
| AES格式和范围 | `build/tools/imgsign/img_aes.py:51`：`get_aes_key`；`:57`：`do_aes_encrypt` |
| Kernel/DTB生产 | `kernel/linux/Makefile:125`、`:134`、DTB与Kernel签名目标 |
| 设备工具行为 | `msp/sample/efuse_secure/efuse_secure_tool.c:23`、`:250`、`:319`；`msp/sample/efuse/sample_efuse.c:70` |

行号用于辅助定位，可能随 SDK 更新变化；以函数、变量和真实调用点为准。技能不附带私钥、AES/FEK、HUK 或 EFEK 等密钥材料。

## 验证边界

本技能提供操作流程和源码核对依据，不作为特定板卡或 SDK 版本的安全认证。技能格式、文档链接或镜像头检查通过，不代表完整安全启动链已经验证。实际部署仍需针对目标版本和板卡完成正常启动、篡改拒绝、硬件信任根和恢复路径的实板验收。
