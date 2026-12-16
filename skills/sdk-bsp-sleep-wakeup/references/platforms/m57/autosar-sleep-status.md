# M57 AUTOSAR 休眠模式与成功日志

## 固定 SDK 内容

本文件记录 M57 SDK 固定的安全域休眠流程、锁步与双核协调、常规休眠与主域掉电流程、安全域日志及执行含义，适用于 `M57 Linux + AUTOSAR` 和 `M57 QNX + AUTOSAR` 的共用 AUTOSAR 代码。这些固定流程问答直接使用本文件回答，引用 skill 资料即可，无需提供或读取 SDK 源码；文中的 SDK 相对路径仅作为已收录事实的证据定位。

QNX 场景需叠加 [force-sleep 配套流程](qnx-force-sleep.md)：共用代码不代表构建宏一致。启用 `SUPPORT_MAIN_CPU_FORCE_SLEEP` 后，安全域在检查主域 hardware ready 前先检查 CPU 请求状态并置 force 位，唤醒和休眠失败时配套清除；具体 build / ATF 配置和顺序由该专题维护。

## 安全域常规休眠流程

```text
接收主域 PMU_SUSPEND_START -> 等待主域 ready -> 安全域核间协调
-> 暂停相关资源并配置低功耗硬件 -> WFI -> TIMER / GPIO 唤醒
-> 恢复安全域资源 -> 唤醒主域
```

`Pmu_Rpmsg_Process()` 接收消息并更新主域状态，周期调度的 `Pmu_Sleep_State_Task()` 检查 `Main_Pwr_Down_Ready_Read()`；主域 ready 后调用 `R5f_Start_Sleep_Set()`。收到休眠通知不等于已经进入 WFI。

core0 暂停 OS Tick 和延时 GPT、按配置暂停时钟监控，设置 PMU/LPC 与时钟门控；TIMER 模式在 WFI 前启动 `GPT_WAKEUP`。退出 WFI 后恢复公共时钟、低功耗配置、GPT 与可选时钟监控。源码定位为 `SafetyIsland/mcal/mcal_drv/Pmu/src/pmu.c:197–219` 和 `SafetyIsland/mcal/mcal_drv/Pmu/src/pmu_hw.c:170–311`。

## 锁步与双核 split

“单核”问答应区分逻辑执行模式：lock-step（锁步）按一个逻辑核执行，split 是 core0/core1 两个独立运行的核。split 下只调度 core0 不等于锁步模式；SDK 根据 `SAFETY_SYS_BOND_OPT0` 的 `OPT0_SPLIT_MODE_MASK` 选择硬件流程。

下表描述常规休眠（`SLP_POWER_DOWN_MAIN_EN == STD_OFF`）：

| 流程 | lock-step | 双核 split |
| --- | --- | --- |
| 休眠协调 | core0 执行，不等待独立 core1 | core0 设置共享状态，等待 core1 的硬件休眠状态 |
| 进入 WFI | 一个逻辑执行路径 | core1 先进入 WFI，再由 core0 进入 WFI |
| 唤醒安全域 | TIMER / GPIO 唤醒逻辑核 | TIMER / GPIO 先唤醒 core0，再由 core0 通过 mailbox 唤醒 core1 |
| GIC400 控制 | core0 在休眠前禁用、恢复时启用 | core1 在休眠前禁用、恢复时启用 |
| 唤醒主域 | core0 调用 `Wakeup_Main_Cpu_Core_Reg_Set()` | core1 退出 WFI 后调用该函数 |

### 双核休眠顺序

1. 主域 ready 后，core0 设置 `sec_core_slp_state = PMU_SUSPEND_START`，进入休眠准备流程。
2. core1 的周期任务检查共享状态和主域 ready，停止自己的 `Os_Tick_Core1`，设置 GIC400 disable，执行 WFI。
3. core0 检查 core1 的硬件状态，完成公共低功耗配置，再执行 WFI。

双核需要在两核调度对应的 PMU 任务。仅在 core0 调度不足以完成上述协调；核间状态通知是共享变量，不是休眠入口的 mailbox 通知。

