# 源码索引

路径相对使用者提供的 AXHELIX SDK 根目录 `<SDK>`。行号按编写时的源码记录，只用于辅助定位，可能随 SDK 更新变化；以函数、变量和真实调用点为准。`build/`、`third-party/`、`rootfs/` 等是独立仓库，各自核对版本和本地修改（例如 `git -C <SDK>/build status --short`）。

## 构建与打包（主机）

| 主题 | 文件 / 函数 / 检索点 |
| --- | --- |
| 工程参数 | `build/project.mak`：`p`/`project` → `PROJECT`，须在 `AX_PRJ_LIST` 中 |
| 公共配置、flavor 规范化 | `build/config.mak`：`ROOTFS_FLAVOR ?=`、`ROOTFS_FLAVORS`、`ROOTFS_DMVERITY` 约束（只允许 `X6_emmc` + `buildroot`）、`export ROOTFS_DMVERITY` |
| 工程开关 | `build/projects/X6_emmc/project.mak`：`ROOTFS_FLAVOR ?=`、`SUPPORT_OTA_AB`（按 `ROOTFS_FLAVOR`：`debian` 为 `FALSE`，否则 `TRUE`）、`AXERA_EMMC_ALTBOOT`、`AXERA_EMMC_GPT`、`SIGN_USE_RSA3072`、`ROOTFS_DMVERITY` |
| 分区布局 | `build/projects/X6_emmc/partition.mak`：`SUPPORT_OTA_AB=TRUE` 分支的 `FLASH_PARTITIONS`、`UDA_DISK_PARTITIONS`（Alt Boot 时去掉 `spl/spl_b`）；分区名定义 `build/projects/partition_tbl.mak` |
| 密钥默认路径 | `build/projects/common.mak`：`PRIV_KEY`、`PUB_KEY` 随 `SIGN_USE_RSA3072` 选择 |
| AXP 与 `ota_env.txt` | `build/projects/X6_emmc/Makefile` 的 `axp` 目标：`PARTITION`、`SPL_B_OFFSET`、SPL ≤ 256K 检查、`AXP_PATH`、`ROOTFS_FLAVOR`、`ROOTFS_IMG`、`VERSION` |
| rootfs 镜像选择、dm-verity | 同上 Makefile：`PAC_ROOTFS_IMG_PATH`、`CHECK_DMVERITY_IMAGE`、`veritysetup format`、`rootfs_sign.py`；`build/tools/rootfs_sparse.py` |
| fstab / filelist 选择 | 同上 Makefile：`fstab_otaab`、`rootfs_ota.filelist`（`fstab_debian_otaab`、`debian_rootfs_ota.filelist`、`SYSTEM_ROOTFS_OTA_UNITS` 属于不受支持的 Debian OTA 残留） |
| `swu` 目标 | `build/Makefile`：`swu:`，要求 `SUPPORT_OTA_AB=TRUE`，`CERT_KEY=$(PRIV_KEY)` 经环境传入 |
| SWU 生成入口 | `build/tools/ota/swu_make.sh`：`initialize_paths`（读取 `ota_env.txt`、版本规则、单 flavor 检查）、`initialize_image_paths`（`IMAGE_MAP`）、`generate_suw_image`（`OLD_AXP`、dm-verity 校验、`RESUME`/`SYNC`、生成 `config` 与包内 `ota.sh`） |
| sw-description 模板 | `build/tools/ota/config/<PROJECT>/sw-description-source`、`custom_ota.sh` |
| 包内安装脚本（Lua） | `build/tools/ota/ota.sh`：`partition_check`、`normalize_partition_spec`、`preinst`、`postinst`、`postfailure` |
| 生成器 | `build/tools/ota/swugenerator/generator.py`（rdiff、压缩、readback、sha256）、`artifact.py`（`old_` 基线查找）、`swu_sign.py`（`openssl dgst -sha256 -sign`）、`swu_file.py`（cpio newc） |
| 辅助脚本 | `build/tools/ota/replace_ota_sw_des.py`、`find_param_val_unique.py`、`replace_file.py`（`@@VAR@@` 展开） |
| 遗留目录 | `build/tools/swupdate/`（`make_ota_pkg.sh`、`mkswu/`）：当前 Makefile 没有引用，不是现行打包入口 |
| 版本号 | `build/version.mak`：`SDK_VERSION`；`build/version_code.mak` + `tools/version_code.py`：编码为 `*_SW_VERSION`（防回滚） |
| 硬件版本文件 | `build/projects/X6_emmc/rootfs/etc/hwrevision`；经 `rootfs.filelist` 安装 |
| 防回滚开关与门禁 | `build/config.mak`：`SUPPORT_ANTIROLLBACK`（要求 `SUPPORT_OPTEE=TRUE`）；`projects/X6_emmc/project.mak`；`projects/X6_emmc/Makefile` `rootfs_image`（保留或删除 `S32antirollback`）；`projects/common.mak` `write_rootfs_version`（`/etc/version.mk`）；`projects/X6_emmc/rootfs/etc/init.d/S32antirollback` |

