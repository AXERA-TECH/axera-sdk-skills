# M57 Linux + AUTOSAR 休眠唤醒

## 范围与源码定位

本版基于 2026-10-10 读取的本地源码，覆盖应用业务协调、Linux 自定义流程驱动、MCAL 对端和耗时观测。普通 Linux 模块使用标准 suspend/resume 框架，无需逐模块重述；发生具体设备问题时再定位其 PM 回调。

下表源码路径均相对 M57 SDK 仓库根目录；`K` 表示 `kernel/linux/linux-6.1.83`，`P` 表示 `SafetyIsland/mcal/mcal_drv/Pmu`，`S` 表示 `msp/component/sys`。行号用于定位采样版本。参考问答可直接引用本文件并标明参考 SDK；当前工程分析在用户提供的 SDK 内按符号和所选配置核对。以下事实均为已收录样本，不自动代表用户当前版本。

| 文件 | 证据定位与用途 |
| --- | --- |
| `S/ax_sys_api.c` | 1471–1515：五个应用 API；193–209：统计 fd、IPC 与回调线程初始化 |
| `S/sys_pm.c` | 74–136：模块顺序与回调；146–268：休眠入口；271–388：锁和注册；394–434：跨进程回调线程；495–511、600–648：计数与 IPC 生命周期 |
| `header/external/ax_sys_api.h` | 18：`NotifyEventCallback`；169–173：公开接口 |
| `K/kernel/power/suspend.c` | 64–78：编译开关与时间戳；627–675：PMU 通知与 `enter_state()` |
| `K/drivers/power/supply/axera_rpmsg_pmu/axera_rpmsg_pmu.c` | 45–75：发送/通知；102–149：probe、debugfs、握手；189–226：保留 PM 回调 |
| `K/drivers/power/supply/axera_rpmsg_pmu/axera_rpmsg_pmu.h` | `PMU_REQ_CMD`、`pmu_virt_msg`：消息命令和布局 |
| `K/drivers/soc/axera/slp_time/slp_time.c` | 33–71：同步计时器；73–104：公式；122–149：proc 节点与映射 |
| `P/src/pmu.c` | 116–175：消息状态、唤醒源；197–219：休眠任务；230 起：RPMSG 接收；299–324：主域掉电分支所用任务 |
| `P/src/pmu_hw.c` | 106–135：主域 ready 与唤醒；170–311：R5F 休眠/恢复；324–359：DEB GPIO |
| `P/inc/pmu_type.h`、`P/inc/pmu_reg_sys.h` | 命令/状态结构；224–225：跨域时间戳寄存器 |
| `SafetyIsland/mcal/mcal_config/generated/include/Pmu_Cfg.h` | 57–58：采样开关；64–89：类型、触发枚举与配置结构 |
| `SafetyIsland/mcal/mcal_config/generated/src/Pmu_Cfg.c` | 61–67：引脚/时钟注释及默认 `Wakeup_Source` |
| `SafetyIsland/mcal/mcal_config/generated/include/Gpt_Cfg.h` | 152：GPT_WAKEUP 逻辑 ID；195：对应 ISR 开关 |
| `SafetyIsland/mcal/mcal_config/generated/src/Gpt_PBcfg.c` | 171–184：GPT_WAKEUP 硬件通道与模式；287：硬件到逻辑映射 |
| `SafetyIsland/mcal/mcal_config/generated/include/Port_Cfg.h` | 295–317、411–417：8 个候选引脚的 Port ID |
| `SafetyIsland/mcal/mcal_drv/Irq/inc/Irq.h` | 74、105：TMR32_4 与 DEB GPIO 的 IRQ |
| `SafetyIsland/mcal/mcal_example/examples/Demo/Pmu_Demo.c` | 110–167：周期消息处理与模式分支；170 起：唤醒源和 IRQ 初始化示例 |