### 双核唤醒顺序

```text
TIMER / GPIO -> core0 退出 WFI -> 恢复公共时钟与低功耗配置
-> core0 触发 mailbox -> core1 退出 WFI
-> core1 发起主域唤醒 -> core1 恢复 GIC400 与自己的 OS Tick
```

core0 发出 mailbox 后继续恢复自己的 GPT 和可选时钟监控；两核后续恢复可并行推进，不应描述为 core0 全部恢复完成后 core1 才醒来。

SDK 固定的 core1 唤醒调用为：

```c
(void)IpcMboxTriggerRemote(
    AXERA_MAILBOX_WAKEUP_CHANNEL,
    AXERA_MAILBOX_RCORE1_ADDR);
```

`AXERA_MAILBOX_WAKEUP_CHANNEL` 为 `25`，`AXERA_MAILBOX_RCORE1_ADDR` 为目标编码 `4`，不是核编号。两个核并非各自配置一个 TIMER/GPIO 唤醒源：外部唤醒源先唤醒 core0，mailbox 再唤醒 core1。证据定位为 `SafetyIsland/mcal/mcal_drv/Pmu/src/pmu_hw.c:275–308` 和 `SafetyIsland/mcal/mcal_drv/Pmu/inc/pmu_reg_sys.h:218–219`。

### 流程边界

- 主域 ready、core1 硬件状态与主域软件唤醒中的部分等待没有函数内超时。注释中的 timeout 不能当作实现的超时保护。
- lock-step 常规路径由 core0 唤醒主域；主域掉电模式下该 core0 内部调用被条件宏跳过，主域上电、稳定等待和唤醒由掉电分支组织，见下节。上述常规流程表不能直接替代掉电模式的板级恢复顺序。
- 固定流程问答到此即可回答，不需要检查 SDK 文件。只有用户要求诊断某次核间唤醒失败、核实工程差异或修改实现时，才结合对应工程配置、日志或源码建立实际结论。

## 常规休眠与主域掉电

常规休眠以挂起后恢复为目标；主域掉电场景增加了板级断电、重新上电和可选重启流程。

| 项目 | 常规休眠 | 主域掉电场景 |
| --- | --- | --- |
| 配置 | `SLP_POWER_DOWN_MAIN_EN == STD_OFF` | `SLP_POWER_DOWN_MAIN_EN == STD_ON` |
| 安全域任务 | `Pmu_Sleep_State_Task()` | `Pmu_Only_Sleep_Mcu_State_Task()` |
| 主域供电 | 不执行该 demo 的 PMIC 断电操作 | 隔离主域，再按板级配置控制 PMIC 断电 |
| 恢复方式 | 安全域醒来后唤醒主域，继续恢复流程 | 主域重新上电、等待稳定、解除隔离、唤醒主域，并执行已启用的可选软件重启 |
| 业务上下文 | 按 suspend/resume 路径恢复 | 是否保留取决于掉电范围、DDR 保持及启动实现；原进程继续运行需有对应实现依据 |
| 成功日志 | `M57TEST-SAFETY-PMU-00001 Test Success` | `M57TEST-SAFETY-PMU-00002 Test Success` |

固定流程位于 `SafetyIsland/mcal/mcal_example/examples/Demo/Pmu_Demo.c:120–167`。掉电分支先通过任务确认主域 ready 并转入 `MAIN_SUSPEND_COMPLETE`，再由 core0 执行板级掉电及后续安全域休眠（`SafetyIsland/mcal/mcal_drv/Pmu/src/pmu.c:299–324`）：

```text
主域 ready -> 可选 Reset_DeInit -> 主域隔离 -> PMIC 断电
-> 安全域休眠 -> 唤醒 -> PMIC 上电 -> 等待 20 ms
-> 解除隔离 -> 主域唤醒 -> 可选软件重启 -> 成功日志
```

## 掉电分支配置条件

