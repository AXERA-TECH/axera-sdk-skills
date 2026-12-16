# M57 Security FAQ

## 快速检查清单

产品安全方案评审建议至少确认以下事项：

1. 固定目标平台、存储介质和发布版本，不用其他 demo 平台的默认值代替本平台结论。
2. 明确 OP-TEE、Secure Debug、Anti-Rollback、SELinux、eCryptfs 等功能的编译开关和运行时依赖。
3. 开发阶段先验证 TEE、HSM、Firewall、登录控制、安全存储和版本策略，再进入 eFuse 量产配置。
4. 将所有 eFuse write/lock视为不可逆操作；使用专用测试芯片完成读取、边界和失败路径验证。
5. 量产镜像关闭不需要的 U-Boot console、串口 shell、SSH、Telnet 和调试口，并验证关闭后的恢复/维护流程。
6. 密钥只通过 HSM、TEE 安全存储或经批准的 provisioning 流程处理；日志和命令回显不得包含明文 key、HUK、RTK、KeyBlob 或私钥。
7. 对 Anti-Rollback 和 Secure Debug metadata 做主/备、损坏、越界和重启测试；对 Firewall 动态 region 做越界、重叠、未授权访问和释放测试。

## 范围与配置

### Q1：本文覆盖哪些 M57 安全能力？

本文覆盖：

- OP-TEE 与 CA/TA；
- Secure Debug；
- SoC Firewall/Sema 与安全外设；
- U-Boot/Linux 登录面和 SELinux；
- TEE/HSM 安全存储、HSM/Cipher 和密钥管理；
- AI 模型保护、FDE、日志加密；
- eFuse 通用操作、下载接口永久关闭；
- Anti-Rollback 与安全生命周期。

本文不展开 Secure Boot、启动镜像签名/验签、启动链、固件解密和 dm-verity。OTA/Download 中与镜像签名或 FDL 验签有关的内容也应查阅独立 Secure Boot FAQ。

### Q2：这些安全功能在 M57 上是否默认全部开启？

不是。功能按平台独立配置，不能把某个 demo 的值概括成整个 M57 的默认值。例如当前 `demo_nor_nand` 配置启用 `SUPPORT_ATF`、`SUPPORT_OPTEE`，但 `SECURE_DEBUG`、`ENABLE_ANTIROLLBACK`、`ENABLE_SELINUX`、`SUPPORT_ECRYPTFS` 均为 `FALSE`；其他平台配置可能不同。

检查时至少核对：

```makefile
SUPPORT_ATF
SUPPORT_OPTEE
SECURE_DEBUG
ENABLE_ANTIROLLBACK
ENABLE_SELINUX
SUPPORT_ECRYPTFS
```

此外，编译开关不等于运行时策略已经生效。例如 Secure Debug 还受 eFuse gate、动态配置和安全寄存器共同约束；Anti-Rollback 的 upgrade version 检查还受 BondOpt1 bit 10 控制。

证据：`build/platforms/axera/demo_nor_nand/config.mk`。

## TEE 与可信应用

### Q3：M57 的 TEE 是什么，如何确认目标平台启用了它？

M57 Main 域使用 OP-TEE，将 Normal World 与 Secure World 分离；敏感密码操作、密钥管理和安全服务可以在 Secure World 中执行。目标平台需同时核对 `SUPPORT_ATF` 和 `SUPPORT_OPTEE`，不能只根据 rootfs 中是否出现 sample 判断 TEE 已正确启用。

当前 OP-TEE 平台配置在未被平台参数覆盖时使用：

- `TZDRAM_BASE=0x104000000`；
- `TEE_SHMEM_SIZE=0x400000`；
- `TEE_RESERVED_SIZE=0x1000000`；
- `TEE_RAM_VA_SIZE=0x400000`。

这些是当前源码的 fallback，不是所有产品的固定内存布局。部分 customer 平台显式设置了 `PLAT_OPTEE_RESERVED_SIZE`。开发指南中的 `TEE_RESERVED_SIZE=0x2000000` 与当前源码不同，当前分支应以 `conf.mk` 和目标平台配置为准。

证据：`boot/optee/optee_os-3.21.0/core/arch/arm/plat-axera/conf.mk`；`boot/optee/Makefile`；`build/platforms/<vendor>/<platform>/config.mk`；开发指南第 3.2 节。

### Q4：开发 CA/TA 可以从哪里开始？TA 如何部署？

最小示例位于 `msp/sample/optee/optee_hello_world`，目录中分别有 `host`（CA）和 `ta`（TA）构建文件。普通 TA 安装到 rootfs 的 `/lib/optee_armtz`，CA/sample 通常安装到 `/opt/bin/OPTEE`。需要随 OP-TEE 内置的 early TA 由 `CFG_IN_TREE_EARLY_TAS` 配置；当前 rollback TA 始终列入，secure_debug TA 仅在 `SECURE_DEBUG_ENABLE=TRUE` 时列入。

普通 TA 的签名密钥由 OP-TEE 构建配置控制。不要把开发用默认 TA key 直接当作量产密钥；密钥替换与保管应进入产品密钥流程。

