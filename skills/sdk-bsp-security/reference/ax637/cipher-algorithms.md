# AX637 Linux Cipher 算法边界

适用 ax637_demo_only_nand，基线及证据等级见 [平台入口](../../platforms/ax637.md)。回答对象为 MSP 用户态 AX_CIPHER API，区别于 kernel Crypto API、AX_HSM API 和 OP-TEE 内部算法。

## 当前接口及 sample 覆盖

| 类型 | 算法/模式 | 证据边界 |
| --- | --- | --- |
| 对称密码 | AES ECB/CBC/CTR/ICM | ECB/CBC/CTR sample 覆盖 128/192/256-bit；ICM sample 为 128-bit 向量，其余组合需另行验证 |
| 对称密码 | DES、3DES 的 ECB/CBC | sample_des.c |
| 摘要 | SHA-1、SHA-224/256/384/512 | sample_hash.c |
| MAC | HMAC-SHA-1、HMAC-SHA-224/256/384/512 | sample_hash.c |
| RSA 签名/验签 | PKCS#1 v1.5、PSS，SHA-1/SHA-2 | sample_rsa.c；具体长度与 padding 组合按接口及向量核对 |
| RSA 加解密 | NoPadding、PKCS#1 v1.5 | sample_rsa.c |
| 随机数 | TRNG | sample_trng.c；还需 HSM 固件和 TRNG 初始化正常 |

当前 release 的 MSP 实现为预编译库，公开头文件位于 msp/out/include，示例位于 msp/sample/cipher；不能声称已审阅 msp/component/cipher 的完整实现。证据为头文件、sample 调用和内核驱动，不等于所有组合均经板端测试。

## 回答边界

- 算法枚举不能独立证明 API 可用。GCM/CCM/XTS/F8 等枚举不能直接列为当前 AX_CIPHER 已支持；AEAD 还需确认 AAD、tag 参数及处理路径。
- 同理，CMAC 枚举不能独立证明 CMAC 接口可用；当前已核对入口中没有 SM3/SM4/ECC 的支持依据。
- 启用 OP-TEE 不自动扩展 AX_CIPHER 的算法集合；HSM 硬件能力也不能替代用户 API 证据。

定位 `msp/out/include/ax_cipher_api.h` 及相关类型头、`msp/sample/cipher/sample_{aes,des,hash,rsa,trng}.c`，内核侧查 `kernel/linux/linux-6.1.83/drivers/crypto/axera/`。板端以 sample_cipher 的具体算法结果和新增已知向量验证，保留错误码和未覆盖组合。
