# M57 HSM 运行域与诊断

本文件描述 transport、Linux API、多进程、TRNG 和资源约束。密钥持久化与 SHE 见 [Crypto 存储参考](crypto-storage.md)。算法/API 范围见 [FAQ Q19](M57-Security-FAQ.md)，不可从底层 token 能力外推公开 API。

## owner 与初始化

| 运行域 | 初始化/通路 | mailbox（来源快照） |
| --- | --- | --- |
| SBL | `SafetyIsland/driver/secure/hsm_drv.c`，`hsm_init` / `hsm_fw_load` | 1 |
| MCAL | `Crypto_Hsm_Init` → 可选 `Crypto_HsmFirmwareInit` → `Crypto_Hsm_Host_*` → token exchange；加载策略核对 `CRYPTO_FW_LOAD` | 1 |
| U-Boot | `AX_CIPHER_Init` → `Eip130Init`，检查加载与 accepted | 3 |
| OP-TEE | secure-world `eip130_init`；`ax_cipher` 与 `crypto/axera` 共用 transport | 3 |
| Linux kernel | platform probe → ioremap/IRQ/`ce_init` → Crypto API / misc 注册 | CE=2、HSM=4 |
| MSP Cipher | `/dev/ax_cipher` ioctl；由 kernel driver 管理 | 通过 kernel |
| MSP HSM | `AX_HSM_Init` → `AX_Hsm_Host_Init` / mmap → module status / link | 4 |

M57 当前使用 4 个 Mailbox，编号 1–4。SBL/MCAL、U-Boot/TEE 在不同启动阶段交接同号通道。MSP HSM 与 kernel 的通道 4 是协作通路：用户态写映射的 Mailbox，ioctl 交由 kernel 提交并接收结果，不是两个独立 owner。通道数不等于独立密码引擎或独立密钥空间数。

基本流程是 link、确认可写、提交 Command Token、等待轮询或中断、读取 Result Token、校验命令匹配和错误状态。MCAL 支持同步/异步；Linux 使用中断和等待队列。同通道必须统一同步。Safety 某些旧辅助函数接受 1–8，但 link 和 Linux 驱动限制 1–4，不能据此回答为 8 个通道。

证据：MCAL `inc/Crypto_HsmHost.h`、`src/Crypto_HsmHostInit.c`；Linux `drivers/crypto/axera/ax_cipher_adapt.h`、`eip130_drv.c`；U-Boot `drivers/soc/axera/cipher/eip130_drv.h`；TEE `core/drivers/ax_cipher/eip130_drv.h`。

## 故障调查

1. **入口与域**：记录 API、SDK 分支、配置、硬件 revision、最早失败码；读取脱敏状态，不 dump 密钥、KeyBlob 或 token 敏感 payload。
2. **初始化**：区分 `WRITTEN`、`CRC24_OK`、`CHECKS_DONE`、`ACCEPTED`；确认本域加载还是复用固件。只读调查期间不重载固件、reset HSM 或占用其他 owner 通道。
3. **请求/响应**：检查 link、token sequence/identity、result error、timeout 和 fatal status；提交成功不能替代算法结果。
4. **参数与资源**：核对算法/API 组合、key policy、key/IV/nonce 长度、buffer 地址域和生命周期。MCAL job/key element、TEE handle、MSP cipher handle、HSM KeyID、dynamic asset 分别追踪。
5. **清理与回归**：失败路径释放 dynamic asset/context，清零临时明文 key；验证本域已知向量、错误参数、资源用尽、并发和 deinit 行为。复位恢复前确认影响范围。

## 持久化边界

- MCAL `Crypto_PersistedKeyBufferGet` / `Crypto_PersistedKeyRestore` 在 buffer 与 key 数据间转换；普通 PersistKey demo 没有实际 Flash 写入，产品需接存储并验证重启；SHE Demo 已有 Fls 存储适配，见 Crypto 存储参考。
- HSM KeyBlob 可存普通介质，使用前按 policy 导入；TEE REE/RPMB 是另一套持久对象接口。句柄和释放接口不能互换。
- AEAD nonce 唯一性和 tag 校验由调用协议保证；未认证的解密数据不能交给使用者。KEY/RTK/SHE sample 执行前检查永久副作用。

## HUK provisioning 与默认初始化边界

