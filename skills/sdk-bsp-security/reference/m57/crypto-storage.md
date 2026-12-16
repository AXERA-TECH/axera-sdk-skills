# M57 Crypto 密钥存储与 SHE

来源：用户逐题确认的密钥存储、SHE 和 OP-TEE 问答，按当前 m57h_trunk 源码核对。下述为源码确认；仅 HSM RAM 容量另有用户实测，见 [HSM 参考](hsm-runtime.md)。路径相对于 SDK 根目录。

## MCAL 普通密钥存储

- `Crypto_KeyElementSet()` 的 key material（element ID 1）经 `Crypto_Hsm_LoadKey()` 包装后，存入 key element RAM；IV、seed 等元素需分别判断，不能统一说全部加密。
- 当前生效的 `Crypto_Hsm_Host_AesWrap()` 在 `Crypto_HsmHost.c` 中使用 HUK 派生的 KEK 做 AES-ECB；标准 Wrap token 分支在 `#if 0`。实现只对完整 16 Byte 块加密，尾部保持复制值，不能宣称任意长度均完整加密。
- 使用时 `Crypto_Hsm_Host_WrapKeyLoad()` 解包并导入 HSM asset，asset ID 是运行时标识，不能作为跨重启存储内容。
- `Crypto_PersistedKeyBufferGet()` / `Crypto_PersistedKeyRestore()` 按 `bCryptoKeyElementPersist` 导出/恢复元素，包含实际长度、密文长度和配置容量内的数据。普通 `Crypto_PersistKey_Test()` 的 Flash 写入只有注释，需产品接入介质读写并验证重启。
- 证据：`SafetyIsland/mcal/mcal_drv/Crypto/src/Crypto.c`、`Crypto_Hsm.c`、`Crypto_HsmHost.c`；`SafetyIsland/mcal/mcal_example/examples/Demo/Crypto_Demo.c`。

## MCAL SHE

### 接口和协议

`Crypto_Init()` 在 HSM 初始化成功后调用 `Crypto_She_Init()`，加载配置并尝试恢复持久化槽。接口见 `mcal_drv/Crypto/inc/Crypto_She.h`：

| 接口 | 用途 |
| --- | --- |
| `Crypto_SheGetUid()` | 从 eFuse block 0/1 读取 UID 并补零为 15 Byte |
| `Crypto_SheLoadKey()` | 接收 M1/M2/M3，更新密钥并生成 M4/M5 |
| `Crypto_SheGetStatus()` | 查询 Counter、FID、有效状态及槽信息 |
| `Crypto_SheEraseKey()` | 删除槽内容；当前禁止删除 MASTER_ECU_KEY |

`Crypto_SheLoadKey()` 校验 UID 和认证来源，派生 K1/K2，验证 M3 CMAC、解密 M2，解析新密钥、Counter、FID；有效槽要求 Counter 递增；派生 K3/K4 并生成 M4/M5。包装后的密钥绑定到 Crypto Key，后续通过 `Crypto_ProcessJob()` 使用。普通 `Crypto_KeyElementSet()` 禁止覆盖 SHE 管理槽的 key material。

### 当前生成配置

`SafetyIsland/mcal/mcal_config/generated/src/Crypto_She_Cfg.c`：

| SHE 槽 | MCAL Key | 持久化 |
| --- | --- | --- |
| MASTER_ECU_KEY | CryptoKey_5 | 是 |
| KEY_1 | CryptoKey_6 | 是 |
| KEY_2 | CryptoKey_7 | 是 |
| RAM_KEY | CryptoKey_8 | 否 |

密钥为 16 Byte。以上槽以 MASTER_ECU_KEY 为认证来源；初始 MASTER 槽无效时允许配置的 bootstrap 规则。头文件定义更多 ID，不代表当前配置了所有槽。修改生成配置时同步核对 `SafetyIsland/mcal/plugins/Crypto/generate/` 模板，避免重新生成覆盖。

### SHE 持久化与边界

- `Crypto_SheStorageIf.h` 抽象存储；Demo 的 `Crypto_She_Storage.c` 已调用 `Fls_Read/Write/Erase`，与普通 PersistKey Demo 的 Flash 注释区别对待。
- Blob 保存包装密钥、Counter、FID 等，并有 MAC；A/B 双副本每份 Blob 为 1 KB，副本间距按 Flash sector 适配，默认基址 `FLS_TOTAL_SIZE - 2 MB`。产品需预留区域并保证 Fls 初始化。
- 可选 `bEnableRollbackProtection` 使用 HSM OTP 单调计数器防旧 Blob 回灌；当前配置 FALSE。协议中的 key Counter 检查和存储防回滚分开判断。
- FID 当前被解析并保存，不据此宣称所有属性策略均执行或完整 SHE 命令集已实现。
- `Crypto_Demo.c:Crypto_SHE_Test()` 包含 M1–M5、槽查询、Crypto Job CMAC 和删除测试，会更新密钥及 Flash；问答时不自动运行。
- 证据：`mcal_drv/Crypto/src/Crypto_She.c`；`mcal_config/generated/include/Crypto_She_Cfg.h`；`mcal_example/examples/Demo/Crypto_She_Storage.c`，均在 `SafetyIsland/mcal/` 下。

## OP-TEE 安全存储密钥

TA 可用 `TEE_CreatePersistentObject()`、`TEE_OpenPersistentObject()`、`TEE_ReadObjectData()`、`TEE_WriteObjectData()`、`TEE_CloseObject()`、`TEE_CloseAndDeletePersistentObject1()` 保存和管理密钥。可保存原始数据，也可持久化含密钥属性的对象；对象按 TA UUID 隔离。SSK、TSK、FEK 的存储保护与 HSM dynamic asset 是不同机制。

| 后端 | 当前基线行为 |
| --- | --- |
| REE FS | 默认 `CFG_REE_FS=y`、`CFG_RPMB_FS=n`；通过 tee-supplicant 将密文保存到 Linux 文件系统，指南目录 `/data/tee`；提供机密性和完整性，单独使用不能等同可靠防回滚 |
| RPMB FS | `demo_nor_emmc` 选择 m57_emmc flavor，强制 REE FS=n、RPMB FS=y，并启用 RPMB_WRITE_KEY；需 eMMC RPMB 及相应 provisioning，不能套用于 NOR+NAND |

持久化容量由后端及对象管理开销决定，不占用 HSM RAM Asset 同时驻留额度。`msp/sample/optee/optee_sec_storage` 的 `sample_optee_sec_storage` 演示创建、读取、删除；read_raw_object 会将明文返回 Linux。要求密钥留在安全世界时，TA 应在内部使用密钥并只返回运算结果，同时限制调用权限；不能直接把 sample 当作密钥不可导出方案。

证据：`boot/optee/Makefile`；OP-TEE `mk/config.mk`、`core/arch/arm/plat-axera/conf.mk`、`core/tee/tee_fs_key_manager.c`；sample 的 `ta/secure_storage_ta.c`。OP-TEE 基线版本 3.21.0。