证据：`msp/sample/optee/optee_hello_world/`；`boot/optee/optee_os-3.21.0/core/arch/arm/plat-axera/conf.mk`；开发指南第 3.3、3.5 节。

### Q5：如何调整 OP-TEE 和 TA 日志？

OP-TEE 构建入口的 `DEBUG_LOG_LEVEL` 控制 core 日志等级；TA 使用各自 Makefile 中的 `CFG_TEE_TA_LOG_LEVEL`。日志只能用于受控调试，量产配置需复核等级，并确保不打印 key、KeyBlob、口令或认证材料。

证据：`boot/optee/Makefile`；各 `msp/sample/optee/*/ta/Makefile`；开发指南第 3.4 节；`docs/internal/domain/security/cipher-hsm.md` 的 “contracts and invariants”。

## Secure Debug

### Q6：One-Time Debug 和 Authentication Debug 有什么区别？

- One-Time Debug 通过 eFuse Bond Option 永久关闭接口，写入后不可恢复。
- Authentication Debug 通过 Secure World 可访问的 Safety secure global 寄存器控制接口，并由经过认证的动态配置临时放行。

eFuse disable 优先级更高：eFuse 已永久关闭的设备，软件不得重新 enable。寄存器语义是 `0=enable`、非 `0=disable`，不要与 eFuse 的 `1=disable` 混淆。

证据：`SafetyIsland/driver/secure/secure_debug.c`；`boot/optee/optee_os-3.21.0/core/drivers/secure_debug.c`；开发指南第 4.1 节。

### Q7：Secure Debug 能控制哪些接口？

当前链路定义 USB、EMAC0、EMAC1、UART0、UART1、CAN6、JTAG 七类接口。控制是跨阶段的：SBL 处理动态配置和安全寄存器，ATF/OP-TEE gate console，U-Boot 根据 boot params 关闭 UART1/USB/EMAC1 相关 DT 节点，rootfs CA 负责更新持久配置。

因此“某个阶段没有日志”不一定是驱动故障，应同时检查 eFuse disable bit、secure global 寄存器、SBL boot params 和目标设备驱动初始化状态。

证据：`SafetyIsland/sbl/boot/boot.c`；`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/m57_bl31_setup.c`；`boot/uboot/u-boot-2022.10/arch/arm/mach-axera/m57/common.c`。

### Q8：怎样启用和使用 Authentication Debug？

1. 在目标平台 `config.mk` 设置 `SECURE_DEBUG=TRUE`。
2. 核对 SBL 编译期接口默认值和 `msp/sample/secure_debug/debug_config.mk` 动态配置。
3. 构建后将授权配置交给 `sample_secure_debug`，由 secure_debug TA 校验并应用。
4. 确认 `/dev/link/ota_metadata` 与 backup metadata 中的配置一致，并验证重启后的剩余次数。

`DEBUG_ENABLE_TIMES=-1` 表示永久有效；正数表示递减计数。SBL 会读取配置并递减，rootfs 的 `S90secure-debug`/`sample_secure_debug` 负责把更新结果持久化。不要手工覆盖 metadata 的相邻区域。

证据：`msp/sample/secure_debug/secure_debug.c`；`build/scripts/init_scripts/initd/S90secure-debug`；开发指南第 4.2 节。

### Q9：怎样确认 Secure Debug 真正生效？

至少做三层验证：

1. 使用 `sample_secure_debug -d` 读取各接口策略状态。
2. 重启后分别验证 SBL/ATF/OP-TEE/U-Boot/Linux 阶段的接口可用性，不只看 Linux 运行期。
3. 对 eFuse 已关闭接口做“尝试重新 enable”的负向测试，预期仍不可用。

还应覆盖配置 magic/MAC/长度错误、主 metadata 损坏回退 backup、次数从 1 递减到 0、非法配置和断电恢复。

证据：`msp/sample/secure_debug/secure_debug.c`；`boot/optee/optee_os-3.21.0/ta/secure_debug/entry.c`。

## Firewall、安全外设与系统访问

### Q10：M57 SoC Firewall 与 iptables/nftables 是同一个功能吗？

不是。M57 SoC Firewall 控制 AXI master 对 Safety SRAM、Main DDR 等硬件地址 region 的访问权限；iptables/nftables 是 Linux 网络防火墙。

当前 Linux 6.1.83 分支未发现 Axera Firewall runtime driver、region 配置表或对应 Kconfig。硬件 Firewall 的 owner 分布在 SafetyIsland MCAL、ATF 和 OP-TEE，不能用 Linux 网络防火墙状态推断硬件 region 是否受保护。

证据：`SafetyIsland/mcal/mcal_drv/FW/`；`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/firewall/firewall.c`；`boot/optee/optee_os-3.21.0/core/drivers/ax_firewall.c`。

### Q11：Main 域 DDR Firewall 的静态和动态 region 在哪里配置？

ATF 的 `fw_region[]` 配置启动期静态 region；当前源码包含 ATF 区域、启用 OP-TEE 时的 OP-TEE 区域，以及一个固定的 Safety 使用区域。具体条目必须看当前分支，不能沿用开发指南中“已经配置两个 region”的旧描述。