## SWUpdate 与设备脚本（third-party/swupdate）

| 主题 | 文件 / 函数 / 检索点 |
| --- | --- |
| 编译与安装 | `third-party/swupdate/Makefile`：依赖编译顺序、`HAVE_LIBMTD=n`、安装到 `msp/out/<arch>_<libc>/third-party/`、`openssl rsa -RSAPublicKey_in ... -pubout` 生成 `public.pem` |
| SWUpdate 配置 | `third-party/swupdate/configs/ax8860_defconfig`（以它为准；`README.md` 中“禁用 Lua/webserver”的描述与 defconfig 不符） |
| 编入条件 | `third-party/Makefile`：仅 `SUPPORT_OTA_AB=TRUE` 时加入 swupdate |
| 运行配置 | `third-party/swupdate/package/swupdate.cfg` |
| 升级入口 | `third-party/swupdate/package/tools/ota_update.sh`、`ota_update.conf` |
| 公共库 | `third-party/swupdate/package/tools/ota_utils.lua`：`run_command`、BCB/ABC 封装、`get_current_slot`、`romcode_slot`、`set_romcode_boot_info` |
| 启动检查 | `third-party/swupdate/package/tools/ota_check.lua`：`ota_check`、`axera_AB_sync`、`axera_AB_copy`、`axera_function_test` |
| 默认自检 | `third-party/swupdate/package/tools/axera_test.lua`、`custom_test.sh` |
| 分区复制 | `third-party/swupdate/package/tools/copy_part.sh`：`copy_image`、`copy_spl_slot`、`copy_ubi`、`copy_nand_raw`；`verity_image_size.lua`；`clear_ext4_flags.lua` |
| 布局导出 | `third-party/swupdate/package/tools/get_part.sh` |
| Lua handler | `third-party/swupdate/package/swupdate_handlers.lua`：`raw_fs`、`erase`、`blacklist`、`whitelist` |
| 擦除工具 | `third-party/swupdate/package/ota_erash` |
| C raw handler（force_ro） | `third-party/swupdate/src/swupdate-2026.05.1/handlers/raw_handler.c` |
| 硬件兼容、版本检查 | 同一源码目录 `core/hw-compatibility.c`（`get_hw_revision`、`check_hw_compatibility`）、`core/util.c`（`hwid_match`，`#RE:` 前缀）、`core/parser.c`（`no_downgrading`）、`core/stream_interface.c`（调用顺序） |
| Web 接口 | 同一源码目录 `mongoose/mongoose_interface.c`：`/upload`、`/restart`（`ipc_postupdate`）；`core/installer.c` `postupdate`；`core/pctl.c` `__run_cmd`（空命令直接返回） |
| 防回滚工具 | `msp/sample/rollback/`：`sample_rollback.c`（`antirollback_data_update` 即 `-b`，`ota_version_update` 即 `-u`）、`README.zh.md` |
| init 脚本 | `third-party/swupdate/package/init/`：`S00ota_link`、`S20abc`、`S79ota_check`、`ota_mount` |
| 设备链接 | `third-party/swupdate/package/scripts/`：`mmc-by-name.sh`、`mmc-boot-by-name.sh`、`mtd-by-name.sh`、`nandchar-by-name.sh` |
| abc / bcb | `third-party/swupdate/src/bootloader_message_tool/`：`abc_tool.c`、`bcb_tool.c`、`board_abc.c`、`bootloader_message.c/.h` |