用户纠正并经当前源码核对：MSP `msp/component/hsm/ax_hsm_api.c:AX_HSM_Init()` 中的 `AX_HSM_HukInit(NULL, 0)` 位于 **#if 0** 内，当前不会编译执行。不能把搜索到的调用文本当作有效调用，也不能宣称默认 AX_HSM_Init 会自动烧写 HUK。

MCAL `SafetyIsland/mcal/mcal_drv/Crypto/src/Crypto_Hsm.c:Crypto_Hsm_Init()` 在 HSM 初始化成功、asset 0 查找失败后，仅于 **定义 CRYPTO_HSM_PROVISION_RANDOM_ROOT_KEY** 时执行随机 HUK provisioning。该宏当前默认未定义，不自动初始化 HUK；未定义时返回 asset 查找错误。条件为 #ifdef，定义成 0 仍会进入，应按是否定义判断。

显式调用 `AX_HSM_HukInit(NULL, 0)` 仍有随机 provisioning 能力；指定 key 的接口支持 16/32 Byte，已有 asset 0 时返回。`msp/sample/efuse_key/efuse_key_tool.c:HsmHukWrite()` 可显式调用此接口，不受 EFUSE_WRITE_ENABLE=0 保护。区分默认初始化、可选初始化烧写、显式烧写工具三个场景，不把默认未烧写解释为所有 sample 均无永久副作用。

## eFuse / OTP 密钥材料清单

当前源码涉及 PKH0/1/2、eFuse RTK、wrapped FEK、HSM OTP HUK。PKH 是公钥 Hash 而非私钥；RTK 与 HUK 是不同根密钥，不能根据 RootKey 函数命名混同；FEK 为 256-bit AES key 包装后 40 Byte，仅固件加密需要。所选功能决定哪些材料需要 provisioning，不是每台设备必须全部烧写，也不是三个 PKH 槽都必填。位置见 [eFuse 参考](efuse.md)，启动链具体流程转 sdk-bsp-secure-boot。普通业务密钥、SHE key 的 asset/KeyBlob/持久化路径需单独核实，不一概要求烧 OTP。

## HSM RAM Asset 容量实测

来源：用户提供的 M57 实测截图；用户报告编译测试程序后通过 SSH 在目标设备上完成测试，agent 未复测。

| 单个 Asset 有效载荷大小 | 可同时存储数量 | 有效载荷总容量 |
| --- | --- | --- |
| 16 Byte | 383 个 | 6128 Byte |
| 32 Byte | 287 个 | 9184 Byte |

回答“HSM 能否存储密钥、最多多大空间”时，使用以上数据说明该测试环境中 RAM dynamic asset 的同时驻留容量。Asset 大小影响数量和有效载荷总量；6128/9184 Byte 是对应场景的有效载荷总量，不能等同为固定物理 RAM 大小，也不能从两组数据确定精确管理开销、其他大小的容量或全局最大值。

截图未提供测试程序、芯片 revision、HSM firmware 版本、测试前已有 asset 占用及失败码。其他版本或运行状态下应重新核对。这组结果不代表掉电持久化容量；Flash/eMMC KeyBlob 可以按需导入，受外部存储和软件管理限制；HSM OTP 则遵循独立分配规则。`Hardware.MemorySizeInBytes` 是 SystemInfo 中的硬件内存信息字段，不直接证明可用密钥有效载荷容量；`HSM_KEY_DATA_MAX_SIZE=0x1000` 是软件缓冲区大小。

## Linux Cipher 与 HSM API

比较对象为 MSP `AX_CIPHER_*` 与 `AX_HSM_*`，不是 kernel Crypto API 或 TA API。

| 项目 | Cipher | HSM |
| --- | --- | --- |
| 定位 | 通用密码运算 | 密码运算与密钥资产管理 |
| 密钥 | 应用提供明文 key/RSA 参数 | 明文、dynamic KeyID、static KeyID；支持 KeyBlob 和密钥派生 |
| 调用路径 | /dev/ax_cipher ioctl，kernel 提交，Mailbox 2 | 用户态映射 Mailbox 4 写命令，ioctl 配合 kernel 提交并接收 |
| 算法差别 | AES、DES/3DES、SHA-1/SHA-2、对应 HMAC、RSA、随机数 | 增加 SM4、SM3/HMAC-SM3、CMAC、独立 GCM/CCM AEAD、ECC/SM2/ECDH 等；具体边界按 FAQ Q19 |