OP-TEE 将硬件 region 4～7 暴露为四个动态 region（调用侧编号 0～3），通过 `firewall_set_region()` / `firewall_del_region()` 管理。参考 CA/TA 位于 `msp/sample/optee/optee_firewall`。region 地址按 4 KiB 粒度写入，调用方必须校验起止地址、master mask、读写权限和生命周期。

证据：`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/firewall/firewall.c` 的 `fw_region[]`；`boot/optee/optee_os-3.21.0/core/drivers/ax_firewall.c` 的 `FIREWALL_REGION_MAX_NUM`、`FIREWALL_REGION_BASE_NUM`；`msp/sample/optee/optee_firewall/`；开发指南第 5.1.2 节。

### Q12：安全外设的 Secure/Non-secure 属性在哪里配置？

Main 域 slave/master 的静态安全属性由 ATF 的 `secure_mst_slv` 驱动配置。Secure Master 可访问 Secure/Non-secure Slave，Non-secure Master 不能访问 Secure Slave；需要只在 TEE 中访问的外设应配置为 Secure Slave。GPIO 支持按 bit 配置安全属性。

修改前必须核对所有访问者，包括 Linux 驱动、DMA master、TEE 和 Safety 域，否则可能表现为驱动初始化失败或总线访问异常。

证据：`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/secure_mst_slv/secure_slv.c`、`secure_mst.c`；开发指南第 5.2 节。

### Q13：量产版本如何收敛 U-Boot、串口、SSH 和 Telnet 登录面？

- U-Boot：产品配置可将 `CONFIG_BOOTDELAY=-2` 禁止通过串口中断 autoboot；当前多个 M57 defconfig 仍为 `0` 或正数，必须逐平台检查。
- Linux 串口：不要保留无需认证的 `::respawn:-/bin/sh`；使用 getty 和账户认证，并设置强口令策略。
- SSH/Telnet：不需要时从量产 rootfs 删除对应启动脚本；优先保留加密且经过加固的远程维护方案，不应把 Telnet 作为安全维护通道。
- PAM：当前 overlay 为 login/sshd 配置了 `pam_faillock`，实际次数和解锁时间以目标 rootfs 的 `/etc/security/faillock.conf` 为准。

证据：`boot/uboot/u-boot-2022.10/configs/m57-*_defconfig`；`rootfs/buildroot-2024.02.2/board/axera/m57/fs-overlay/etc/pam.d/login`、`pam.d/sshd`、`etc/security/faillock.conf`；开发指南第 5.3 节。

### Q14：如何启用并验证 SELinux？

在目标平台设置 `ENABLE_SELINUX=TRUE` 后重新构建 rootfs。`rootfs/Makefile` 会合入 `rootfs/buildroot-2024.02.2/configs/m57_selinux.config` 并在制作文件系统时传递 SELinux 选项。指南所述初始模式是 permissive；这只记录拒绝而不拦截，不能当作 enforcing 已生效。

验证顺序：

1. 用 `sestatus` 确认 enabled、policy 和 current mode。
2. 在 permissive 下收集 `/var/log/audit/audit.log` 中 `type=AVC` 记录并完善策略。
3. 用 `setenforce 1` 做测试，再通过 `/etc/selinux/config` 固化 enforcing。
4. 使用 `ls -Z`、`ps -Z`、`restorecon` 核对文件和进程上下文。

证据：`rootfs/Makefile`；`rootfs/buildroot-2024.02.2/configs/m57_selinux.config`；开发指南第 5.4.2、5.4.3 节。

## 安全存储、HSM 与数据保护

### Q15：TEE REE FS 和 RPMB FS 应如何选择？

- REE FS 不依赖 eMMC RPMB，密文对象由 tee-supplicant 保存到 Normal World 文件系统，指南给出的目录为 `/data/tee`，因此该目录必须可读写。
- RPMB FS 依赖 eMMC RPMB，利用认证写入、write counter 和读响应 MAC 提供防重放/鉴权能力；数据仍由 OP-TEE 加密后存储。

普通 M57 flavor 沿用 OP-TEE 的默认 `CFG_REE_FS=y`、`CFG_RPMB_FS=n`；当前 `m57_emmc` flavor 则强制 `CFG_REE_FS=n`、`CFG_RPMB_FS=y`、`CFG_RPMB_WRITE_KEY=y`。其他 flavor 不应自动套用 `m57_emmc` 的结论。RPMB key provisioning 是敏感且可能不可逆的介质操作，必须在对应 eMMC 产品流程中验证。

证据：`boot/optee/optee_os-3.21.0/mk/config.mk`；`boot/optee/optee_os-3.21.0/core/arch/arm/plat-axera/conf.mk`；`boot/optee/Makefile`；开发指南第 6.1 节。

### Q16：如何验证 TEE 安全存储，而不是只检查目录存在？

参考 `msp/sample/optee/optee_sec_storage`：TA 使用 `TEE_CreatePersistentObject`、`TEE_OpenPersistentObject`、`TEE_WriteObjectData`、`TEE_ReadObjectData` 和删除接口操作对象。

至少测试创建、覆盖、读回、删除、重启持久化、空间不足、对象损坏和断电恢复。REE FS 还要验证 `/data/tee` 权限与 tee-supplicant；RPMB FS 要验证 write counter、认证失败和重复写行为。

