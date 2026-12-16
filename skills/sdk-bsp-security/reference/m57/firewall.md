# M57 Firewall：默认配置与重叠规则

记录 demo_nor_nand 问答的用户确认与补充。地址和调用路径来自当前 SDK 源码；同一 Firewall 的重叠允许语义由用户明确说明，尚未独立进行硬件测试。

## 同一 Firewall 的 region 合并语义

同一 Firewall 上，一个地址命中多个 region 时，只要其中有一个 region 允许该 master 的相应访问，该访问就被允许。按允许规则取并集解释，不能推测为编号优先、后配置覆盖或 deny 优先。该规则限定同一 Firewall，不将不同硬件 Firewall 的串联检查解释为允许取并集。

因此 Firewall_0 的 Safety 全范围、Firewall_2 的 Main 全范围零允许掩码 region 用于保护其余未获显式放行的地址；它们不会覆盖其他 region 的允许规则。安全属性和读写权限仍需按实际事务检查。

## demo_nor_nand 静态与运行时配置

### ATF：DDR P01/P234

`boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/m57_bl31_setup.c:bl31_platform_setup()` 调用 firewall_config、secure_master_init 和 secure_slave_init。

`drivers/firewall/firewall.c:fw_region` 同时配置 P01/P234：

| Region | 包含末地址的范围 | 允许 |
| --- | --- | --- |
| 0 | 0x100104000–0x100143FFF，ATF 256 KiB | CA55、Safety CE 读写，不忽略安全属性 |
| 1，OPTEE_BOOT | 0x104000000–0x104BFFFFF，TEE 私有 12 MiB | CA55、Safety CE 读写，不忽略安全属性 |
| 2 | 0x106200000–0x1065FFFFF，Safety 4 MiB | mask 0xA00FEE：Safety 相关 master、Main eMMC、Flash DMA_PER 读写，对允许 master 忽略安全属性 |

OP-TEE 默认预留 16 MiB，末尾 4 MiB shared memory 不属于上表的 TEE 私有保护区。具体值来自 `include/platform_def.h` 和 `boot/atf/Makefile` 的 OPTEE_RESERVED_SIZE 默认值；其他产品配置需重新解析。不能把 CA55 master 允许等同于普通世界允许。

### Safety MCAL：Firewall_0/2

默认表为 `SafetyIsland/mcal/mcal_config/generated/src/Firewall_PBcfg.c:Firewall_RegionConfig`。`mcal_example/examples/Demo/config.mak` 的 SUPPORT_TEST_CASE_DEMO_FW=TRUE，Firewall_Demo() 先初始化，Firewall_Demo_Process() 等 Main IPC heartbeat ready 后才使能。

- Firewall_0（Main→Safety）：显式放行 CA55 对 IRAM、CE/mailbox/spinlock/eFuse、FCU、timestamp/GZIP 的读写，对 GLB AON/chipmode 的只读；Safety Sec Glb 项允许 CA55 读写且保留安全属性检查；另放行 Main eMMC 对 0x00200000–0x004BFFFF 的读写。region 7 用 0x00000000–0x03FFFFFF、允许掩码 0 覆盖其余 Safety 地址。
- Firewall_2（Safety→Main）：放行 Safety CE/GZIP 对 DDR 的 0x100000000–0x105FFFFFF 和 0x106600000–0x2FFFFFFFF；放行 R5F0/1 对 DDR Firewall、部分 common/CPU/PMU 和 Flash 子系统寄存器。region 5 用 0x04000000–0x0FFFFFFF、允许掩码 0 覆盖其余 Main 地址。
- 区域按 4 KiB 粒度配置，展示物理范围时将 start/end block 转回完整页面；详细 master、读写和 ignore-prot 掩码以生成表为准。

### Firewall_1 与 Sema

用户补充：上述通用默认配置未使能 Firewall_1 和 Sema。不能因此断言整个启动后它们始终未使能，必须检查 Crypto 等运行时路径。

- Firewall_1：MCAL Crypto 可用于保护仅允许 HSM 访问的密钥缓冲区。当前 `mcal_drv/Crypto/src/Crypto_Hsm.c:Crypto_Hsm_Init()` 在 Crypto_HsmInit 成功且 CRYPTO_CDD_DRV_FW_SUPPORT=STD_ON 时调用 Crypto_Hsm_SecureBuffer_FirewallInit()，配置 FIREWALL_1 **region 3**，仅允许 SAFETY_CE（HSM）master 读写，并调用 Firewall_Init/Enable。函数头注释写 region 0，与当前结构字段 region 3 不一致，回答使用实际字段。
- 缓冲区 `Crypto_HsmHost.c:Crypto_Hsm_SecureBuffer` 为 4096 Byte、4096 对齐，放在 .crypto_hsm_protected_bss；区域物理地址通过 Mcal_Virt2PhyAddr 取得，不写死地址。区分通用静态表与 Crypto 运行期的专用保护；不把“可能临时保护”推断成源码已经有自动撤销逻辑或固定持续时间。
- Sema：`mcal_drv/FW/src/Firewall.c` 有 Sema_Enable 和 Sema_RegionConfig；本次在 SafetyIsland 的 C 源码搜索仅找到定义，未找到调用。记录为当前默认未使能，不凭接口存在宣称已启用。

