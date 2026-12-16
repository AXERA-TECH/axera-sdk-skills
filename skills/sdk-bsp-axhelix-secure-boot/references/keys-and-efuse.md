# 密钥、PKH 与设备材料

## RSA 更换

| 位数 | 当前规则中的私钥路径 | 公钥路径 |
| --- | --- | --- |
| 2048 | `tools/imgsign/private.pem` | `tools/imgsign/public.pem` |
| 3072 | `tools/imgsign/key_3072/private.pem` | `tools/imgsign/key_3072/pubkey.pem` |

`img_sign.py` 使用 python-rsa 的 `load_pkcs1()`，需要 PKCS#1 PEM。在已获授权的新目录中生成新的受控材料，避免覆盖现有密钥；OpenSSL 3 可显式使用 traditional 私钥格式：

```bash
umask 077
openssl genrsa -traditional -out private.pem 2048
openssl rsa -in private.pem -RSAPublicKey_out -out public.pem
```

3072 同理修改位数。先核对所用 OpenSSL 版本支持参数，再运行。公钥参数由公钥导出，日志只提供公钥或其指纹；不要使用 `openssl rsa -text` 打印私钥。替换受控构建输入时检查每个组件规则中实际引用的路径。重建全部启动镜像和 FDL，核对头内 n/e、PKH、RSA 位数一致。

普通 AXHELIX header 启动链直接用 header 公钥并在硬件强制状态下比较设备 PKH。**条件分支**：若用户选择支持 dm-verity 的 `X6_emmc`，`boot/uboot/Makefile.common` 用 `fdt_add_pubkey` 注入 rootfs 公钥，换钥必须同时重建该 DTB 和 rootfs 签名元数据。不能将这条 rootfs 路径混同普通启动头验签。

## U-Boot 公钥校验分支

检查 `cmd/axera/secureboot/secureboot.c` 中的 `SECURE_BOOT_TEST` 是否保持注释。定义该宏时，`public_key_verify()` 直接调用头部公钥 hash 自校验，跳过设备 eFuse PKH 分支；即使 RSA payload 验签通过，也不能证明公钥受设备信任根约束。保持注释时，硬件安全启动已使能则使用设备 PKH，未使能则按头部自校验。

该源码宏与工程配置 `SUPPORT_SW_SECURE_BOOT_TEST` 不同：后者控制软件测试镜像头位，不能用前者替代。分别核对公钥信任约束与后续 payload RSA 验签；只验证其中一步不构成完整验签链。

## 当前源码中的设备布局

| 项目 | AXHELIX 证据与含义 |
| --- | --- |
| PKH | BL1 `driver/include/secure.h`：15 起始，8 blocks，即 15–22；只有一组当前消费区域 |
| EFEK | 23 起始，8 blocks，即 23–30、32 bytes |
| Secure Boot | `msp/sample/efuse/sample_efuse.c` 的全局 block 8 bit9；BL1/U-Boot 从 `CPFD_SYS_BOND_OPT0` 的 bit9 判断 |
| RSA3072 | 同一 shadow 判定位 bit5；`efuse_secure_tool.c` 在 block8 设置 bit5。位为0对应2048，不能逆转已烧的3072位 |
| Secure System | sample 中 bit7，属于另一个控制，不自动解释为 Secure Boot 位 |
| Anti-Rollback | 独立 block8 bit10消费逻辑，单独规划与验证 |

全局 eFuse block8 与代码中 BondOption0/1 命名并不完全统一；通过实际 API/global block 与 shadow 使用点对照，不能仅按名字迁移位定义。上述是当前软件消费证据，烧写前仍需核对芯片版本对应的 eFuse 规格与现状。

U-Boot `secureboot.h` 仍有 `AESKEY_BLK_START=22` 的定义，但当前 `cipher_fdl_fek_prepare()` 实际读取 `23+i`，与 BL1 和 sample 一致。检查调用和实际读取点，不按孤立旧宏生成烧写计划。

## AXHELIX 工具分工

| 工具 | 接口与限制 |
| --- | --- |
| `sample_efuse_secure` | `pubkey <2048\|3072>`、`aeskey`；源码 `msp/sample/efuse_secure/efuse_secure_tool.c` |
| `sample_efuse` | 通用 block 读/写/锁：`-r/-w/-l`；源码 `msp/sample/efuse/sample_efuse.c` |

工具参数和写入行为以当前 `usage()`、参数解析及实际调用路径为准。

`sample_efuse_secure` 默认 `EFUSE_WRITE_ENABLE=0`：pubkey 计算打印后跳过写入，aeskey 在 HUK 固化和 EFEK 写入之前返回。置1并重编译才进入不可逆路径。工具的 RSA modulus/exponent 及 AES key 来自编译内置数组/字符串，不会自动读取更换后的 PEM 或 `aes-256.key`。需要由受控输入更新对应公开参数及密钥材料，再验证一致性；不要把内置测试值投入量产或提交真实密钥。

`sample_efuse` 是另外的通用工具，**不受上述写入开关保护**。其 `bondopt_check()` 对新启用安全启动只检查首个 PKH block 是否非0，不验证全部PKH、实际镜像或恢复能力；通过该检查不等于可安全烧写。

## 固件 AES 与设备 HUK

构建侧 `tools/imgsign/aes-256.key` 是文本 hex 形式的 32-byte FEK/AES-256 key。确需生成新材料时，在授权的新文件路径使用 `openssl rand -hex 32 > <new-key-file>`，避免覆盖原文件。

AXHELIX sample 的流程是：目标芯片固化随机 HUK → `AX_CIPHER_EncryptFek()` 生成该设备的32-byte EFEK → 写 blocks23–30。BL1 的 `get_fek_asset()` 使用 HUK 派生 KEK、解开 EFEK 并创建 FEK Asset，Asset id 通过 `iram_misc_info->secure.fek_id` 传给后级；U-Boot 正常启动期使用该 Asset，FDL 模式有重建逻辑。

HUK 与 EFEK 绑定目标设备，不能直接拷贝其他芯片的 EFEK。先确认芯片是否已经固化 HUK，避免把 sample 的首次固化入口当可重入更新工具。内置材料、EFEK 打印等示例行为须在生产导入时按受控流程处理。技能答复和记录中只保留状态，不展示这些内容。

## 不可逆操作的执行条件

先完成全链签名、软件验签、篡改拒绝及 Download 恢复验证，准备好匹配 PKH 的整套 FDL/启动包。然后根据实际状态形成具体块/位计划，经已有明确授权进入烧写：公开 PKH 与位数配套；若需加密，先建立设备 HUK/EFEK 与构建 FEK 的一致性；最后启用对应安全控制并按规格锁定。顺序需满足当前芯片和工具实现的依赖。

每一步记录写入前状态、预期公开结果及验证结果；异常立即停止后续不可逆步骤。不得为了重试先锁 block 或反复固化 HUK。软件测试通过不能证明 BootROM 已验证 SPL/FDL1；硬件使能后还需专用测试设备验证这些早期阶段。
