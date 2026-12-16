# M57 Secure Debug：用户验证反馈

本参考记录在 demo_nor_nand 工作区进行的只读问答及用户确认。寄存器、调用和默认值来自源码核对；BondOpt0 bit 21 的访问控制语义由用户明确补充，尚未独立核对芯片手册或硬件。用户确认不等同于硬件测试通过。

## 控制范围与永久关闭

支持 USB、EMAC0（Safety）、EMAC1（Main）、UART0、UART1、CAN6、JTAG。见 `SafetyIsland/driver/include/secure_debug.h`、`msp/sample/secure_debug/debug_config.mk`。

USB 总关闭为 BondOpt0（block 14）bit 10，USB Download 单独关闭为 BondOpt1（block 64）bit 9。`SafetyIsland/sbl/board/board.c:get_efuse_opt()` 将两者 OR 为 USB_DOWNLOAD_DISABLE；`sbl/main.c:download()` 在初始化 USB 通道前检查并返回。因此永久关闭 USB 后也无法通过 USB 下载，认证授权不能覆盖永久关闭位。USB 总关闭掩码为 0x00000400；读取 block 14 并确认 revision、锁定状态和恢复方案后，按目标接口向 bit 10 编程，再读回并重启验证。无需为关闭 USB 额外锁定共享的整个 block 14。按 revision、分配表和具体授权制定烧写方案，问答不自动执行烧写。

## 量产默认关闭、维护认证放开

以 demo_nor_nand 为例：

- `build/platforms/axera/demo_nor_nand/config.mk` 保持 SUPPORT_OPTEE=TRUE、SECURE_BOOT=TRUE，启用 SECURE_DEBUG=TRUE；当前基线前两者已启用、后者为 FALSE。
- SBL 实际配置头中的 USB_DEBUG_ENABLE、UART0_DEBUG_ENABLE、UART1_DEBUG_ENABLE、JTAG_DEBUG_ENABLE 设为 0。普通构建用 `SafetyIsland/board/include/sbl/sbl_demo.h`，BUILD_SAFETY_DEBUG=TRUE 则用 debug_sbl_demo.h。`sbl/boot/boot.c:secure_debug_int()` 将默认位与授权位 OR，默认开启不能用动态 FALSE 关闭。
- 这四个口的永久关闭位保持未烧写，量产 metadata 主备中不保留有效放行授权。重新构建并部署相关启动镜像和 rootfs。
- 维护时使用与 TA 验签公钥匹配的私钥，按 `msp/sample/secure_debug/Makefile` 将配置补齐 4096 Byte 后拼接 RSA-SHA256 签名，生成 debug_config_signed.mk；配置四项 TRUE、DEBUG_ENABLE_TIMES 为有限正数。-1 表示永久有效，0 表示后续启动不放行。
- 保留可执行授权操作的维护入口，例如受控以太网服务。设备执行 `sample_secure_debug debug_config_signed.mk`，以 `sample_secure_debug -d` 读状态；重启让跨阶段初始化完整生效。
- CA 写 ota_metadata 与 ota_metadata_bak，保留 S90secure-debug 更新链路。SBL 和 rootfs 都处理计数，不能把配置值直接当作精确维护启动次数。提前结束维护可导入四项 FALSE、次数 0 的签名配置并重启；FALSE 不会立即关闭本次运行中的接口。

## 立即生效与寄存器访问权限

`boot/optee/optee_os-3.21.0/ta/secure_debug/entry.c:secure_debug_config()` 验签后立即对 TRUE 项调用 TEE_Secure_Debug_Set_Status。core driver 将安全 gate 写为 0，随后 CA 才持久化授权。寄存器放开与完整接口可用需要分别判断。

| 接口 | Safety Sec Glb 地址 |
| --- | --- |
| USB | 0x00558468 |
| UART0 | 0x00558474 |
| UART1 | 0x00558478 |
| JTAG | 0x00558480 |

源自 `SafetyIsland/board/include/m57_chip_reg.h`：SAFETY_SEC_GLB1=0x00558000，各寄存器偏移为 0x468/0x474/0x478/0x480。0 表示放开，非 0 表示关闭。

**访问权限取决于 eFuse BondOpt0（block 14）bit 21 的 sec 位（用户补充）：**

- sec=0：Linux 普通世界仍可访问 Safety Sec Glb，不能仅凭名字中的 Sec 或 OP-TEE 的 MEM_AREA_IO_SEC 映射断言普通世界不可访问。
- sec=1：Safety Sec Glb 限安全世界访问，Linux 普通世界应走 CA→OP-TEE TA；不能用普通世界直接 MMIO 替代。
- sec 位控制寄存器访问权限，与 USB/JTAG/UART 的永久关闭位是不同控制项；置 sec=1 不等于永久关闭这些接口。

在具有访问权限且已获授权的场景，Safety 可用 secure_debug_set_status(dev, DEBUG_ENABLE)，Linux sec=0 时也可通过适当 MMIO 路径写对应寄存器为 0。Linux 具体映射工具是否允许访问还受内核映射策略约束。直接改 gate 不提供签名授权验证、metadata 持久化或驱动初始化，不自动成为跨重启维护方案；eFuse 永久关闭的接口仍不能恢复。

JTAG gate 当即放开后的连接仍需实际验证。USB/UART 还取决于时钟、复位、驱动和 console：`boot/uboot/u-boot-2022.10/arch/arm/mach-axera/m57/common.c:fd_system_debug()` 会禁用 USB/UART1 DT 节点；ATF/TEE 可能已跳过 console 注册。仅写 gate 不补做这些步骤，完整放行优先导入有效授权后重启。状态 dump 不能代替连接、枚举或收发验证。