## X6 部署差异

| 主题 | 文件 |
| --- | --- |
| Buildroot 启动顺序 | `build/projects/X6_emmc/rootfs/etc/init.d/rcS`（先 `ota_mount`，再按 `S??*`） |
| Buildroot fstab | `build/projects/X6_emmc/rootfs/etc/fstab_otaab`；dm-verity 时取 `rootfs_dmverity/etc/` |
| Debian OTA 残留（不受支持） | `build/projects/X6_emmc/rootfs_debian_ota/`、`debian_rootfs_ota.filelist`：Debian rootfs 不支持 OTA A/B，这些文件仅用于识别误用，不作为部署依据 |

## 启动侧（只定位，复杂启动问题转启动类技能）

| 主题 | 文件 / 函数 |
| --- | --- |
| SPL 选槽 | `boot/bl1/spl/spl_main.c`：`get_romcode_boot_slot`、`android_ab_manage`、`setup_uboot_boot_slot` |
| A/B 选择与 tries | `boot/bl1/common/android_ab.c`：`ab_select`（未 successful 的选中槽 tries 递减） |
| RomCode 槽一致性、首次切槽软复位 | `boot/bl1/common/android_ab_manage.c`：`verify_bootslot`（依赖 `reserved1[0]` 首次切槽标志） |
| U-Boot 取槽 | `boot/uboot/u-boot-2026.01/arch/arm/mach-axera/axhelix/axhelix.c`：`get_boot_slot_from_spl`；`cmd/axera/boot/axera_boot.c`：kernel/dtb 选槽、`fix_hwinfo_bootslot_by_splslot` |
| 内核槽位导出 | `kernel/linux/linux-6.18.33/drivers/soc/axera/ax_hwinfo/ax_hwinfo.c`：`get_bootslot`、`boot_slot_proc_show`、`romcode_boot_info` sysfs |
| 防回滚各级检查 | SPL：`boot/bl1/spl/spl_main.c`、`boot/bl1/core/atf/atf.c`、`ax_ar_metadata.c`；ATF：`boot/atf/.../plat/axera/axhelix/bl31_plat_setup.c`；OP-TEE PTA：`boot/optee/optee_os-4.6.0/core/pta/ax_rollback.c`；U-Boot：`arch/arm/mach-axera/axhelix/rollback.c`；kernel：`drivers/soc/axera/rollback/rollback.c` |
| 整片擦除 | U-Boot `cmd/axera/download/fdl_engine.c` `cmd_erase`（flag=1）→ `cmd/axera/update/axera_update.c` `eraseall`（boot1、boot2、user 区） |
| U-Boot TFTP 升级（范围外） | `boot/uboot/u-boot-2026.01/cmd/axera/tftp_update/axera_ota.c`：`do_axera_ota` |

## 文档

`docs/external/source/zh-CN/media_docs/module_guides/sdk_usage/sdk_usage_ota_ab.md`（英文版在 `en-US` 下同名路径）。它是面向用户的操作指南；与源码冲突时以源码为准，已知差异见 [diagnosis.md](diagnosis.md#文档与代码的已知差异)。

## 验证边界

本索引只用于定位。技能检查或脚本通过，不代表目标版本在实板上完成了双向升级、首次启动验证、失败回退和同步恢复。