### OP-TEE / Linux

OP-TEE `core/drivers/ax_firewall.c` 初始化映射/master 表并提供 firewall_set_region/firewall_del_region；初始化本身未额外安装静态 region 表。Linux 当前没有发现这套 AXI Firewall 的运行时配置驱动。它与 iptables/nftables、Secure Debug gate 为不同机制。

本参考确认源码配置和用户提供的硬件语义；目标镜像编入情况、Crypto 实际执行及最终寄存器状态需要分别核验。

## 新增 Main→Safety 放行区域

用户确认配置方法，并补充硬件容量限制：**Firewall_0 最多 10 个 region，编号 0–9**。该上限来自用户反馈，尚未独立核对芯片手册。当前默认 Firewall_0 使用 0–7，所以在没有其他运行时占用的前提下，只剩 8、9 可用于新增规则；禁止使用 10 或更大编号，也不能通过追加数组项突破硬件上限。不要把此数量套用到其他 Firewall。

修改 `mcal/mcal_config/generated/src/Firewall_PBcfg.c:Firewall_RegionConfig`，为新增 Safety 物理地址范围添加 FIREWALL_0 项，选择空闲 region 8 或 9。设定允许 master、写权限和是否忽略事务安全属性；区域按 4 KiB 粒度，end 表示包含的最后一个页面。允许多个 master 时 OR 掩码，先确认 `mcal_drv/FW/src/Firewall.c:Fw_Masters` 中存在相应 FIREWALL_0 映射；当前为 CA55、Main eMMC、PER_DMA_PER、PER_RGMI，不能把任意枚举当作已映射。

保留 region 7 全范围零允许规则，新允许 region 与其按允许取并集合并。FW_Config 的数量由 sizeof 自动计算，但这不验证硬件编号和容量。若 8、9 已占用，只能在确认权限一致且不会额外放开地址后合并或调整已有规则，不能覆盖其他用途或超额增加。

重新构建部署 Safety MCAL 镜像，重启后核验心跳触发的使能、授权 master 的读写、未授权 master 和相邻页面。目标若为 DDR，另查 P01/P234，不把 Main→Safety 示例通用于所有访问方向。当前未执行配置修改或硬件验证。

## GPIO Secure：寄存器名称与两层配置

用户提供的 M57 Register Table 截图确认：GPIO 控制器偏移 0x00 的正式名称为 **GPIO_PROTECT_ACCESS**，位宽 32，R/W，对应 `gpio_regs_t.protect_access`。GPIO_PORTA0_FUNC 位于 0x04，GPIO_PORTAn_FUNC 位于 4*(n+1)，有效位宽 10。该表与当前 SDK 结构吻合；不能套用标准 DW_apb_gpio 中偏移 0 为 GPIO_SWPORTA_DR 的另一套布局。此名称确认来自用户提供的寄存器表截图。

区分两层：TOP_SEC_GLB 的 GPIO 组控制（例如 GPIO4 的 0x18000690，ATF 表项 `{SLV_AXERA_GPIO_4, 1, SEC_ENABLE}`）启用整组安全检查；GPIO_PROTECT_ACCESS[pin] 再选择具体 Secure pin。先前把 TOP_SEC_GLB 的值 1 当作 pin 0 掩码的回答已纠正。源码依据 `SafetyIsland/driver/gpio/gpio.c:gpio_get_raw_int_status()`，同时检查组使能 bit 0 与 protect_access[pin]。

GPIO_PROTECT_ACCESS 地址：GPIO0=0x11006000，GPIO1=0x00700000，GPIO2=0x00701000，GPIO3=0x00702000，GPIO4=0x0E400000，GPIO5=0x0E401000，GPIO6=0x0C015000，GPIO7=0x11007000。

当前赋值路径：Linux `drivers/gpio/gpio-axera.c:ax_gpio_probe()` 向 base 写 GPIO_NSECURE_MODE_VALUE=0；Safety RT-Thread `drv_gpio.c:gpio_set_raw_int_mode()` 使能组安全检查并 OR 指定 pin 位；Safety 通用 `driver/gpio/gpio.c` 只读取该字段。不要将 RT-Thread 写入路径假定为当前 MCAL Demo 行为。初始化顺序、组 reset 与权限需协调，防止安全 pin 配置被后续初始化影响。

Secure pin 中断应使用该组 Secure 汇总中断及 Secure 状态寄存器，并在安全侧配置 GIC 和处理函数；例如 GPIO4 的 Secure SPI=161，GIC INTID=193，Secure status=base+0x84，Non-secure status=base+0xA4。设置 pin 触发模式、INTEN、INTMASK 并按 EOI 清 pending。只改 Linux DTS 中断号不构成安全中断处理实现。


