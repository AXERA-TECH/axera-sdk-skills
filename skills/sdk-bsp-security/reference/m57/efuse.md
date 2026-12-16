# M57 eFuse：容量、接口与 sample/cmd

按目标工作区当前源码核对。本文纠正 FAQ 快照 Q23 的旧 Linux ioctl/ATF-SMC 路径和 Protect 语义；FAQ 保持原始快照，冲突处以本文及目标源码为准。

## 容量与分配

128 个 32-bit block，共 4096 bit = 512 Byte；EFSC0 为 0–63，EFSC1 为 64–127。依据 kernel `drivers/nvmem/ax-efuse.c` 的边界与 word_size。

| Block | 大小 | 参考用途 |
| --- | --- | --- |
| 0–5 | 24 Byte | 出厂区，其中 0–1 为 UID |
| 6–13 | 32 Byte | rollback：sbl/rtos/spl/atf/optee/uboot/kernel/rootfs 依次各占一个 block |
| 14 | 4 Byte | BondOpt0 |
| 15–22 | 32 Byte | Root Key（RTK） |
| 23–30 | 32 Byte | PKH2 |
| 31 | 4 Byte | block 0–30 锁位 |
| 32–63 | 128 Byte | HSM OTP |
| 64 | 4 Byte | BondOpt1 |
| 65–74 | 40 Byte | FEK：256-bit AES key 包装后为 320 bit |
| 75–82 | 32 Byte | PKH0 |
| 83–90 | 32 Byte | PKH1 |
| 91–123 | 132 Byte | 用户区，1056 bit |
| 124–125 | 8 Byte | 出厂区 |
| 126–127 | 8 Byte | block 64–125 锁位 |

源码可确认 rollback、BondOpt、RTK、PKH 和 FEK 的上述位置；核对 `boot/uboot/u-boot-2022.10/drivers/soc/axera/rollback.c`、`msp/sample/efuse_key/efuse_key_tool.c` 的 block 定义。总容量不等于用户可用容量。

完整参考规划另含：0–5/124–125 出厂区、31/126–127 锁位区、32–63 HSM OTP、91–123 用户区（132 Byte）。来源为同环境 secure-boot skill 的《58 - AX EFUSE使用说明》，但正文标注 AX637；应明确此来源边界，不能作为未经芯片 revision 确认的 M57 烧写授权。

## 三个运行域

| 层 | API | 当前实现 |
| --- | --- | --- |
| Safety 通用 driver | efuse_init/read/write/lock/protect/deinit，protect 带 enable | `SafetyIsland/driver/include/efuse_drv.h`、`driver/efuse/efuse_drv.c`；直接 EFSC 寄存器。write/lock 的实现受 EFSC_WRITE_ENABLE 控制 |
| Safety MCAL | Efuse_Init/Read/Write/Lock | `SafetyIsland/mcal/mcal_drv/Efuse/inc/Efuse.h`、`src/Efuse.c`；CDD/MCAL 接口，Std_ReturnType；当前未公开 Efuse_Protect |
| Linux 应用 MSP | AX_EFUSE_Init/Deinit/Read/Write/Lock/Protect | `header/external/ax_efuse_api.h`、`msp/component/efuse/ax_efuse.c`；Init/Deinit 仅返回成功；Read 走 nvmem 文件；Write/Lock/Protect 走 TEEC_InvokeCommand |
| Linux kernel | nvmem provider reg_read | `kernel/linux/linux-6.1.83/drivers/nvmem/ax-efuse.c`；直接读 shadow，当前没有 reg_write、misc ioctl 或 ATF-SMC 写入通路 |
| OP-TEE user TA | TEE_Efuse_Read/Write/Lock/Protect | `lib/libutee/tee_api.c`、`include/tee_internal_api.h`；经 _utee_efuse_* syscall 到 core ax_efuse_*；Protect 带 enable |
| OP-TEE core | ax_efuse_init/deinit/read/write/lock/protect | `core/drivers/ax_efuse.c`；Secure World 映射并操作 EFSC 寄存器，TEE_Result |
| OP-TEE PTA | PTA_CMD_EFUSE_READ/WRITE/LOCK/PROTECT | `core/pta/efuse.c`、`lib/libutee/include/pta_efuse.h`；UUID 与 MSP EFUSE_UUID 对应，命令 0/1/2/3；直接调用 core driver |

Linux MSP Read 当前文件为 `/sys/bus/nvmem/devices/ax-efuse0/nvmem`，按 blk*4 偏移读 4 Byte。MSP 写操作建立 TEEC session 调用 efuse PTA，不是调用用户 TA 的 TEE_Efuse_* 包装，也不应笼统写成经 ATF。

