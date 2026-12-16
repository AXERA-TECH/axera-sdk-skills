# AX637R RT-Thread 唤醒源

适用于 `AX637R Linux + RT-Thread`；版本与板端边界见 [平台入口](../ax637.md)。以下路径以 `R = SafetyIsland/rt-thread/bsp/m57` 为前缀。参考问答直接使用本资料；询问客户工程实际生效配置时再核对其构建目录。

## 配置方式

支持 TIMER 和 GPIO（DEB GPIO），通过 `R/drivers/Kconfig:744–816` 的互斥 choice 在编译时选择。`R/drivers/pmu/drv_pmu.h:17–74` 将 Kconfig 生成的 `BSP_*` 宏映射为驱动使用的 `PMU_*` 宏。参考实现没有 `Wakeup_Source_Cfg` / `Wakeup_Source_Init()` 形式的动态切换接口。

基础依赖为 `BSP_USING_AX_RPMSG`、`BSP_USING_PMU`，使用两侧 sample 演示或参考握手时另启用 `BSP_USING_RPMSG_PMU`。driver 和 sample 分别受 `R/drivers/SConscript:71–74`、`R/applications/SConscript:63–65` 控制。

在 AX637R 的 RT-Thread 构建目录操作：

```bash
cd SafetyIsland/rt-thread/bsp/m57/configs_ax637r
scons --menuconfig
scons
```

这是参考构建入口，不是已执行的构建验证。通过 menuconfig 保存 `.config`、生成对应 `rtconfig.h` 后重新构建和部署；只修改 `.config` 而未同步生成头文件不能视为配置生效。每个 choice 只保留一个启用项。

## GPIO 配置示例

参考 `configs_ax637r/.config:1255–1271` 已选择 GPIO3_A00 / LOW：

```ini
CONFIG_BSP_USING_AX_RPMSG=y
CONFIG_BSP_USING_PMU=y
CONFIG_BSP_USING_RPMSG_PMU=y
CONFIG_BSP_PMU_WAKEUP_SRC_GPIO=y
# CONFIG_BSP_PMU_WAKEUP_SRC_TIMER is not set
CONFIG_BSP_PMU_WAKEUP_GPIO3_A00=y
CONFIG_BSP_PMU_TRIG_LOW=y
```

例如改为 GPIO2_A02 / 下降沿，保留上述基础依赖和 GPIO 来源，替换引脚及触发 choice：

```ini
CONFIG_BSP_PMU_WAKEUP_GPIO2_A02=y
# CONFIG_BSP_PMU_WAKEUP_GPIO3_A00 is not set
CONFIG_BSP_PMU_TRIG_FALLING=y
# CONFIG_BSP_PMU_TRIG_LOW is not set
```

### 具体 GPIO 与触发

`drv_pmu.h:26–64` 的完整候选清单：

| 引脚 | Kconfig 选择项 | 驱动 pin 枚举 | DEB 索引 |
| --- | --- | --- | --- |
| GPIO2_A02 | `BSP_PMU_WAKEUP_GPIO2_A02` | `pin_gpio2_a02` | 0 |
| GPIO2_A03 | `BSP_PMU_WAKEUP_GPIO2_A03` | `pin_gpio2_a03` | 1 |
| GPIO2_A04 | `BSP_PMU_WAKEUP_GPIO2_A04` | `pin_gpio2_a04` | 2 |
| GPIO2_A05 | `BSP_PMU_WAKEUP_GPIO2_A05` | `pin_gpio2_a05` | 3 |
| GPIO2_A06 | `BSP_PMU_WAKEUP_GPIO2_A06` | `pin_gpio2_a06` | 4 |
| GPIO2_A07 | `BSP_PMU_WAKEUP_GPIO2_A07` | `pin_gpio2_a07` | 5 |
| GPIO2_A31 | `BSP_PMU_WAKEUP_GPIO2_A31` | `pin_gpio2_a31` | 6 |
| GPIO3_A00 | `BSP_PMU_WAKEUP_GPIO3_A00` | `pin_gpio3_a00` | 7 |

