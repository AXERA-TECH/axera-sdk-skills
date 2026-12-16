# AX637 ONLY_NAND 使能 OP-TEE

## 范围

基线和证据等级见 [平台入口](../../platforms/ax637.md)。用户确认方案，agent 未执行构建或板端测试。普通 HSM/Cipher 调用无需 OP-TEE；启用 OP-TEE 也不要求烧写 Secure Boot eFuse。

## 配置及交付

在 `build/platforms/axera/ax637_demo_only_nand/config.mk` 设置：

```make
SUPPORT_ATF          := TRUE
SUPPORT_OPTEE        := TRUE
```

- ATF 构建启用 opteed；Linux 的 `kernel/linux/Makefile` 根据开关合入 AXERA_ATF_SUPPORT 和 m57_add_optee.config（TEE/OPTEE/HW_RANDOM）。DTS 同步启用 PSCI 和 OP-TEE 节点。
- 当前 partitions_without_ab.json 已预留 atf（512 KB）和 optee（768 KB）；关闭功能时生成的派生分区表可能移除它们。重新生成并核对最终分区表，部署配套 ATF/OP-TEE、SBL/U-Boot、kernel/DTB 和 rootfs，避免只替换单个镜像。
- 当前 OPTEE_IMG_LOAD_ADDR=0x104000000；U-Boot 为 TEE 预留 16 MB、共享区 4 MB，并预留 ATF。修改内存布局需一并检查这些预留。
- rootfs 需匹配的 OP-TEE client、tee-supplicant 和 TA（/lib/optee_armtz）。`build/scripts/package_rootfs.sh` 根据 SUPPORT_OPTEE 处理服务，不能仅打开内核开关。

沿用目标 SDK 的构建环境，在 SDK 根目录依次执行：

```bash
make -C build PLAT=ax637_demo_only_nand all
make -C build PLAT=ax637_demo_only_nand install
make -C build PLAT=ax637_demo_only_nand axp
```

构建完成后核对生成的配置、分区表及包内镜像。板端检查 ATF/OP-TEE 启动日志、/dev/tee*、tee-supplicant，并运行 sample_optee_hello_world；这些是待执行验证，不能写成已通过。

## 源码定位

- `build/platforms/axera/ax637_demo_only_nand/config.mk`、`partitions_without_ab.json`。
- `boot/atf/Makefile`、`kernel/linux/Makefile`、`kernel/linux/linux-6.1.83/arch/arm64/configs/m57_add_optee.config`。
- `boot/uboot/u-boot-2022.10/arch/arm/mach-axera/m57/common.c` 的 ATF/TEE 内存预留。
- `rootfs/buildroot-2024.02.2/configs/m57_defconfig`、`build/scripts/package_rootfs.sh`；目标源码路径变更时按配置符号定位。