OP-TEE 构建核对 CFG_AXERA_EFUSE 与 CFG_EFUSE_PTA。接口存在不意味着 CPU 可读 HSM OTP 或已保护 Root Key；硬件权限仍约束各域。跨域并发不能只凭 MSP 的进程内 pthread mutex 推断已被全局串行化。

## Lock 与 Protect

- Write 对物理 eFuse 编程；Lock 通过 _efuse_write 烧写永久锁定位，不能恢复。
- Safety efuse_protect / TEE ax_efuse_protect 对 PORT_EN_SET/CLR 写寄存器，支持 enable=1/0。不能直接认定为永久烧写，访问效果及复位保持性需对照硬件规范。
- Linux AX_EFUSE_Protect 只传 blk，PTA 固定调用 ax_efuse_protect(blk, 1)，没有暴露取消保护参数。
- eFuse 各层以 block 编号操作；nvmem 文件使用 byte offset；类型与错误码各异，不直接混用指针或返回值。

## Sample 与命令入口

### U-Boot

- `cmd/ax_efuse.c`：`ax_efuse read <blk> [count]`、`write <blk> <value>`、`lock <blk>`、`dump [start [count]]`。CONFIG_CMD_AX_EFUSE 依赖 AX_EFUSE。只读示例 `ax_efuse read 0 2`；没有 protect 子命令。
- `cmd/optee_efuse.c`：`optee_efuse read <blk>`、`write <blk> <value>`、`lock <blk>`、`protect <blk>`。CONFIG_CMD_OPTEE_EFUSE 依赖 OPTEE；通过 TEE session 调用 eFuse PTA。block 十进制，写入 value 十六进制。只读示例 `optee_efuse read 0`。
- `cmd/ax_efuse_key.c`：CONFIG_CMD_AX_EFUSE_KEY，提供 pubkey/rootkey/aeskey/hsmhuk provisioning。`pubkey <key_idx> <addr> <size>` 的 addr 指向内存中的大端 RSA N||E，不是 PEM 文件路径；与 Linux sample 参数不能混用。启动链密钥烧写具体流程转 sdk-bsp-secure-boot。

### Linux

- `msp/sample/efuse/sample_efuse.c`，动态程序 `sample_efuse`，静态程序 `sample_efuse_s`。只读示例 `./sample_efuse -r 0`、`./sample_efuse -c`；另有 `-d` 全量读取、`-w <blk> <data>`、`-l <blk>`、`-p <blk>`、`-u`。
- `-u` 读取 block 4，为零时写入 1，不能作为只读自检；dump 输出需按实际区域处理敏感数据。
- `msp/sample/efuse_key/efuse_key_tool.c`，动态程序 `sample_efuse_key`，静态程序 `sample_efuse_key_s`。提供 `pubkey <idx> <pubkey_pem_file>`、`rootkey <random/static>`、`aeskey`、`hsmhuk <random/static>`。EFUSE_WRITE_ENABLE 默认 0 不能证明整个工具只读：HsmHukWrite 仍直接调用 AX_HSM_HukInit，不受此宏保护。不要运行以验证帮助或当 dry-run。

### Safety

- 通用 driver sample：`SafetyIsland/cv_demo/case_security/sample_efuse.c` 的 `efuse_test()`；`case_security.c` 需 SUPPORT_EFUSE_TEST，`sample_demo/main.c` 注册需 SUPPORT_TEST_CASE_SECURITY。不是已证实的独立 eFuse shell 命令。默认执行 read test，遍历 128 block 并打印。写读、重复写、写锁、Protect、dual-bit 测试分别受 EFUSE_WRITE_READ_TEST / EFUSE_WRITE_TWICE_TEST / EFUSE_WRITE_LOCK_TEST / EFUSE_PROTECT_TEST / EFUSE_DUALBIT_CHECK_TEST 控制，当前文件中均注释；Protect 测试本身也先写数据。
- MCAL Demo：`SafetyIsland/mcal/mcal_example/examples/Demo/Efuse_Demo.c` 的 `Efuse_Demo()`，由 Mcal_Demo.c 的 SUPPORT_TEST_CASE_CDD_EFUSE 分支调用。默认读 0–127，EFUSE_READ_DEBUG 控制值打印。EFUSE_WRITE_TEST 启用后先写 block 10=0x5a5a5a5a 和 block 70=0xa5a5a5a5；分别落在 OP-TEE rollback 和 FEK 区，不能原样作为用户区写测试。

上述是源码入口及语法核对，不代表目标镜像已编入命令或硬件测试通过；write/lock/provisioning 示例不自动执行。