证据：`msp/sample/optee/optee_sec_storage/ta/secure_storage_ta.c`；开发指南第 6.1.2 节。

### Q17：TEE 安全存储和 HSM 安全存储有什么区别？

TEE 安全存储面向 Secure World 中的持久对象，可保存通用数据或密钥；HSM 安全存储面向密钥资产，通过 HSM 根密钥保护 KeyBlob，Safety 域和 Main 域均可使用相应 HSM 接口。KeyBlob 可以保存在普通 Flash/eMMC 中，但只有按策略导入 HSM 后才能得到可用的 Key ID。

不能把 KeyBlob、Key ID、HSM asset ID、cipher handle 或 TEE object handle 混为一谈；它们的 owner、生命周期和释放接口不同。

证据：`docs/internal/domain/security/cipher-hsm.md` 的 “scope” 和 “contracts and invariants”；`msp/component/hsm/ax_hsm_key.c`；开发指南第 6.1、6.2 节。

### Q18：Main 域 HSM 密钥管理有哪些接口和注意事项？

当前 `msp/component/hsm/ax_hsm_key.c` 实现了 key import/generate/export/copy/get attribute、KeyBlob generate/import/delete、动态/静态 key 删除等接口；样例在 `msp/sample/hsm/sample_key.c`。

调用时应遵守：

- 先 `AX_HSM_Init`，结束后正确 deinit；
- 区分 static KeyID 与导入后 dynamic asset；
- 每条失败路径释放临时 asset 并清零明文 key buffer；
- key policy 中的算法、用途和生命周期必须与实际操作匹配；
- `AX_HSM_KeyExport` 是否允许导出由 key 属性决定，不能假定所有 key 都可明文导出。

注意当前公开 API 保留了源码拼写 `AX_HSM_KeyBlobGenrate`，调用时应以实际头文件为准。

证据：`msp/component/hsm/ax_hsm_key.c`；`msp/sample/hsm/sample_key.c`；`docs/internal/domain/security/cipher-hsm.md` 的 “call chains” 和 “contracts and invariants”；开发指南第 8.2 节。

### Q19：硬件 HSM/Cipher 在哪些软件层提供接口，应如何选择？

M57 的硬件密码能力分别接入 SafetyIsland MCAL、OP-TEE、Linux kernel 和 MSP 用户态接口。各层面向不同运行域和调用者，算法覆盖、配置方式与密钥管理语义应分别确认。

#### SafetyIsland MCAL：AUTOSAR Crypto 与密钥持久化

`SafetyIsland/mcal/mcal_drv/Crypto` 提供面向 AUTOSAR 4.4 MCAL 的 Crypto 接口，包括 `Crypto_Init`、`Crypto_ProcessJob`、key-element 操作、密钥生成与派生等，支持同步/异步 job。配置模型和生成模板位于 `SafetyIsland/mcal/plugins/Crypto`，示例工程配置位于 `SafetyIsland/mcal/EB_Prj/DemoApp/config/Crypto.xdm`，生成配置位于 `SafetyIsland/mcal/mcal_config/generated/include/Crypto_Cfg.h` 和 `generated/src/Crypto_Cfg.c`，用于配置 driver object、key 和 key element 等内容。

为支持 MCAL Crypto key 的永久性存储，还提供：

- `Crypto_PersistedKeyBufferGet`：取得待持久化的 key buffer。
- `Crypto_PersistedKeyRestore`：从已保存的 buffer 恢复 key 数据。

测试入口为 `SafetyIsland/mcal/mcal_example/examples/Demo/Crypto_Demo.c`，包含算法、同步/异步 job、密钥操作和 `Crypto_PersistKey_Test` 等用例。当前持久化用例中 “Write the persisted key to Flash” 仅为注释，随后直接使用 RAM buffer 恢复；产品仍需接入实际的非易失存储读写，并验证断电、重启后的恢复，不能仅凭该用例通过认定已完成 Flash 持久化。

证据：`SafetyIsland/mcal/mcal_drv/Crypto/inc/Crypto.h`、`src/Crypto.c`；上述配置路径和 `Crypto_Demo.c`。

#### OP-TEE：Secure World 密码硬件加速

`boot/optee/optee_os-3.21.0/core/drivers/crypto/axera` 将部分密码算法适配到 OP-TEE crypto driver 框架，并调用 `core/drivers/ax_cipher` 下的硬件访问实现，为 TEE 密码操作提供硬件加速。

`crypto.mk` 和 `sub.mk` 通过 `CFG_AXERA_CIPHER` 及 `CFG_AX_*_DRV` 控制构建，覆盖 AES（ECB/CBC/CTR/XTS）、3DES（ECB/CBC）、SM4（ECB/CBC/CTR）、Hash（SHA-1/SHA-2/SM3）、HMAC、AES-CMAC、RSA 和 ECC 等适配。实际可用算法及模式以目标构建配置、适配实现和验证结果为准，不能从其他运行域的 sample 推断 TEE 中的支持范围。

证据：`boot/optee/optee_os-3.21.0/core/drivers/crypto/axera/crypto.mk`、`sub.mk`、`cipher.c`；`boot/optee/optee_os-3.21.0/core/drivers/ax_cipher/`。