## 非法访问中断与 FCU

用户确认：Firewall 支持非法访问中断上报，但拦截生效和中断上报是不同条件。`mcal_drv/FW/src/Firewall_stl.c:Firewall_StlInit()` 注册 FCU channel 61（Main DDR P01/P234）和 114（Safety Firewall_0/1/2）。Firewall_Fault_Handler 读取告警并清除，回调给出 Firewall index、Master ID、非法读写类型、64-bit 非法地址。

`Firewall.c:Firewall_Init()` 在 CDD_FW_STL=STD_ON 且 pCallback 非空时放开 Safety Firewall 非法读写告警并注册处理；否则屏蔽非法读写告警而保持访问限制。当前 Diag_Cfg.h 为 STD_OFF，SafetyIsland/Makefile 按 SUPPORT_AX_DIAG 选择 Diag_CfgOn/Off，不能只凭 pCallback 存在宣称已启用。还需核对 FCU 初始化、IRQ 使能和通道配置；Mcal_Demo.c 的 FCU IRQ 注册受 ALL_FAULT_ENABLE 条件控制。DDR 的端口 mask 由 ATF 设置，不能套用 Safety 侧屏蔽分支。Fcu_Cfg.c 的 channel 61/114 配置 AlarmEnable=1，Eout/Reset/Nmi=0。

## DDR 动态配置

用户确认 Linux CA→OP-TEE TA→core driver 的运行时配置路径。现成示例位于 `msp/sample/optee/optee_firewall`，程序 sample_optee_firewall，包含 host/ 与 ta/；这是分配内存并创建/删除保护的测试，不是接收任意地址参数的通用 CLI。

TA 调用 TEE_Firewall_Set_Region(region_id, region) / TEE_Firewall_Del_Region(region_id)，经 syscall 到 `core/drivers/ax_firewall.c`。fw_region_t 包含 64-bit start_addr/end_addr 和 permitted_master_mask、master_write_control_mask、ignore_master_prot_mask。地址为 DDR 物理地址，end 包含末字节，调用方应使用 4 KiB 对齐范围，检查长度、溢出、master 映射与内存所有权。

当前 API region_id=0–3 映射硬件 region 4–7，一次调用同时配置 P01/P234；当前 CFG_AXERA_FIREWALL 默认 y。Set 写寄存器、提交并使能，无需重启；Del 关闭该 region，重启后动态配置需业务重建。调用方管理编号和并发，避免覆盖其他业务；改配置前协调 CPU/DMA、缓存和内存生命周期，解除保护后再释放内存。重叠允许取并集意味着新增 region 不能收紧已有 region 的允许权限。sample 的 CA55 允许且 ignore-prot=0 示例仅允许安全属性事务，不能当 Linux 可读写。未运行硬件测试。

## Main Master/Slave Secure 属性

用户确认 Main 静态安全属性由 ATF `drivers/secure_mst_slv/secure_mst.c` / secure_slv.c 配置。secure_mst[] 共 14 项：eMMC、SD、DMA_PER_0/1、AX_DMA_0、USB、RGMII_0、CRC_ENGINE_0、ISP、MM、NPU、JENC、VENC_MAIN、VENC_DATAIN；默认读写均 Non-secure。sec_arprot/sec_awprot 可分别配置，0 为 Secure、1 为 Non-secure，当前组合值 3。CA55 不属于该固定配置表，其事务属性需区分执行世界。

secure_slv[] 共 131 项，覆盖 debug/性能监控、系统 GLB/时钟复位、定时器/看门狗、DDRC/Firewall、Flash/SD/eMMC、DMA、USB/串口/通用外设、ISP/MM/VPU/NPU、GPIO/引脚及 GIC400。支持清单以当前表为准，不扩展到未列出的硬件。

默认 DDR Firewall P01/P234 配置寄存器限制为 Secure；其余普通 slave 未启用 Secure-only 限制。GPIO0/4/5/6/7 的值 1 是整组安全检查使能，逐 pin 保护另见 GPIO_PROTECT_ACCESS，不能按其他 slave 的布尔语义解释。secure_slave_init() 根据 sec_enable 直接写 sec_status 或对其做 0/1 反转，不能把写 1 普遍理解为 Secure。最终访问需同时满足 master 事务属性、slave 属性与路径上的 Firewall。

## GPIO 统一配置缺口

用户确认当前源码没有统一配置各组 GPIO_PROTECT_ACCESS 的入口或产品配置表。ATF 只配置组安全检查，Linux probe 清零、RT-Thread 特定路径置 pin 位、Safety 通用 driver 读取，属于分散实现。针对 demo_nor_nand MCAL 产品若需要固定 Secure pin 策略，应新增统一逐 pin 配置并协调 Linux probe、整组 reset、pinmux、Secure 中断归属及初始化顺序；这是后续实现建议，不宣称当前已有此功能，也不因问答自动修改驱动。