static KeyID 是 SDK 持久化管理标识，不是 OTP 槽；`AX_HSM_CreateHandle()` 将对应密钥导入 dynamic asset。HSM 也支持明文 key，能否避免 Linux 应用接触明文取决于实际生成/导入流程。两套均使用硬件能力，不凭接口名字判断性能；HSM 用户态 API 也不自动成为安全世界接口。handle、KeyID、asset 不能跨 API 混用。

证据：`header/external/ax_cipher_api.h`、`ax_hsm_api.h`；`msp/component/cipher/ax_cipher_api.c`；`msp/component/hsm/ax_hsm_api.c:AX_HSM_CreateHandle/AX_HSM_TokenExchange`。

## Linux 多进程

当前源码支持多进程同步调用，同一 Mailbox 可由多个进程串行复用；不需要每进程独立 Mailbox。

- Cipher：各进程分别初始化、打开设备；kernel 的 `g_cipher_mutex` 保护 handle 分配、销毁和运算。handle 表是全局共享的，未按 fd 做隔离；应用只操作自己创建的 handle。用户态 `AX_MutexLock()` 是空实现，多进程同步不依赖它，也不能由此证明同进程所有 API 任意多线程安全。
- HSM：`/ax_hsm_mutex_v1` 命名共享内存保存 mailbox/key 两把锁，使用 `PTHREAD_PROCESS_SHARED`、`PTHREAD_MUTEX_ROBUST`；嵌套顺序 key→mailbox。mailbox 锁覆盖写 token、ioctl、结果接收。需共享同一锁对象、具备 POSIX shm/robust mutex 支持；旧 semaphore 版和当前版不能混用。
- robust mutex 接管退出进程的锁仅恢复锁可用性，不恢复中断命令、文件或缓冲区。全局 reset 会影响其他调用方，不作为接管锁的自动操作。
- 当前实际 `ax_cipher_device.c:ax_cipher_release()` 为空，不宣称异常退出会自动回收 handle/asset；`docs/hsm_asset_lifecycle.md` 描述的方案不能替代当前源码。正常路径显式 DestroyHandle/释放 dynamic asset。各进程共同消耗全局硬件资源。

证据：`msp/component/hsm/ax_hsm_mutex.c`、`README_MUTEX.md`、`ax_hsm_api.c`；Cipher `ax_cipher_adapt.c`；kernel `ax_cipher_ioctl.c`、`ax_cipher_device.c`。这是源码确认，不等同板端多进程压力或异常退出测试通过。

## TRNG 配置时机

| 阶段 | 配置入口和条件 |
| --- | --- |
| OP-TEE 启动 | `service_init(ax_cipher_init_optee)` → `ax_cipher_init()` → `ax_cipher_random_config()` → `ax_cipher_trng_config(0,1,0,8,true)`，Mailbox 3 |
| Safety MCAL 初始化 | `Crypto_Init()` → `Crypto_Hsm_Init()`，在 HSM 初始化、asset 0 检查通过后执行 `Crypto_Hsm_Host_TrngConfig(0,1,0,8,1)`，Mailbox 1；前序失败会提前返回 |
| SPL | `CONFIG_SPL_BUILD` 下首次 `AX_CIPHER_GetRandomNumber()` 时延迟配置；普通 U-Boot 不执行该条件分支 |
| Safety 通用 Cipher | 首次 `AX_CIPHER_GetRandomNumber()` 延迟配置；不等同 SBL 一定调用该入口 |
| Linux MSP Cipher/HSM | 当前无主动 TRNG Configure 调用，通常复用前序配置；头文件 token 定义不能证明实际配置 |
| OP-TEE reset | `ax_cipher_reset_optee()` reset 后重新 `ax_cipher_random_config()` |

参数依次为 AutoSeed=0、SampleCycles=1、SampleDiv=0、NoiseBlocks=8、fReseed=TRUE；配置成功后 TEE 的 trng_configed 避免重复配置。TRNG 配置与 HSM firmware 加载是两步，不是每个 Linux 进程 Init 都配置，也不称为仅一个阶段配置。

证据：TEE `core/drivers/ax_cipher/ax_cipher_optee.c`、`ax_cipher_api.c`；MCAL `src/Crypto_Hsm.c`、`Crypto_HsmHost.c`；U-Boot `drivers/soc/axera/cipher/ax_cipher_api.c`；Safety `driver/cipher/ax_cipher_api.c`。