触发 choice 为 `BSP_PMU_TRIG_RISING`、`FALLING`、`HIGH`、`LOW`、`FALL_RISE`（后四项同样带 `BSP_PMU_TRIG_` 前缀），驱动编码分别为 0、1、2、3、4。Kconfig 默认 GPIO3_A00 / LOW；头文件在缺少对应宏时也回退到该引脚和 LOW。回退不是有效配置的替代，需使用完整 choice。

### 驱动配置动作

`drv_pmu.c:53–66,474–512,537–551` 执行以下动作：

- `pin_pinmux_config(PMU_WAKEUP_PIN, PIN_FUNC_SEL_MODE4, PIN_PULL_TYPE_NO_PULL, PIN_SCHMIT_DISABLE, PIN_DRIVE_STRENGTH_0)`，即 ALT4 / DEB GPIO、无内部上下拉。
- 写触发字段 `PMU_TRIG_TYPE << ((8 - PMU_WAKEUP_PIN_IDX - 1) * 3)`；配置和清除 DEB 中断，并 bypass XTAL sleep。
- PMU sleep EIC 选择 bit 3；安装 `pmu_btn_isr`，GIC IRQ 为 `60 + 32 = 92`。
- ISR 清中断，采用 50 ms 软件去抖，然后提交 workqueue；耗时的休眠和唤醒工作在线程上下文执行。

GPIO 名称和 DEB 索引均不是 Linux GPIO 编号或封装脚号。按板上接线选择引脚和触发方式；默认 LOW 配置需有可靠的非触发电平，不能假设驱动提供内部上拉。一次触发用于 READY 状态下请求主域休眠，主域进入 SLEEP_OK 后的下一次有效触发用于唤醒，流程见 [状态与交互](rtthread-sleep-status.md)。持续低电平或抖动不等于两次独立的按键动作，具体效果需板端验证。

## TIMER 配置示例

保留基础依赖，切换来源 choice；timeout 单位为秒：

```ini
CONFIG_BSP_USING_AX_RPMSG=y
CONFIG_BSP_USING_PMU=y
CONFIG_BSP_USING_RPMSG_PMU=y
# CONFIG_BSP_PMU_WAKEUP_SRC_GPIO is not set
CONFIG_BSP_PMU_WAKEUP_SRC_TIMER=y
CONFIG_BSP_PMU_TIMER_TIMEOUT=10
```

| 项目 | 参考实现 |
| --- | --- |
| 所属域与硬件实例 | 安全域 `TMR32_4`，使用基础通道的 count/config/enable 寄存器 |
| IRQ | `IRQ_TMR32_4 = 29 + 32 = 61`，handler 为 `pmu_timer_isr` |
| 超时 | Kconfig 默认 10 秒，范围 1–178 秒 |
| tick 换算 | `PMU_TIMER_CLK = 24000000U`；`PMU_TIMER_TICKS = (uint32_t)BSP_PMU_TIMER_TIMEOUT * PMU_TIMER_CLK` |
| PMU EIC | bit 0 |
| 开始计时 | 确认 `Main_Pwr_Down_Ready` 后，而非发送休眠请求时 |

证据：`drv_pmu.h:66–74`、`drv_pmu.c:68–79,158–169,359–365,444–456,494–509`。`timer_reset(TMR32_4)` 和 `timer_init(TMR32_4)` 负责 timer 初始化，后者在 `R/drivers/timer/timer.c:92` 起配置时钟门控和复位；24 MHz 为本驱动的计数假设，实际硬件时钟仍需核对。

TIMER 来源初始化时屏蔽 DEB GPIO，timer 未开始计时时中断被 mask。安全域执行 `pmu_sleep` 请求主域休眠，确认 ready 后启动 timer，到期 ISR 停止和清除 timer，再由 workqueue 唤醒主域。每轮休眠重新启动 timer，不是自动持续休眠循环。
