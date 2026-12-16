# M57 AUTOSAR 唤醒源

## 适用范围

适用于 `M57 Linux + AUTOSAR` 和 `M57 QNX + AUTOSAR`。用户确认两种场景的 AUTOSAR 代码完全一致，因此唤醒源类型、资源、配置结构、初始化接口和动态配置示例共用本文件。

以下源码证据来自已读取的 M57 AUTOSAR 参考实现；QNX 场景的共用关系依据用户提供的信息。具体工程的构建选择、时钟、板级连接和板端结果仍按实际工程核对。主域应用接口与休眠恢复流程由各场景资料说明。

## 类型与配置结构

支持的唤醒类型为 `WAKEUP_TIMER` 和 `WAKEUP_DEB_GPIO`。GPIO 触发类型为 `RISING`、`FALLING`、`HIGH`、`LOW`、`FALL_RISE`。

`SafetyIsland/mcal/mcal_config/generated/include/Pmu_Cfg.h:85–91` 定义：

```c
typedef struct {
    uint8 Source_Type;
    uint8 Source_Index;
    uint8 Trigger_Type;
    uint32 Timeout_Value;
} Wakeup_Source_Cfg;
```

## 资源与源码证据

以下为已收录参考 SDK 的实现清单。参考问答使用下列证据；当前工程分析在用户提供的 SDK 内重新核对。参考 SDK 的 `Wakeup_Source_Init()` 实现 TIMER 与 DEB GPIO，通过写 PMU sleep EIC 寄存器一次选择一个来源。

## TIMER

| 项目 | 参考 SDK 的值 | 相对 MCAL 根目录的证据 |
| --- | --- | --- |
| 所属域与硬件实例 | 安全域 `TMR32_4`，channel 0（`TMR32_4_CH_0`） | `mcal_config/generated/src/Gpt_PBcfg.c:180` |
| GPT 逻辑通道 | `GptConf_GptChannelConfiguration_GPT_WAKEUP = 0U` | `mcal_config/generated/include/Gpt_Cfg.h:152` |
| 唤醒能力 / 模式 | `TRUE` / `GPT_CH_MODE_ONESHOT` | `mcal_config/generated/src/Gpt_PBcfg.c:171–178` |
| IRQ 与 handler | `IRQ_NUM_SAFETY_TMR32_4 = 29U`；`TMR32_4_ISR` | `mcal_drv/Irq/inc/Irq.h:74`；`mcal_example/examples/Demo/Pmu_Demo.c:79–83` |
| 启动位置 | R5F WFI 前，`Gpt_StartTimer(GPT_WAKEUP, Timeout_Value)` | `mcal_drv/Pmu/src/pmu_hw.c:229–232` |
| PMU 来源选择 | `BIT_PMU_SYS_TIMER_INT_EN_SET`，bit 0 | `mcal_drv/Pmu/src/pmu.c:165–174`；`mcal_drv/Pmu/inc/pmu_reg_sys.h:118` |

采样 `mcal_config/generated/src/Pmu_Cfg.c:65–68` 默认选择 `WAKEUP_TIMER`，`Timeout_Value=240000000UL`。该文件注释声明 timer 时钟为 24 MHz，因此按该注释换算为 10 秒；参数本身是计数 tick，不是毫秒。用户版本仍需核对所选 MCU 时钟、GPT 配置及实际生效时钟，不能直接套用 10 秒。

`GPT_WAKEUP` 的逻辑 ID 和物理实例由配置映射建立，不能仅凭逻辑 ID 0 就回答“timer0”。其余 GPT 通道并不自动具备该 PMU 路径的唤醒能力。

## DEB GPIO

`mcal_drv/Pmu/src/pmu_hw.c:328–331` 的 `deb_gpio_group` 明确列出 8 个候选引脚。Port ID 来自采样 `mcal_config/generated/include/Port_Cfg.h`，不是 Linux GPIO 编号或封装脚号。

| DEB 选择索引 | 引脚 | `Source_Index` 使用的 Port 符号 | 采样 Port ID |
| --- | --- | --- | --- |
| 0 | `PORT_2_PIN_2` | `PortConf_PortContainer_1_PORT_2_PIN_2` | 34 |
| 1 | `PORT_2_PIN_3` | `PortConf_PortContainer_1_PORT_2_PIN_3` | 35 |
| 2 | `PORT_2_PIN_4` | `PortConf_PortContainer_1_PORT_2_PIN_4` | 36 |
| 3 | `PORT_2_PIN_5` | `PortConf_PortContainer_1_PORT_2_PIN_5` | 37 |
| 4 | `PORT_2_PIN_6` | `PortConf_PortContainer_1_PORT_2_PIN_6` | 38 |
| 5 | `PORT_2_PIN_7` | `PortConf_PortContainer_1_PORT_2_PIN_7` | 39 |
| 6 | `PORT_2_PIN_31` | `PortConf_PortContainer_1_PORT_2_PIN_31` | 63 |
| 7 | `PORT_3_PIN_0` | `PortConf_PortContainer_2_PORT_3_PIN_0` | 64 |

`Source_Index` 填 Port 符号对应的 ID，不是上表 DEB 选择索引。驱动通过表查找索引，再据此写触发字段。未匹配时回退到 `PORT_2_PIN_2`；不能把错误参数被回退当作原引脚受支持。

