# 工程、构建与镜像

## 配置关系

本技能适配的源码布局为 ARM64/AArch64、glibc、Linux `linux-6.18.33`、U-Boot `u-boot-2026.01`、ATF `arm-trusted-firmware-lts-v2.8.36`。使用其他 SDK 版本时先核对路径和实现。工具链以目标 SDK 的 `build/cross_arm64_glibc.mak` 为准；可将工具链安装在自定义目录，核对 `CROSS` 指向可用的 `aarch64-none-linux-gnu-` 工具。

| 参数 | 实际行为与核对点 |
| --- | --- |
| `SUPPORT_SECURE_BOOT=TRUE` | `configs/axera_config_maps.txt` 映射至 `CONFIG_AXERA_SECURE_BOOT`；Kconfig 选择 `CONFIG_CMD_AXERA_CIPHER` |
| `SUPPORT_SW_SECURE_BOOT_TEST=TRUE` | SPL、FDL、ATF、OP-TEE、U-Boot、Kernel/DTB 的签名规则将 security_attr OR `0x2`；U-Boot 的测试配置也选择安全启动能力 |
| `SIGN_USE_RSA3072` | TRUE=3072，FALSE=2048；和镜像头、公钥、PKH、硬件长度选择保持一致 |
| `ROOTFS_FLAVOR` | `AX8860_emmc` 默认 buildroot，`X6_emmc` 默认 debian；核对工程条件分支和最终 AXP |
| `AXERA_EMMC_ALTBOOT` / `AXERA_EMMC_GPT` | `X6_emmc` 当前均为 TRUE；SPL 位于 eMMC Boot 分区，其他镜像按 UDA GPT 布局处理 |
| `SUPPORT_OPTEE` | 控制 OP-TEE 构建及启动路径；按工程内存/分区配置核对 |
| `SUPPORT_OTA_AB` | 核对分区表、A/B 镜像别名及目标 slot，不以文件名推定实际写入位置 |
| `ROOTFS_DMVERITY` | 当前只允许 `X6_emmc` + buildroot；普通 AXHELIX 工程不能仅置 TRUE 就声称支持 |
| `SUPPORT_ANTIROLLBACK` | 当前要求 `SUPPORT_OPTEE=TRUE`；是独立机制，需要独立版本策略及验收 |

硬件 eFuse 或镜像头的 SW 位决定运行时是否要求验签。BL1 的 `verify_img_data()` 使用 `is_secure_enable() || (security_attr & SW_SECUREBOOT_ENABLE)`，U-Boot 的 `axera_secboot_image_check()` 同样判定。软件测试只验证后级逻辑，不能替代 BootROM 的硬件强制状态测试。FDL1 的后级校验还有单独条件，见诊断文档。

`SUPPORT_SECURE_DEBUG=TRUE` 也会使 SPL 头置 SW 位；不要据此推断所有后级都已置位。每一镜像单独检查。

## 构建步骤

先明确目标工程，再核对该工程 `project.mak`、`partition.mak` 和 Makefile。以下为两个独立目标的命令示例，按任务选择其中一个执行。

`AX8860_emmc`：

```bash
cd <SDK>
make -C build p=AX8860_emmc
make -C build p=AX8860_emmc install
make -C build p=AX8860_emmc axp
```

`X6_emmc` 默认 Debian：

```bash
cd <SDK>
make -C build p=X6_emmc
make -C build p=X6_emmc install
make -C build p=X6_emmc axp
```

`X6_emmc` 选择 buildroot 时，每个阶段保持相同参数：

```bash
make -C build p=X6_emmc ROOTFS_FLAVOR=buildroot
make -C build p=X6_emmc ROOTFS_FLAVOR=buildroot install
make -C build p=X6_emmc ROOTFS_FLAVOR=buildroot axp
```

这些命令使用工程已有安全配置，不会自动启用安全启动；配置步骤仍须核对最终 `.config`、镜像头及硬件状态。

`build/Makefile` 将构建和 install 分开；install 执行组件签名/拷贝规则，AXP 使用已准备的 images。按任务可只重建受影响组件，但更换密钥、位数或 SW 位必须重新签名所有相关阶段及 Download FDL，避免混入缓存。项目 Makefile 存在解析期 `$(shell ...)` 和递归构建，`make -n` 不等价于绝对无副作用；只读分析优先读规则和现有日志。

输出通常在 `build/out/<PROJECT>_glibc/images/`；AXP 在 `build/out/`。有效 U-Boot `.config` 在 Makefile.common 的 `KBUILD_OUTDIR`，按 `mod=fdl2/uboot` 分别检查。若 `FDL2_UBOOT_COMPILE_INDEPENDENT` 未开启，规则会复用 FDL2 构建并复制为 U-Boot，不能只查一份源 defconfig。

准备时核对最终 `.config` 中 `CONFIG_AXERA_SECURE_BOOT=y`、`CONFIG_CMD_AXERA_CIPHER=y`；软件测试还核对 `CONFIG_AXERA_SW_SECURE_BOOT_TEST=y`。源 defconfig 默认关闭不代表最终结果关闭，须结合映射和生成配置。顶层命令行变量是否影响补丁脚本也须核对，持久配置优先修改确认过的工程 `project.mak`。

## 产物与 AXP 选择

