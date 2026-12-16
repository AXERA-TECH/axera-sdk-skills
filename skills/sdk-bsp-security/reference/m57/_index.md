# M57 Security 参考文档索引

| 问题 | 按需读取 |
| --- | --- |
| 功能范围、平台开关 | [FAQ Q1–Q2](M57-Security-FAQ.md#范围与配置) |
| OP-TEE、CA/TA、日志 | [FAQ Q3–Q5](M57-Security-FAQ.md#tee-与可信应用) |
| Secure Debug、量产与维护授权、立即生效、Sec Glb 访问权限 | [Secure Debug 反馈核对](secure-debug.md)；[FAQ Q6–Q9](M57-Security-FAQ.md#secure-debug) |
| Firewall 默认配置、region 重叠、Firewall_1/Crypto、Sema、GPIO Secure 寄存器 | [Firewall 反馈核对](firewall.md) |
| 安全外设、登录面、SELinux | [FAQ Q10–Q14](M57-Security-FAQ.md#firewall安全外设与系统访问) |
| REE/RPMB、安全存储、模型、FDE、日志加密 | [FAQ Q15–Q22](M57-Security-FAQ.md#安全存储hsm-与数据保护) |
| MCAL 密钥存储、SHE、OP-TEE 密钥持久化与 sample | [Crypto 存储参考](crypto-storage.md) |
| Crypto API、算法/模式、配置与 sample | FAQ Q19 的「不同 Crypto API 的算法类型对照」 |
| HSM Mailbox、Linux Cipher/HSM 区别、多进程、TRNG、RAM 容量、HUK 初始化 | [HSM 运行域参考](hsm-runtime.md) |
| eFuse 容量规划、跨域接口、Lock/Protect、U-Boot/Linux/Safety sample 与 cmd | [eFuse 当前源码核对](efuse.md)（优先于旧 FAQ Q23 的 ioctl/SMC 描述） |
| eFuse、Download 关闭、Anti-Rollback、生命周期 | [FAQ Q23–Q28](M57-Security-FAQ.md#efuseanti-rollback-与生命周期) |

## 来源与时效

- 随包资料：[M57 Security FAQ](M57-Security-FAQ.md)，对应 2026-10-16 的 SDK 文档快照（来源版本 3）；可离线查阅。
- FAQ 原文 SHA-256：`457e38ab4dd47c7ffa74aabee7739320161259af8f08fcb1a4104b3afe2f5c35`。
- HSM 运行域参考根据同工作区 `docs/internal/domain/security/cipher-hsm.md` 提炼；Crypto API 支持范围以 FAQ Q19 和目标源码分发为准。
- 快照的源码路径均相对于 SDK 根目录。它们用于导航，不证明其他 SDK 分支、硬件 revision 或配置有相同能力。
- 优先级：目标工作区当前源码与构建配置 → 芯片版本对应手册/量产规范 → 本包快照。文档与源码冲突时记录差异，不静默套用快照数值。
- FAQ 内 `docs/internal/domain/security/*.md` 是原 SDK 的扩展阅读路径；独立安装本 skill 时可以不存在，不把它们当作包内资源。必要事实已纳入 FAQ；缺少源码或配套规范时明确未核实项。