- 引脚复用：`Port_SetPinMode(Source_Index, PORT_ALT4_FUNC_MODE)`。
- 触发枚举：`RISING`、`FALLING`、`HIGH`、`LOW`、`FALL_RISE`（`Pmu_Cfg.h:72–79`）；驱动将 `Trigger_Type` 移位写入触发寄存器。具体电平/边沿效果仍需结合芯片资料与板端验证。
- 中断：demo 注册 `IRQ_NUM_SAFETY_DEB_GPIO = 60U`，handler 为 `deb_gpio_wakeup_int_Handler`。虽然另有 `IRQ_NUM_SAFETY_DEB_GPIO_LP`，本示例注册的是前者。
- PMU 来源选择：`BIT_PMU_SYS_DEB_GPIO_EN_SET`（bit 3）；驱动配置中断状态并 bypass XTAL sleep。
- 采样 `Pmu_Cfg.c:61–62` 的注释举例 demo/evb 使用 `GPIO2_A02`、LOW；这只是该注释给出的例子。当前配置实际选择 TIMER，不能据此回答“当前启用 GPIO2_A02 低电平唤醒”。其他引脚的板级别名、封装位置与接线需核对 Port/芯片/原理图证据。

## 配置代码示例

用户询问配置示例时直接给出对应的 C 代码。以下配置实例位于 `SafetyIsland/mcal/mcal_config/generated/src/Pmu_Cfg.c`，保留原文件的头文件与 MemMap 段定义，两组初始化代码分别替换原有 `Wakeup_Source` 定义。

TIMER：取自参考源码 `Pmu_Cfg.c:65–68`，使用 `TMR32_4_CH_0` 对应的 `GPT_WAKEUP`。

```c
Wakeup_Source_Cfg Wakeup_Source = {
    .Source_Type = (uint8)WAKEUP_TIMER,
    .Timeout_Value = 240000000UL,
};
```

`Timeout_Value` 为 tick，按参考注释中的 24 MHz 时钟换算为 10 秒。

GPIO：用户提供的 `PORT_2_PIN_2` 低电平唤醒示例，类型与字段已对照 `mcal_config/generated/include/Pmu_Cfg.h:64–91` 核对。

```c
Wakeup_Source_Cfg Wakeup_Source = {
    .Source_Type = WAKEUP_DEB_GPIO,
    .Source_Index = PortConf_PortContainer_1_PORT_2_PIN_2,
    .Trigger_Type = LOW,
};
```

配置实例由 `mcal_example/examples/Demo/Pmu_Demo.c:170–191` 的 `Pmu_Demo_Init()` 在 core0 调用 `Wakeup_Source_Init(&Wakeup_Source)`，随后按类型初始化对应 IRQ。该初始化流程负责 GPIO 复用与 PMU 来源选择；TIMER 在实际进入 WFI 前启动。

## 运行时配置代码

在 core0 清醒且未执行休眠流程时更新全局 `Wakeup_Source`。下面两组代码分别选择 TIMER 或 GPIO；对应来源的 IRQ 和 GPT/Port 基础初始化需已完成，可参照 `Pmu_Demo_Init()` 中的初始化流程。

TIMER：

```c
Wakeup_Source = (Wakeup_Source_Cfg){
    .Source_Type = (uint8)WAKEUP_TIMER,
    .Timeout_Value = 240000000UL,
};
Wakeup_Source_Init(&Wakeup_Source);
```

GPIO：

```c
Wakeup_Source = (Wakeup_Source_Cfg){
    .Source_Type = WAKEUP_DEB_GPIO,
    .Source_Index = PortConf_PortContainer_1_PORT_2_PIN_2,
    .Trigger_Type = LOW,
};
Wakeup_Source_Init(&Wakeup_Source);
```

运行时示例根据配置结构与 `mcal_drv/Pmu/src/pmu.c:154–175` 组合，未做板端验证。`Wakeup_Source_Init()` 保存配置指针并选择一个来源，配置对象需持续有效；这里复用全局实例。函数自身不注册 IRQ，运行时切换到另一来源时需先完成该来源的中断初始化。

## 实际启用核对

核对用户 SDK 时按以下顺序完成证据：

1. 搜索实际 `Wakeup_Source_Init` 和 `R5f_Start_Sleep_Set`，确认执行分支和引脚候选表。
2. 找到构建使用的 `Wakeup_Source` 配置实例及 `Pmu_Cfg.h`；若存在多份生成文件，通过构建包含路径和配置入口确定所选版本。找不到选择依据时，只报告各候选配置。
3. 将 GPT_WAKEUP 逻辑通道追到 `Gpt_PBcfg.c` 的物理 timer/channel，再核对 ISR、IRQ、初始化调用及 timer 时钟/timeout 单位。
4. 将 GPIO 候选 Port 符号追到所选 `Port_Cfg.h` 和 pinmux，再核对 `Source_Index`、`Trigger_Type`、IRQ 与板级连接。
5. 分别回答“驱动可选资源”“所选 SDK 配置实际启用项”“板端已验证项”。若未提供板级连接和测试记录，后者明确为待验证。