| 对象 | 默认 AXP 映射 | 对应加密签名候选 |
| --- | --- | --- |
| FDL1 | `fdl_<PROJECT>_signed.bin` | 正常 Download 选签名文件 |
| FDL2 | `fdl2_signed.bin` | 正常 Download 选签名文件 |
| SPL | `spl_<PROJECT>_signed.bin` | `spl_<PROJECT>_enc_signed.bin` |
| ATF | `atf_bl31_signed.bin` | `atf_bl31_enc_signed.bin` |
| OP-TEE | `optee_signed.bin` | `optee_signed_enc.bin`，以 `boot/optee/Makefile` 为准 |
| U-Boot | `u-boot_signed.bin` | `u-boot_enc_signed.bin` |
| Kernel | `boot_signed.bin` | `boot_enc_signed.bin` |
| DTB | `<PROJECT>_signed.dtb` | `<PROJECT>_enc_signed.dtb` |
| buildroot rootfs | `rootfs_sparse.ext4`；`X6_emmc` 开启 dm-verity 时为 `rootfs_signed_sparse.ext4` | 不属于启动镜像 AES 路径 |
| Debian rootfs | Debian AXP 使用 `debian_rootfs_sparse.ext4` | 不属于启动镜像 AES 路径 |

读取 `build/projects/package.mak`、目标工程 Makefile、partition.mak、XML 生成规则及实际 AXP 命令。加密需求须明确修改/覆盖对应 `PAC_*` 选择并核对 A/B 所有别名；不要修改全局默认影响无关工程。包内核对至少覆盖 EIP、FDL1、FDL2、SPL、ATF、可选 OP-TEE、U-Boot、Kernel、DTB 与分区布局。

## 两个工程的差异

| 项目 | `AX8860_emmc` | `X6_emmc` |
| --- | --- | --- |
| 介质 | `FLASH_TYPE=emmc` | `FLASH_TYPE=emmc` |
| rootfs 默认选择 | buildroot（`build/config.mak` 默认值） | debian（工程 `project.mak` 默认值） |
| OP-TEE / Firewall | 工程默认 TRUE / TRUE | 工程默认 TRUE / TRUE |
| 安全启动 / 软件验签测试 | 工程默认 FALSE / FALSE | 工程默认 FALSE / FALSE |
| dm-verity | 当前构建层不支持该工程开启 | 仅单独选择 buildroot 时工程默认 TRUE；Debian 分支为 FALSE |
| eMMC Boot / GPT | 按工程实际分区配置核对 | 工程默认 ALTBOOT=TRUE、GPT=TRUE |

`X6_emmc` 的 `partition.mak` 要求 ALTBOOT 开启时 GPT 也开启；SPL/备份 SPL 不按普通 UDA 分区偏移处理。核对生成 XML、Boot 分区及 UDA GPT，不能仅核对普通分区名。当前 X6 A/B 打包分支还检查 SPL slot 的 256 KiB 容量限制。

Debian 打包分支使用 `SYSTEM_ROOTFS_SPARSE_IMG` 替换 rootfs 映射，不能仅查看公共 `PAC_ROOTFS_IMG_PATH` 就认定包里选中了 buildroot 或签名 rootfs。`ROOTFS_FLAVOR=buildroot,debian` 会生成不同风味包，但不符合当前 dm-verity 仅允许单一 buildroot 的约束。

`X6_emmc` + buildroot 的 dm-verity 不由 `SUPPORT_SECURE_BOOT` 自动启用：工程条件分支选择 `ROOTFS_DMVERITY`，U-Boot 注入 rootfs 公钥并校验签名元数据，Linux 按块校验。它要成为硬件信任链的一部分，还必须验证之前的 SPL/U-Boot 阶段确实受保护。检查 `rootfs_signed.ext4`、hash tree、root hash、`rootfs_signed_sparse.ext4` 与最终 `.config` 中的 `CONFIG_AXERA_DM_VERITY`。

U-Boot 的 `config2defconfig.py` 会再次用 Make 求值工程配置。特别是 `ROOTFS_FLAVOR`、验签等参数，应同时核对工程有效值、生成配置和最终镜像，避免仅在一层覆盖参数后复用另一层旧产物。

## 镜像结构与加密

签名工具是 **`build/tools/imgsign/img_sign.py`**，不能因为 `tools/imgsign/` 有大量历史芯片脚本就选用它们。后者在当前规则中主要提供密钥路径。

- 头长 `0x400`；当前 `security_attr` 位于 `0x5c`，bit0=RSA3072、bit1=SW_SECUREBOOT_ENABLE、bit2=IMG_CIPHER_ENABLE。magic 随容器类型/传入选项变化，以 `ImgType` 为准。
- PKH 来自小端 modulus n 与 4-byte 小端 exponent e 的串接 SHA-256（2048=260 bytes，3072=388 bytes），不是 PEM 文本散列。
- `rsa.sign(..., 'SHA-256')` 使用 PKCS#1 v1.5。签名覆盖工具处理后的 payload（启用压缩时为压缩后的内容）；签名后不得任意改写验签所见的 payload。
- `img_aes.py` 读取 **64 个 hex 字符的文本** AES-256 key，以 AES-ECB 加密 payload 中完整的 16-byte 块，尾部不足块部分及 header 保留；设置 cipher 位并更新 header checksum。准确描述实现，不能宣称整个文件均加密或存在 AEAD 标签。
- 当前 U-Boot/OP-TEE 加密规则先签名，再由 `img_aes.py` 加密；启动侧先解密还原签名输入，再校验 payload 的 RSA 签名。加密封装不是重新对密文签名，需结合各组件实际规则确认。
- SPL 构建用 `-spl -cefw -single_img` 并根据介质选择参数；HSM/CE firmware 在 SPL 容器的布局由签名工具决定。AXP 的 EIP 项用于 Download，分区布局以当前工程规则为准。
- 基础 `SUPPORT_SECURE_BOOT` 不会自动将所有头置 SW 位，也不会自动将包映射切换到密文。

只读头检查脚本仅适用当前 0x400 布局。发现 magic/范围/公钥 hash 异常时保留原件与 SHA256，先核对 SDK 版本和容器偏移，不能直接改头“修好”验签。