- `SLP_POWER_DOWN_MAIN_EN` 在 `SafetyIsland/mcal/mcal_config/generated/include/Pmu_Cfg.h:58` 默认配置为 `STD_OFF`；设置为 `STD_ON` 选择 demo 的主域掉电分支。
- PMIC 控制受 `SUPPORT_TEST_CASE_MCAL_DIO` 控制。示例使用 `DioConf_DioChannel_DioChannel_TPU254XX_MPQ7920_PWRON`，以 `STD_LOW` 断电、`STD_HIGH` 上电；实际供电操作需要此分支启用并匹配板级电路。仅启用 `SLP_POWER_DOWN_MAIN_EN` 不能保证主域实际断电。
- `SUPPORT_TEST_CASE_DEMO_RST` 控制 `Reset_DeInit()` 和 `Main_Sys_Sw_Restart()`。`SLP_POWER_DOWN_MAIN_EN == STD_ON` 本身不代表必定执行软件重启。
- `Power_Down_Iso_Dis_Set(true)` 在断电前设置隔离与相关电源控制；重新上电后调用 `Power_Down_Iso_Dis_Set(false)` 恢复连接，再调用 `Pmu_Power_Down_Main_Wakeup()`。
- 示例中的 `Mcal_DelayMs(20U)` 用于重新上电后等待电源稳定。20 ms 是 SDK 示例值，实际板级要求取决于电源时序。

固定流程与配置条件可直接讲解。涉及某块板是否真正掉电、DDR 是否保持或业务是否原地恢复时，使用用户提供的板级供电、镜像配置及观测建立结论。

## 成功日志与打印条件

日志位于 SDK 相对路径 `SafetyIsland/mcal/mcal_example/examples/Demo/Pmu_Demo.c` 的 `Pmu_Demo()` 中：

| 日志 | 打印条件 | SDK 位置 |
| --- | --- | --- |
| `M57TEST-SAFETY-PMU-00001 Test Success` | `SLP_POWER_DOWN_MAIN_EN == STD_OFF`；`Pmu_Sleep_State_Task()` 返回 `MAIN_RESUME_COMPLETE`；在 core1 执行 | `Pmu_Demo.c:157–163` |
| `M57TEST-SAFETY-PMU-00002 Test Success` | `SLP_POWER_DOWN_MAIN_EN == STD_ON`；core0 在主域掉电流程中从 `Pmu_Only_Sleep_Mcu_State_Task()` 返回 `MAIN_RESUME_COMPLETE`，完成主域上电、解除隔离及唤醒流程，执行已启用的可选重启步骤 | `Pmu_Demo.c:120–151` |

常规路径打印代码：

```c
state = Pmu_Sleep_State_Task();
if (MAIN_RESUME_COMPLETE == state) {
    if (Core_ID_1 == Mcal_GetCoreID()) {
        printf("M57TEST-SAFETY-PMU-00001 Test Success\n");
    }
}
```

主域掉电分支完成恢复流程后打印：

```c
printf("M57TEST-SAFETY-PMU-00002 Test Success\n");
```

## 如何判断

这两条日志均在唤醒恢复后打印，可作为对应 SDK 测试流程完成的明确提示。

常规路径中，`Pmu_Sleep_State_Task()` 在 `R5f_Start_Sleep_Set()` 返回后才返回 `MAIN_RESUME_COMPLETE`（`SafetyIsland/mcal/mcal_drv/Pmu/src/pmu.c:197–219`）。`R5f_Start_Sleep_Set()` 在 core0 和 core1 分别执行 WFI，再恢复资源（`SafetyIsland/mcal/mcal_drv/Pmu/src/pmu_hw.c:240–311`）；WFI 前后没有直接打印“休眠成功”的日志。

日志的可见性取决于工程是否运行 `Pmu_Demo()`、启用哪个编译分支、实际 core 模式与串口输出。`00001` 限定在 core1 打印，因此缺少该日志本身不能判定失败，lock-step 模式也不能要求出现 core1 的成功提示。

回答固定日志问题时直接给出日志与条件；只有用户要求判断某次实际板端结果时，才结合本轮日志、功耗或硬件状态和业务恢复情况分析。成功日志说明执行到恢复后的测试完成点，实际进入并保持目标低功耗状态需对应板端观测。
