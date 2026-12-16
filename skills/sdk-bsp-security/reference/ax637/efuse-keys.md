# AX637 ONLY_NAND eFuse 密钥烧写

基线及证据等级见 [平台入口](../../platforms/ax637.md)。本节记录用户确认的工具与注意事项；完整启动链、密钥选择和 provisioning 同时使用 sdk-bsp-secure-boot。以下命令仅用于解释流程，不代表授权执行不可逆写入。

## 密钥用途及工具槽位

| 对象 | 用途 | 当前工具位置 |
| --- | --- | --- |
| PKH | RSA 公钥结构的 SHA-256，安全启动校验使用 | slot0 block75–82；slot1 83–90；slot2 23–30 |
| RTK | 256-bit Root Key，用于封装 FEK | block15–22；烧写后设置 BondOption0 block14 bit15 |
| FEK | AES-256 固件加密密钥经 RTK 封装为 40 字节 | block65–74 |
| HUK | HSM 硬件唯一密钥 | AX_HSM_HukInit provisioning 接口；不按普通 eFuse block 直接写 |

按功能选择所需密钥：签名启动涉及 PKH，固件加密涉及 RTK/FEK，HUK 按 HSM 密钥保护需求配置。表来自当前 AX637 工具源码，不能据此推广完整 M57 eFuse map。

## Linux sample

入口 `msp/sample/efuse_key/efuse_key_tool.c` 和同目录 README.md，产物 sample_efuse_key（动态库）或 sample_efuse_key_s（静态库）。目标板需匹配的 MSP 库及 eFuse/SYS/HSM 驱动。

```bash
./sample_efuse_key pubkey 0 ./public.pem
./sample_efuse_key rootkey random
./sample_efuse_key aeskey
./sample_efuse_key hsmhuk random
```

- 源码默认 EFUSE_WRITE_ENABLE=0：pubkey/rootkey/aeskey 仅计算打印；改为 1 并重新编译才会写入并锁定 block。aeskey 即使为 0 仍要求芯片已有 RTK。
- hsmhuk 不受该宏控制，调用即尝试实际初始化。已初始化时报告 HSM huk already programmed。
- pubkey 输入 PEM RSA-2048/3072 公钥，当前按指数 65537 组装公钥结构再计算摘要；不是对 PEM 文件原始内容直接求 SHA-256，更不是烧写私钥。
- rootkey random 使用 HSM 随机数生成 RTK；写入并锁定后设置 bit15，已设置则拒绝再次烧写。
- aeskey 使用源码固定 AES 测试值，需替换为产品 FEK，与固件加密密钥匹配；static RTK/HUK 也是测试值。量产不得沿用固定测试密钥。
- sample 会打印密钥/封装数据，量产实现需去除敏感输出。

## U-Boot 命令

使能 CONFIG_AX_CIPHER、CONFIG_AX_EFUSE、CONFIG_CMD_AX_EFUSE_KEY；最后一项没有默认 y。已有 ax_efuse 命令不证明 ax_efuse_key 存在。命令不要求 OP-TEE。

```text
ax_efuse_key pubkey <key_idx> <addr> <size>
ax_efuse_key rootkey random
ax_efuse_key rootkey static <addr>
ax_efuse_key aeskey <addr>
ax_efuse_key hsmhuk random
ax_efuse_key hsmhuk static <addr> [size]
```

RAM 输入：pubkey 为大端 N || E 字节（不是 PEM）；rootkey static 和 aeskey 为 32 字节明文密钥；HUK static 支持 16/32 字节，默认 32。命令实现位于 `boot/uboot/u-boot-2022.10/cmd/ax_efuse_key.c`，开关见 cmd/Kconfig。

## 顺序和适用条件

先确认目标槽位、锁定状态及产品密钥方案。固件加密必须先 RTK 后 FEK，FEK 封装结果与芯片 RTK 配套；PKH 验证完成后再配置相应 PKH 选择、Secure Boot/加密使能位。烧写密钥与开启启动安全策略是不同操作。

ONLY_NAND 的 SBL 已内嵌 HSM 固件，不因使用这些密钥命令新增 hsm 分区。Linux 内核当前 ax-efuse.c 有直接 write/lock/protect ioctl；release 的 MSP 库为预编译产物，未核对其完整内部调用，不能从内核入口推定任意环境下 sample 都可成功写入。以目标库、芯片安全状态和驱动实际返回为准。