该树显示 ARM64 Linux 与 AUTOSAR 4.4 MCAL。Linux 使用 Kconfig/Kbuild；skill 自身检查使用 Linux / Bash / Python。此版只更新资料，未确认 SDK 提交、实际板型、交叉工具链和完整 SDK 构建命令。

## 端到端流程

正常返回路径如下；失败时必须结合下文的实际错误处理判断。

```mermaid
sequenceDiagram
    participant App as Linux 应用
    participant PM as SYS 回调线程 / IPC
    participant Kernel as Linux pm_suspend
    participant R as RPMSG PMU
    participant MCU as MCAL PMU
    App->>PM: AX_SYS_Sleep 发布 SLEEP，等待进程确认
    PM->>PM: 按模块表调用休眠回调
    App->>Kernel: wakeup_count 读写，再写 state=mem
    Kernel->>R: PMU_SUSPEND_START
    R->>MCU: rpmsg_send
    Kernel->>Kernel: enter_state / 标准设备 PM 流程
    MCU->>MCU: 周期接收，等待主域 power-down ready
    MCU->>MCU: R5f_Start_Sleep_Set / WFI
    MCU->>MCU: 唤醒源触发，恢复安全域并按模式唤醒主域
    Kernel->>Kernel: enter_state 返回
    Kernel->>R: PMU_RESUMNE_END 或 PMU_SUSPEND_FAIL
    R->>MCU: 更新主域状态
    App->>PM: state 写返回，发布 WAKEUP
    PM->>PM: 逆序调用恢复回调并确认
```

MCAL 的消息接收和休眠任务由上层周期调度驱动。`Pmu_Demo()` 提供调用示例；实际产品是否调度该 demo 或等价任务需要从工程任务配置确认。通知发送成功仅表示 `rpmsg_send()` 成功，不代表 MCAL 已经执行休眠。

图中 Linux `enter_state()` 内部的固件关键段统一见 [主域 PSCI / ATF 通用资料](../../atf-suspend-resume.md)，与其他支持休眠唤醒的平台和 OS 场景共用。Linux 的 `cpu_resume` 是该 OS 的恢复入口示例；M57 函数、地址和宏见 [M57 实现定位](atf-suspend-resume.md)。固定流程问答直接使用资料，无需 SDK 源码。

## 应用业务接口与接入

| API | 当前实现语义 |
| --- | --- |
| `AX_SYS_Sleep()` | 持有进程内 `g_sys_sleep_lock`，调用 `ax_sys_try_sleep(slp_stat_fd)` |
| `AX_SYS_WakeLock(ModId)` | 按模块表映射名称，写 `/sys/power/wake_lock` |
| `AX_SYS_WakeUnlock(ModId)` | 使用同一名称写 `/sys/power/wake_unlock` |
| `AX_SYS_RegisterEventCb(ModId, pFunction, pData)` | 每进程、每 ModId 一个回调槽；检查 ID 范围、非空回调和重复注册 |
| `AX_SYS_UnregisterEventCb(ModId)` | 清空对应回调与私有数据 |

回调类型为 `AX_S32 (*NotifyEventCallback)(const AX_NOTIFY_EVENT_E event, AX_VOID *pdata)`，处理 `AX_NOTIFY_EVENT_SLEEP` 与 `AX_NOTIFY_EVENT_WAKEUP`。回调按 `mod_wakelock_array` 遍历，注册成功的 ID 还必须在该表中才能收到通知。当前休眠顺序：

```text
LPWM → ISP → CE → NPU → VENC → JENC → AENC → IVPS → VIN → USER
→ IVE → ALGO → ENGINE → AI → SENSOR → NT → VPP → GDC
→ 3A_AE → 3A_AWB → 3A_AF → AXGZIPD → DIAG
```

恢复使用上述逆序；以 `sys_pm.c:74–99` 为准。应用接入时核对业务对该顺序的依赖。休眠回调负责停止新业务、等待正在进行的业务达到可挂起状态、保存业务状态并释放阻止休眠的锁；恢复回调负责恢复所需资源与业务。具体模块的停止/启动 API 由对应业务源码确定。

