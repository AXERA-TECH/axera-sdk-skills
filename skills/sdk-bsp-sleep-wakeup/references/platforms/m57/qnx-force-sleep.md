# M57 QNX 的 CPU Force Sleep

## 适用条件与原因

用于 `M57 QNX + AUTOSAR` 的构建条件、A55 入睡、硬件 ready 和唤醒清理问题；应用及 RPMSG 流程见 [QNX 入口](qnx.md)。以下为 2026-10-15 核对的参考 SDK 实现，未执行固件构建或板端验证。

用户确认的平台集成要求：QNX 场景大量使用 WFE/SEV，执行过 SEV 后 A55 休眠流程需要特殊处理，因此本平台 QNX 休眠需启用 `SUPPORT_CPU_FORCE_SLEEP`，并配套 AUTOSAR 功能。此处记录的是 M57 的软硬件配合要求，不从 OS 内核类型推导，也不泛化为全部 QNX 平台限制。

术语和架构边界：QNX Neutrino 使用[微内核架构](https://qnx.com/developers/docs/7.1/com.qnx.doc.neutrino.sys_arch/topic/intro_MICROKERNELARCH.html)。[Arm Cortex-A55 TRM，2.4.4.2](https://documentation-service.arm.com/static/649ac6d4df6cd61d528c2bf1) 说明，事件寄存器已置位时执行 WFE 会清事件而不进入 standby；这不等价于“SEV 必定使 WFI 失效”。当前 ATF 的 OCM 路径最终执行的是 WFI，平台 force-sleep 行为应按下面的实际寄存器路径解释。

## 三端配套配置

### Build 选择与 ATF 编译

在实际选用的 board `config.mk` 中启用，例如 `build/platforms/axera/demo_nor_emmc/config.mk`：

```makefile
SUPPORT_ATF := TRUE
SUPPORT_CPU_FORCE_SLEEP := TRUE
```

`build/scripts/config.mk` 的缺省值为 `SUPPORT_CPU_FORCE_SLEEP ?= FALSE`，不能只检查公共缺省。当前参考 QNX 的 `demo_nor_emmc`、`demo_only_emmc`、`demo_nor_nand`、`demo_only_nand` 板型配置均显式启用；以实际选中的板型和最终变量为准。

`boot/atf/Makefile` 判断该变量为 `TRUE` 后，把 `-DSUPPORT_CPU_FORCE_SLEEP` 加入 `USERCFLAGS`，经 `EXT_CFLAGS` 传给 TF-A 构建。不是在 QNX PMU 驱动启动命令中添加参数，也不是只修改 Linux 内核配置。

### AUTOSAR 配置

安全域对应 `SafetyIsland/mcal/mcal_config/generated/include/Pmu_Cfg.h`：

```c
#define SUPPORT_MAIN_CPU_FORCE_SLEEP       (STD_ON)
```

两侧宏名称和值不同：build / ATF 使用 `SUPPORT_CPU_FORCE_SLEEP` 和 `TRUE`；AUTOSAR 使用 `SUPPORT_MAIN_CPU_FORCE_SLEEP` 和 `STD_ON`。当前源码中两处独立选择，不能假设改 build 就会自动更新安全域生成配置。实际项目通过配置生成流程维护该值，并让最终 ATF 与安全域镜像成套生效。

该开关不改变 TIMER/GPIO 的类型或动态配置接口，也不是 `SLP_POWER_DOWN_MAIN_EN` 的板级主域断电开关。Linux/QNX 共用 AUTOSAR 实现，但应核对各自构建选择。

## ATF 的配置分支

| 位置 | `SUPPORT_CPU_FORCE_SLEEP` 启用后的行为 |
| --- | --- |
| `m57_bl31_setup.c` 的映射表 | 增加 `TOP_SYS_GLB_PLLC_BASE` 区域的 Device / RW / NS 映射 |
| `drivers/pmu/pmu.c:pmu_init` | 写 `MAIN_PLLC_FAB_PLL_FRC_EN_SW_SET_ADDR` 与 `MAIN_PLLC_FAB_PLL_FRC_EN_SET_ADDR`，启用相应 FAB PLL force 配置；`pmu_init()` 在 BL31 平台初始化时调用 |
| `m57_pm.c:m57_cluster_pwrdwn_common` | 读 `CLUSTERPWRDN`，启用时 OR `DSU_CLUSTER_PWR_MASK`，未启用时清该位，再写回；不是两种构建始终同一位值 |

这些分支叠加在共用 PSCI / OCM / DDR / warm boot 主线上，不另造一条完全不同的 QNX 固件流程。系统休眠准备仍把各主域核 RVBAR 指到 OCM；次核 OCM 路径设置 `CPUPWRCTLR_EL1.CORE_PWRDN_EN` 后执行 WFI，系统休眠核在 DDR/CPU 低功耗准备后执行 WFI。

## AUTOSAR 的进入与退出顺序

```text
收到主域 PMU_SUSPEND_START
-> 安全域 Pmu_Sleep_State_Task 等待 CPU 请求状态
-> Main_Cpu_Sleep_Ready_Read：CPU_SYS_OFF_STATE_ADDR == 0x1E
-> 写 COMMON_SYS_PMU_SLP_FRC_EN_SET_ADDR / COMMON_SYS_PMU_SLP_FRC_SW_SET_ADDR
-> dsb sy / isb，缓存 CPU ready 状态
-> 再检查 Main_Pwr_Down_Ready_Read() 的实际主域 hardware ready
-> 主域完成状态、R5F 核间协调及安全域休眠按共用资料执行

唤醒源触发，安全域恢复
-> Wakeup_Main_Cpu_Core_Reg_Set 设置安全域对主域的唤醒请求
-> 等待 Main_Pwr_Down_Ready_Read() 不再为 1
-> Main_Cpu_Force_Sleep_Clear 清 force enable / software force 并清缓存状态
-> 等待 MAIN_READY_ADDR、CPU PMU power state 及 sleep 位满足恢复条件
-> 清安全域对主域的唤醒请求
-> 主域 OCM / ATF / QNX 恢复，最终收到 PMU_RESUMNE_END
```

`0x1E` 是该 SDK 的 `CPU_CORE_SLEEP_REQ_STATE`，不是通用 ARM 架构寄存器编码。`Main_Cpu_Sleep_Ready_Read()` 虽以 Read 命名，首次匹配状态时会写 force 位，后续使用缓存；它不是无副作用的状态探针。置 force 位前必须满足 CPU 请求状态，置位后仍需实际主域 ready，不是收到 RPMSG 后立即强制入睡。

`PMU_SUSPEND_FAIL` 的安全域处理在启用该功能时也调用 `Main_Cpu_Force_Sleep_Clear()`，清除 force enable、software force 和缓存状态，避免本次失败遗留到下次事务。唤醒时的清除顺序与失败路径都属于必要配套。

## 排查与使用限制

- 不入睡：先检查 QNX 参与者/锁/回调，再检查选中 board 的变量、ATF 最终编译宏、安全域宏与实际加载镜像，随后区分 CPU 请求状态 `0x1E` 和主域 hardware ready 卡在哪一级。
- 不恢复或下一次失败：检查唤醒请求是否设置、主域 ready 是否退出、force 位和缓存是否清除，以及 QNX `WAKEUP` / RPMSG 恢复完成通知。
- `Wakeup_Main_Cpu_Core_Reg_Set()` 内相关寄存器等待没有函数内超时，不根据函数名推定存在自动重试、超时返回或回滚。CPU 请求条件不满足时，安全域任务也可能持续等待。
- 不在业务代码中直接写 force 寄存器代替 OS 挂起和 ATF 协调；否则不能保证主域上下文、DDR、次核和设备已安全停止。
- 参考代码说明配置与调用顺序，不替代本轮板端验证；成功日志仍按共用 AUTOSAR 资料解释，QNX 不提供 Linux 那套跨域耗时统计。

## 源码定位

路径相对 QNX SDK 根目录。采样 build revision `296dd291`、ATF `e2c239c0f`、AUTOSAR `5303b310`；ATF 与 AUTOSAR 工作树有本地修改，本资料依据当时文件内容，不把 revision 当作纯净发布基线。

| 文件 | 符号或位置 |
| --- | --- |
| `build/scripts/config.mk:64`、`build/platforms/axera/demo_nor_emmc/config.mk:93` | 公共缺省与板型启用选择 |
| `boot/atf/Makefile:44` | `USERCFLAGS` -> `EXT_CFLAGS` 的宏传递 |
| `boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/m57_bl31_setup.c` | `pmu_init()` 调用及 PLLC 映射条件 |
| `boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/drivers/pmu/pmu.c` | `pmu_init` 的 PLL force 配置 |
| `boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/m57_pm.c` | `m57_cluster_pwrdwn_common`、OCM 搬运及 RVBAR 设置 |
| `boot/atf/arm-trusted-firmware-2.8.0/plat/axera/m57/aarch64/m57_on_ram_func.S` | `core_run_on_ram`、`suspend_on_ram`、`core_wakeup_from_ram` |
| `SafetyIsland/mcal/mcal_config/generated/include/Pmu_Cfg.h:61` | `SUPPORT_MAIN_CPU_FORCE_SLEEP` |
| `SafetyIsland/mcal/mcal_drv/Pmu/inc/pmu_reg_sys.h:86` | `CPU_SYS_OFF_STATE_ADDR`、`CPU_CORE_SLEEP_REQ_STATE` |
| `SafetyIsland/mcal/mcal_drv/Pmu/src/pmu_hw.c:107` | `Main_Cpu_Force_Sleep_Clear`、`Main_Cpu_Sleep_Ready_Read`、`Wakeup_Main_Cpu_Core_Reg_Set` |
| `SafetyIsland/mcal/mcal_drv/Pmu/src/pmu.c` | `pmu_rpmsg_handler` 失败清理、`Pmu_Sleep_State_Task` / `Pmu_Only_Sleep_Mcu_State_Task` 的 force-ready 前置条件 |