#### Linux kernel：Crypto API 与 misc/ioctl

`kernel/linux/linux-6.1.83/drivers/crypto/axera` 提供 Linux 侧密码硬件驱动。在 `CONFIG_CRYPTO_DEV_AXERA` 下，`CONFIG_AX_CIPHER_CRYPTO` 控制 kernel Crypto API 接入，`CONFIG_AX_CIPHER_MISC` 控制用户态使用的 misc/ioctl 接入。

`ax_cipher_crypto.c` 注册 AES/DES/3DES/SM4、SHA/SM3、HMAC/CMAC、随机数、RSA、ECC/SM2 等算法实现；具体算法和模式应查看注册表，并在目标系统的 `/proc/crypto` 中核对实际注册结果。`/dev/ax_cipher` 对应 misc 路径，节点存在不能代替对 kernel Crypto API 的检查。

证据：`kernel/linux/linux-6.1.83/drivers/crypto/axera/Kconfig`、`ax_cipher_crypto.c`、`ax_cipher_device.c`、`ax_cipher_ioctl.c`。

#### MSP 用户态：Cipher 与 HSM API

用户态分别提供 `msp/component/cipher` 和 `msp/component/hsm`，面向通用密码操作与 HSM 密钥资产管理等不同需求：

- MSP cipher library 通过 `/dev/ax_cipher` ioctl 使用 Linux kernel cipher driver，适合通用算法操作；设备节点依赖 `CONFIG_AX_CIPHER_MISC`，kernel Crypto API 依赖 `CONFIG_AX_CIPHER_CRYPTO`。
- MSP HSM library 直接映射 HSM host 地址并使用 mailbox 4，提供 KeyID/KeyBlob、asset derive、AES-SIV 等 HSM 语义。

对应测试位于 `msp/sample/cipher` 和 `msp/sample/hsm`，入口分别为 `sample_cipher` 和 `sample_hsm`。Cipher sample 提供 AES、DES、Hash、RSA、TRNG 等测试；HSM sample 还包含 SM4、ECC、MAC 和密钥管理等测试，可结合目录内 README 和各 `sample_*.c` 确认测试范围。

不能把 MCAL job/key element、TEE handle、cipher fd、HSM KeyID 或其他运行域的 mailbox/handle 混用。并发使用前必须确认 mailbox owner 和 firmware-ready 状态；各层 sample 通过仅代表该层已执行的用例通过。

证据：`msp/component/cipher/`；`msp/component/hsm/`；`msp/sample/cipher/`；`msp/sample/hsm/`；`docs/internal/domain/security/cipher-hsm.md`。

#### 不同 Crypto API 的算法类型对照

下表按当前源码的服务分发、算法注册和 API 实现归纳。SHA-2 指 SHA-224/256/384/512；表中模式与算法的有效组合还受 key 长度、key policy、编译配置和 HSM firmware 限制，不能将二者任意组合。