每个参与进程先完成 `AX_SYS_Init()`，再注册回调；由一个业务控制入口发起 `AX_SYS_Sleep()`，退出前注销回调并执行正常 SYS 清理。初始化会建立共享内存 `/axsys_pm_userspace_sleep`、命名信号量和 PM 线程，参与进程计数来自 `maxlocknum_flag`。`locknum_flag` 是待确认进程数，不是内核 wake lock 数，也不是模块回调数量。

业务需要阻止系统休眠时使用自身模块的 WakeLock，并在业务达到可休眠状态后配对 WakeUnlock。这些 API 使用命名锁，不能推断为引用计数或每进程隔离的锁；同一 ModId 在多个进程中的协调需要业务约定。

### 回调与失败处理的实际边界

- 回调在 PM 工作线程、持有跨进程信号量时执行（`sys_pm.c:405–432`）。保持回调有界；从回调再次调用 `AX_SYS_Sleep()` 或等待依赖该信号量的路径可能形成死锁。
- 休眠等待约 2 秒（`AXSYS_SLEEP_TEST` 时约 50 秒），恢复等待约 2 秒；超时只打印警告并继续。等待次数不是整个函数的超时限制，信号量和 `wakeup_count` 读取仍可能阻塞。
- 休眠回调返回值被忽略；恢复回调返回值仅记录日志，`ax_sys_notify_event()` 返回 0。框架没有基于回调错误自动中止或回滚业务的保证。
- `wakeup_count` 读取失败返回 `AX_ERR_PWR_NOT_READY`，这条路径没有发布 WAKEUP；应用可能已经处理 SLEEP，需检查其状态与恢复安排。
- `wakeup_count` 写失败仅警告，仍继续写 `mem`；`state` 写入结果没有作为函数返回值传出，随后仍发布 WAKEUP，最终返回 0。因此 `AX_SYS_Sleep()==0` 和收到 WAKEUP 均不能单独证明发生过实际休眠。
- 统计 fd 指向 `/proc/ax_proc/slp_stat/state`（`ax_sys_api.c:41,193`），不同于内核跨域统计 `/proc/ax_proc/slp_time/state`。本版只确认应用侧的统计 ioctl 调用，不将两个节点混为一谈。

上述行为是当前源码事实，排查时据此取证；修改行为须按用户的具体修复请求处理。

## Linux 自定义流程驱动

`pm_suspend()` 在 `enter_state()` 前发送 START，返回后依据 `error` 发送 FAIL 或 RESUME_END。两次 notifier 都要求 `NOTIFY_OK`，否则返回 `-EIO`；末尾发送失败还会覆盖原本的返回错误。因此没有注册 PMU notifier 或发送失败，都可能在标准设备流程之外造成失败。

`axera_rpmsg_pmu` 的 platform probe 注册 RPMSG driver；RPMSG channel 名为 `axera,pmu_rpmsg`。channel probe 保存 `pmu_pdev`，注册 blocking notifier，并发送握手。实际流程通知由该 notifier 完成；驱动的 `suspend/resume` 回调只是返回 0 的保留接口。

两侧协议保持现有名称（包含 `RESUMNE` 拼写）：

| 值 | 命令 | MCAL 状态 |
| --- | --- | --- |
| 0 | `PMU_HANDSHAKE` | `MAIN_HANDSHAKE` |
| 1 | `PMU_SUSPEND_START` | `MAIN_SUSPEND_START` |
| 2 | `PMU_SUSPEND_FAIL` | `MAIN_SUSPEND_FAIL` |
| 3 | `PMU_RESUMNE_END` | `MAIN_RESUME_COMPLETE` |

负载包含 `src` 和命令枚举，两侧发送/读取采用 `sizeof(struct pmu_virt_msg)`。变更协议时同时核对布局、端序、编译选项和枚举值。Linux 接收回调当前仅打印消息，不实现休眠 ACK 等待。

debugfs 下的 `axera_rpmsg_pmu-<id>/cmd` 保存测试命令，写 `send_trig` 会发送保存的命令；写入内容本身不是命令参数。该入口直接修改对端状态，不执行应用协调或 Linux 标准挂起流程。仅在已确认的测试场景中使用，定位真实 debugfs 挂载点与 channel ID，避免将单独发送 START 当作完整休眠测试。

### 配置与设备节点

- 流程通知依赖 `CONFIG_RPMSG_AXERA_PMU`，其 Kconfig 依赖 `RPMSG_AXERA`；时间统计还依赖 `CONFIG_AXERA_SLP_TIME`。`suspend.c` 使用 `#ifdef` 而 Kconfig 为 tristate，核对实际 `.config` 中是否内建 `=y`，不能把 `=m` 当作等价配置。
- `drivers/soc/axera/Kconfig:442` 定义统计开关，父 Makefile 路由到 `slp_time/`。如 `m57-tiny_defconfig` 的两项均为 `=y`，且开启 `CONFIG_PM_WAKELOCKS`；defconfig 是示例，不代表当前板端镜像。
- `arch/arm64/boot/dts/axera/m57.dtsi:546–560` 中 `slp_time`（`ax_slp_time`）与 `rpmsg_virt_pmu`（`axera,rpmsg_virt-pmu`）默认 `disabled`。必须核对所选板级 DTS 的覆盖和最终 DTB，再检查 probe、channel 握手及 proc/debugfs 节点。
- 应用固定写 `mem`；具体进入哪种内核模式由当前 `/sys/power/mem_sleep` 与平台支持决定，不能据此认定主域掉电或指定深度休眠。

## MCAL 安全域

安全域休眠步骤、lock-step 与双核 split 区别、核间共享状态协调、TIMER/GPIO 先唤醒 core0 再经 mailbox 唤醒 core1 的顺序，统一维护在 [AUTOSAR 休眠状态资料](autosar-sleep-status.md)。这类固定流程问答直接引用共用资料，无需提供或读取 SDK 源码。

`Pmu_Rpmsg_Process()` 检查 endpoint link，读取消息并校验长度，再由 `pmu_rpmsg_handler()` 更新状态。源码注释提到周期调度和 timeout，但休眠任务没有实现 1 秒超时，实际超时要查调用方。

`Wakeup_Main_Cpu_Core_Reg_Set()` 设置主域唤醒请求，等待 `MAIN_READY_ADDR`、PMU power state 和 CPU sleep 位满足条件，最后清请求。这些等待没有函数内超时；卡住时依据宏与寄存器状态定位，不能仅把它归因于 Linux resume 回调。

采样 `Pmu_Cfg.h:57–58` 为 `SLP_WAKEUP_TIME_CONSUMED_EN=STD_ON`、`SLP_POWER_DOWN_MAIN_EN=STD_OFF`。常规休眠与主域掉电分支的区别、固定执行顺序和配置条件统一维护在 [AUTOSAR 休眠状态资料](autosar-sleep-status.md)，直接读取即可回答，无需 SDK 源码路径；具体板端供电与恢复结果按实际观测判断。

### 安全域成功日志

固定 SDK 的 `Pmu_Demo()` 提供 `M57TEST-SAFETY-PMU-00001 Test Success` 和 `M57TEST-SAFETY-PMU-00002 Test Success` 两条唤醒恢复后的成功提示。具体打印条件、源码位置与判断含义见 [AUTOSAR 休眠状态资料](autosar-sleep-status.md)，这类问答直接使用资料，无需实际源码路径。

### AUTOSAR 唤醒源

TIMER/GPIO 类型、具体资源、配置结构、配置实例与动态配置代码统一维护在 [M57 AUTOSAR 唤醒源](autosar-wakeup.md)，与 M57 QNX + AUTOSAR 共用。涉及这些问题时读取该资料。

Linux 模块 wake lock 用于阻止挂起，MCAL TIMER/DEB GPIO 用于退出睡眠；两者分别取证。

## 跨域耗时统计