| 接口层 | API / 服务入口 | 当前实现覆盖的算法类型与模式 |
| --- | --- | --- |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_ENCRYPT` / `CRYPTO_DECRYPT` | AES：ECB/CBC/CTR/XTS；3DES：ECB/CBC |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_AEADENCRYPT` / `CRYPTO_AEADDECRYPT` | AES-GCM、AES-CCM，带认证标签的加解密 |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_HASH` | SHA-1、SHA-2 |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_MACGENERATE` / `CRYPTO_MACVERIFY` | HMAC-SHA-1/SHA-2、AES-CMAC |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_SIGNATUREGENERATE` / `CRYPTO_SIGNATUREVERIFY` | RSA：RSASSA-PKCS1-v1_5、RSASSA-PSS |
| MCAL | `Crypto_ProcessJob`：`CRYPTO_RANDOMGENERATE` | 硬件随机数 |
| OP-TEE | `crypto/axera/cipher.c` 的 cipher driver | AES：ECB/CBC/CTR/XTS；3DES：ECB/CBC；SM4：ECB/CBC/CTR |
| OP-TEE | `hash.c`、`hmac.c`、`cmac.c` 的 Hash/MAC driver | SHA-1、SHA-2、SM3；对应 HMAC；AES-CMAC |
| OP-TEE | `rsa.c` 的 RSA driver | RSA 无填充、RSAES-PKCS1-v1_5、RSAES-OAEP；RSASSA-PKCS1-v1_5、RSASSA-PSS |
| OP-TEE | `ecc.c` 的 ECC driver | ECDSA：NIST P-192/224/256/384/521；SM2 签名/验签；密钥生成、共享秘密计算通过软件操作接口处理 |
| Linux Crypto API | `skcipher` | AES：ECB/CBC/CTR/ICM；DES/3DES：ECB/CBC；SM4：ECB/CBC/CTR |
| Linux Crypto API | `ahash` | SHA-1、SHA-2、SM3；对应 HMAC；AES-CMAC |
| Linux Crypto API | `akcipher` | `rsa`、`ecdsa-nist-p192`、`ecdsa-nist-p256`、`ecdsa-nist-p384`、`sm2` |
| Linux Crypto API | `rng` / 随机数注册 | `stdrng`；启用 `CONFIG_HW_RANDOM` 时另注册 `ax_trng` hwrng |
| MSP Cipher | `AX_CIPHER_CreateHandle`、`AX_CIPHER_Encrypt` / `AX_CIPHER_Decrypt` 及 `*Phy` | AES、DES/3DES；现有 sample 覆盖 AES ECB/CBC/CTR/ICM、DES/3DES ECB/CBC |
| MSP Cipher | `AX_CIPHER_HashInit` / `HashUpdate` / `HashFinal` 及 `*Phy` | SHA-1、SHA-2；HMAC-SHA-1/SHA-2 |
| MSP Cipher | `AX_CIPHER_RsaSign` / `RsaVerify`；`RsaPublicEncrypt` / `RsaPublicDecrypt` / `RsaPrivateEncrypt` / `RsaPrivateDecrypt` | 签名/验签：PKCS1-v1_5、PSS，配合 SHA-1/SHA-2；RSA 加解密：无填充、PKCS1-v1_5 |
| MSP Cipher | `AX_CIPHER_GetRandomNumber` | 硬件随机数 |
| MSP HSM | `AX_HSM_CreateHandle`、`AX_HSM_Encrypt` / `AX_HSM_Decrypt` | AES、DES/3DES、SM4；sample 覆盖 AES ECB/CBC/CTR/ICM、SM4 ECB/CBC/CTR、3DES ECB/CBC/CTR |
| MSP HSM | `AX_HSM_EncryptAead` / `AX_HSM_DecryptAead` | CCM、GCM 认证加解密，使用独立的 nonce/AAD/tag 参数 |
| MSP HSM | `AX_HSM_HashInit` / `HashUpdate` / `HashFinal`；`AX_HSM_MacInit` / `MacUpdate` / `MacFinal` | SHA-1、SHA-2、SM3；对应 HMAC；AES-CMAC |
| MSP HSM | `AX_HSM_RsaSign` / `RsaVerify`；`AX_HSM_RsaEncrypt` / `RsaDecrypt` | 签名/验签：PKCS1-v1_5、PSS；加解密：无填充、PKCS1-v1_5 |
| MSP HSM | `AX_HSM_EccSign` / `EccVerify`；`AX_HSM_EcdhGenerateSharedKey` | ECDSA：NIST P-192/224/256/384/521；SM2 签名/验签；ECDH 共享密钥计算 |
| MSP HSM | `AX_HSM_GetRandomNumber`；KeyBlob 内部保护实现 | 硬件随机数；`ax_aessiv.c` / `ax_keyotpblob.c` 提供 AES-SIV，用于 KeyBlob 保护 |

使用时还需注意当前实现的边界：

- MCAL 的 `Crypto_Hsm.c` 将 `CRYPTO_ALGOFAM_SHA3_224/256/384/512` 映射为对应 SHA-2 token，不能据此宣称支持 SHA-3。该文件当前 job 分发也没有 SM3/SM4 或 ECC 签名的实现路径；底层 HSM 枚举或 key policy 包含相关类型不代表 `Crypto_ProcessJob` 已接入。
- OP-TEE 表中列出的是 `crypto/axera` 适配范围。ECC 的密钥生成和共享秘密计算走软件操作接口；RSA 4096-bit 加解密也有软件回退，不能将整个 API 的成功调用都算作硬件加速。该目录未注册 GCM/CCM 的 AEAD driver；TEE 其他 provider 的能力需另行核对。
- Linux 的 kernel Crypto API 注册表与 misc/ioctl 是不同入口。不能因 HSM 或 ioctl 路径支持某算法，就推断存在同名的 kernel Crypto API 注册项；RSA 的 padding 能力也应由具体调用接口确认。
- MSP Cipher 的头文件虽声明 AES-CMAC、AES-CBC-MAC 枚举，当前 `AX_CIPHER_HashInit` 没有相应分支；SM3/SM4/ECC 也未接入该公开接口。`CreateHandle` 中对 F8/CCM/XTS/GCM 的模式转换不能代替完整的算法组合和认证标签验证，AEAD 应使用具备独立 AAD/tag 参数的 HSM API。
- MSP HSM 头文件中的 Curve25519 枚举不代表 ECC API 已实现该曲线；当前 ECC 参数分发和 ECDH 曲线检查应以 `ax_hsm_api.c` 为准。表中 sample 覆盖仅表示现有测试入口，不代表本次已在目标硬件执行。

证据：`SafetyIsland/mcal/mcal_drv/Crypto/src/Crypto_Hsm.c`；`boot/optee/optee_os-3.21.0/core/drivers/crypto/axera/` 下 `cipher.c`、`hash.c`、`hmac.c`、`cmac.c`、`rsa.c`、`ecc.c`；`kernel/linux/linux-6.1.83/drivers/crypto/axera/ax_cipher_crypto.c`；`header/external/ax_cipher_api.h`、`header/external/ax_hsm_api.h`；`msp/component/cipher/ax_cipher_api.c`；`msp/component/hsm/ax_hsm_api.c`、`ax_aessiv.c`、`ax_keyotpblob.c`；`msp/sample/cipher/`、`msp/sample/hsm/`。

### Q20：M57 AI 模型保护的实现边界是什么？

指南方案将密文模型与 PEK 分离：设备通过受信授权流程取得 PEK，再将 PEK 保护为设备相关的 HSM KeyBlob；运行时导入 KeyBlob，通过 HSM 解密模型后交给 NPU。当前仓库的 HSM sample 覆盖 PEK KeyBlob 生成/导入，Engine API 头文件提供 `AX_ENGINE_GetEncModelType` 和支持密文模型的 `AX_ENGINE_CreateHandleV2`。

SDK 接口只解决设备侧使用路径；芯片 UID 鉴权、TLS 服务、授权策略、PEK 生命周期和吊销仍属于产品端到端方案，不能仅凭 sample 宣称已完成模型授权系统。

证据：`msp/sample/hsm/sample_key.c`；`header/external/ax_engine_api.h`；开发指南第 6.3 节。

### Q21：FDE 可以保护哪些文件系统？密钥文件可以直接放在 rootfs 吗？

指南方案使用 dm-crypt/LUKS 在块设备上建立 mapper，再在 mapper 上创建并挂载文件系统。UBIFS 位于 UBI volume 而不是普通块设备，因此该方案不支持 UBIFS。

示例中的 `/etc/luks_key.bin` 只是功能演示。如果密钥与密文分区一起存放且可由攻击者读取，不能形成有效的离线数据保护。量产应从 HSM/TEE、设备绑定材料或外部授权流程取得密钥，并设计解锁、轮换和恢复策略。

证据：开发指南第 6.4 节；密钥保护能力见 `msp/component/hsm/` 和 `msp/sample/optee/optee_sec_storage/`。

### Q22：日志加密如何启用？它是否等于日志防篡改？

目标平台设置 `SUPPORT_ECRYPTFS=TRUE` 后，rootfs 打包会保留 `S*axecryptfs-mount` 启动脚本；为 `FALSE` 时 `package_rootfs.sh` 会删除该脚本。指南方案通过 eCryptfs 加密 AX SYSLOG 目录，并由 HSM 派生 passphrase。

加密主要提供机密性，不应自动等同于完整的防篡改审计。产品还需定义日志完整性、轮转、访问控制、时间可信度、远程归档和密钥不可用时的失败策略。

证据：`build/scripts/package_rootfs.sh`；`build/scripts/init_scripts/initd/` 下 eCryptfs 启动脚本；开发指南第 6.5 节。

## eFuse、Anti-Rollback 与生命周期

### Q23：eFuse 可以怎样读写？为什么不能直接用 `/dev/mem`？

Linux kernel 通过 nvmem provider 和 `ax_efuse` misc ioctl 提供 read/write/lock/protect；启用 `CONFIG_AXERA_ATF_SUPPORT` 时，写操作通过 SMCCC SMC 交给 ATF，否则由 driver 直接访问寄存器。应用层应使用 `AX_EFUSE_*` API，不应绕过 TEE/SMC 安全边界直接访问寄存器。

eFuse write、lock、protect 都是不可逆生产操作。正确流程至少是 read/check → write word → read-back → lock → 重启复读；出现 timeout、fault、write-twice 或 already-locked 时应停止，而不是盲目重试。

证据：`kernel/linux/linux-6.1.83/drivers/nvmem/ax-efuse.c`；`msp/component/efuse/ax_efuse.c`。

### Q24：哪些 eFuse sample 命令可能改变芯片状态？

`msp/sample/efuse` 的 `-w`、`-l`、`-p`、`-u` 都可能写入或锁定芯片；其中 `-u` 在 block 4 为 0 时会写入 `0x1`，不能当成只读测试。`msp/sample/efuse_key` 虽然默认 `EFUSE_WRITE_ENABLE=0`，也不能因此视作已获量产授权。

block 6～13 被 Anti-Rollback 基础版本使用，block 12 是 kernel version；block 14/64 是 BondOpt，其他 key 区域与策略字段相邻。未取得芯片版本对应的完整分配表前，不得选择“看起来空闲”的 block 测试写入。

证据：`msp/sample/efuse/`；`msp/sample/efuse_key/efuse_key_tool.c`；`docs/internal/domain/security/rollback.md` 的 “scope”。

### Q25：如何永久关闭 Download 接口？

开发指南定义 BondOpt1（eFuse block 64）的 bit 9/8/7/6 分别关闭 USB/SD/UART/CAN download。该操作不可逆，应在量产恢复路径、工装接口和售后维护方案全部验证后再烧写，并在重启后逐接口复测。

本文只覆盖接口关闭策略；FDL 签名/验签属于 Secure Boot FAQ 的范围。

证据：开发指南第 7.2.2 节；eFuse 操作约束见 `docs/internal/domain/security/efuse.md`。

### Q26：Anti-Rollback 的 base、upgrade 和 current version 有什么区别？

- base version：每类镜像对应的 eFuse 32-bit 最低版本；编译启用检查后始终参与比较。
- upgrade version：保存在 flash metadata 中的受保护版本；是否检查由 BondOpt1 bit 10（`0x400`）控制。
- current version：当前软件编译进镜像的 `PRODUCT_SW_VERSION`，启动成功后用于更新相应状态。

base 和 upgrade 是两层独立门槛，不能把 BondOpt1 未置位理解成 Anti-Rollback 完全没有检查。版本值是 32-bit 数值比较，修改版本字段前必须确认编码规则和所有镜像的一致性。

证据：`docs/internal/domain/security/rollback.md` 的 “scope”、“enablement” 和 “contracts and pitfalls”；开发指南第 7.3 节。

### Q27：怎样启用并验证 Anti-Rollback？

在目标平台设置 `ENABLE_ANTIROLLBACK=TRUE` 后，各层构建会转换为自己的宏或 Kconfig；该功能依赖 OP-TEE rollback TA。版本配置分布在 SBL、RTOS、U-Boot、ATF、OP-TEE、Kernel、rootfs 的 `version.mk`，不能只修改一处。

eFuse block 映射为：`sbl=6`、`rtos=7`、`spl=8`、`atf=9`、`optee=10`、`uboot=11`、`kernel=12`、`rootfs=13`。验证应覆盖 current < base、current = base、current > base，upgrade version 主/备损坏，TEE invoke 失败，BondOpt1 未启用/启用，以及一次真实升级后的降级拒绝。`/proc/ax_proc/revision` 仅用于观察版本，不是信任根。

证据：`kernel/linux/linux-6.1.83/drivers/soc/axera/rollback/rollback.c`；`boot/optee/optee_os-3.21.0/ta/rollback/entry.c`；`build/scripts/init_scripts/initd/S32antirollback`。

### Q28：安全功能应按什么生命周期导入？

建议分阶段执行：

1. 开发阶段：保留受控调试能力，跑通 TEE/HSM/Firewall/安全存储/Anti-Rollback 的正负向测试。
2. 试产阶段：替换开发密钥，冻结平台配置和分区布局，在专用芯片上演练 eFuse provisioning、失败停止和复读审计。
3. 量产阶段：关闭非必要登录、调试和 download 接口，启用选定的强制访问策略，保存每台设备 provisioning 结果。
4. 维护阶段：只使用预先验证的授权调试、升级和恢复通道；密钥轮换、版本提升和设备退役均保留审计记录。

eFuse、root key 和永久 debug/download gate 都不能依赖现场试错。是否进入下一阶段应由可重复的验证结果决定，而不是仅看构建成功。

证据：开发指南第 9.1 节。

## 源码索引与适用边界

| 主题              | 当前主要证据路径                                                                                                                                                                                              |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 平台安全开关      | `build/platforms/<vendor>/<platform>/config.mk`                                                                                                                                                             |
| OP-TEE 平台配置   | `boot/optee/Makefile`、`boot/optee/optee_os-3.21.0/core/arch/arm/plat-axera/conf.mk`                                                                                                                      |
| OP-TEE samples    | `msp/sample/optee/`                                                                                                                                                                                         |
| Secure Debug      | `SafetyIsland/driver/secure/secure_debug.c`、`boot/optee/optee_os-3.21.0/core/drivers/secure_debug.c`、`boot/optee/optee_os-3.21.0/ta/secure_debug/entry.c`、`msp/sample/secure_debug/`               |
| Firewall/Sema     | `SafetyIsland/mcal/mcal_drv/FW/`、`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/firewall/firewall.c`、`boot/optee/optee_os-3.21.0/core/drivers/ax_firewall.c`                             |
| 安全 master/slave | `boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/secure_mst_slv/`                                                                                                                                |
| SELinux/rootfs    | `rootfs/Makefile`、`rootfs/buildroot-2024.02.2/configs/m57_selinux.config`                                                                                                                                |
| TEE 安全存储      | `msp/sample/optee/optee_sec_storage/`                                                                                                                                                                       |
| MCAL Crypto       | `SafetyIsland/mcal/mcal_drv/Crypto/`、`SafetyIsland/mcal/plugins/Crypto/`、`SafetyIsland/mcal/mcal_config/generated/`、`SafetyIsland/mcal/mcal_example/examples/Demo/Crypto_Demo.c` |
| OP-TEE 密码加速   | `boot/optee/optee_os-3.21.0/core/drivers/crypto/axera/`、`boot/optee/optee_os-3.21.0/core/drivers/ax_cipher/` |
| Linux 密码驱动    | `kernel/linux/linux-6.1.83/drivers/crypto/axera/` |
| MSP HSM/Cipher    | `msp/component/hsm/`、`msp/component/cipher/`、`msp/sample/hsm/`、`msp/sample/cipher/` |
| eFuse             | `kernel/linux/linux-6.1.83/drivers/nvmem/ax-efuse.c`、`msp/component/efuse/`、`msp/sample/efuse/`                                                                                                       |
| Anti-Rollback     | `SafetyIsland/driver/secure/rollback.c`、`boot/uboot/u-boot-2022.10/drivers/soc/axera/rollback.c`、`boot/optee/optee_os-3.21.0/ta/rollback/`、`kernel/linux/linux-6.1.83/drivers/soc/axera/rollback/` |

本文结论仅针对仓库当前可见实现。涉及 eFuse bit 定义、HSM firmware、密钥区域、外部授权服务器、量产工具或硬件 revision 的行为，必须再与目标芯片版本、配套硬件手册和量产规范交叉确认。