`slp_time` 导出 `GetCurrentSyncTime()`：同步计时器高低位合为 64 位，再乘每 tick 125，调用方换算为毫秒。Linux 在进入 `pm_suspend()` 的通知前、`enter_state()` 返回后的通知前取同步时间戳。

MCAL core0 在 WFI 前写 `CHIP_SUSPEND_END_TIMER_BASE`，WFI 后写 `CHIP_RESUME_START_TIMER_BASE`。MCAL 宏对应 FCU `+0x24`、`+0x30`；`Base/inc/Reg_eSys.h:350` 的 FCU 基址 `0x006C4000` 与 Linux 映射一致。

`/proc/ax_proc/slp_time/state` 的输出按以下边界理解：

| 字段 | 实际计算/边界 |
| --- | --- |
| `Kernel Start Sleep Tick` | `k_suspend_time`，Linux `ktime_get()` 转毫秒的入口 tick |
| `Kernel Wakeup Finish Tick` | `k_wakeup_time`，`enter_state()` 返回后的 Linux tick |
| `Sleep Total Time Consumed` | MCAL WFI 前的 FCU tick − Linux 入口同步 tick |
| `Wakeup Total Time Consumed` | Linux 返回后的同步 tick − MCAL WFI 后的 FCU tick |

后两项包含跨域路径，但不包含应用休眠回调/恢复回调，也不表示睡眠驻留时长。前两项与后两项所用时钟不同，不直接交叉相减。末尾 RPMSG 通知也在恢复时间戳之后。

读取统计前确认 Linux 两开关、驱动 probe、MCAL 统计开关和本轮完整 WFI 流程。失败或未真正进入 WFI 时 FCU 值可能属于上一轮；寄存器写入为 32 位，需考虑长时间运行后的回绕，异常的大无符号差值不能当作真实耗时。

## 分阶段排查与板端验证

先定位失败阶段，再补充该阶段证据：

| 现象 | 优先证据 |
| --- | --- |
| 业务回调缺失或等待超时 | SYS 初始化、参与进程数、模块表、注册结果、`PM event begin/ack done`、pending count |
| 卡在回调或 IPC | 工作线程栈、信号量等待、回调重入、进程退出与共享计数 |
| 卡在 `read wakeup_count` | `ax_sys_write_wakelock` 的名称、未释放锁、板端 wakeup source 状态 |
| 标准设备流程前返回 `-EIO` | channel probe、握手、notifier 注册、RPMSG 发送结果 |
| MCAL 未进入 WFI | 周期任务运行、endpoint link、START 接收、主域 ready、双核状态 |
| MCAL 醒来但主域不恢复 | 软件唤醒等待条件、split/lock-step、mailbox、掉电开关与板级电源 |
| 耗时异常或为旧值 | 双侧统计开关、本轮 WFI 时间戳、FCU 地址、单位与回绕 |
| 应用返回成功但未睡眠 | `state` 写入结果、内核失败日志、MCAL 状态与实际功耗/唤醒记录 |

板端操作前确认实际板型、镜像配置、MCAL 周期任务、有效唤醒源和恢复手段。先采集只读信息（节点需实际存在）：

```bash
cat /sys/power/state
cat /sys/power/mem_sleep
cat /proc/ax_proc/slp_time/state
dmesg
```

应用业务测试通过现有程序调用 `AX_SYS_Sleep()`，保存各进程回调、Linux suspend entry/exit、MCAL 状态与本轮耗时。纯内核测试在已确认 `mem` 支持与唤醒源后，可向 `/sys/power/state` 写 `mem`；该测试绕过应用业务协调，单独记录。debugfs 消息注入也作为独立协议测试。

每轮记录请求模式、实际模式、唤醒源、业务恢复结果、失败阶段、返回值与功耗/时延测量条件。正常路径与失败/锁阻塞路径的结论分别取证。此版尚未运行板端命令、SDK 构建或真实休眠唤醒；所有板端能力与耗时均标为待验证。
