# AX637R RT-Thread 休眠状态与交互

适用于 `AX637R Linux + RT-Thread`，版本见 [平台入口](../ax637.md)。以下 `R` 指 `SafetyIsland/rt-thread/bsp/m57`，主要实现为 `R/drivers/pmu/drv_pmu.c` 和 `R/applications/rpmsg_pmu_sample/rpmsg_pmu_sample.c`。

## 两域分工

参考 RT-Thread PMU 驱动在主域休眠期间继续运行，负责 workqueue、轮询 ready、GPIO / timer 中断及主域唤醒；本文件没有安全域自身进入 WFI、掉电、双核休眠或 mailbox 恢复的流程。这里的 SLEEP_OK 表示观察到主域 power-down ready，不表示 RT-Thread 已经休眠。

Linux 用户态 sample 负责与安全域握手，接收休眠请求并调用 `AX_SYS_Sleep()`；内核及 PSCI / ATF 执行主域低功耗路径。样例不是主域外部供电切断 / 冷启动演示。

## 正常流程

```text
RT-Thread device init: 初始化唤醒源、中断、work，状态 IDLE
RT-Thread app init: 注册 SampleEpt_PMU_ID 接收回调
Linux sample: AX_SYS_Init -> 创建并打开 RPMSG endpoint -> HANDSHAKE
RT-Thread: pmu_set_ready -> READY，发送 ACK

GPIO 有效触发或安全域 pmu_sleep
  -> 提交 pmu_btn_work
  -> READY -> SLEEPING
  -> IpcSendData: uint32_t PMU_MSG_SLEEP_REQ (0x10)
Linux sample: 收到 0x10 -> AX_SYS_Sleep
  -> SYS 应用协调 -> Linux suspend -> PSCI / ATF -> 主域低功耗
RT-Thread: 轮询 Main_Pwr_Down_Ready
  -> ready 为 1 -> SLEEP_OK
  -> TIMER 模式此时启动 timer

下一次 GPIO 有效触发或 timer 到期
  -> ISR 清中断并提交 work
  -> SLEEP_OK -> WAKING
  -> pmu_wakeup_main_cpu
Linux: 固件恢复 -> 内核恢复 -> SYS 恢复协调 -> AX_SYS_Sleep 返回
Linux sample: 重新发送 HANDSHAKE
RT-Thread: pmu_set_ready -> READY，发送 ACK，完成本轮
```

入口 `pmu_trigger_sleep()` 只在 READY 时提交 work；GPIO ISR 直接提交同一 work，由状态机区分休眠、唤醒或忽略。GPIO 模式下的 `pmu_sleep` 可请求休眠，但该命令在 SLEEP_OK 时不会唤醒，需使用 GPIO；TIMER 模式下用该命令请求休眠并等待 timer 唤醒。

证据：`drv_pmu.c:210–247,300–419,423–457,537–565`；安全域 sample `:32–65,68–92`；Linux sample 路径见 [Linux sample](linux-sample.md)。

## Ready 与硬件唤醒

| 条件 / 动作 | 驱动中的位置与含义 |
| --- | --- |
| 主域休眠确认 | 读 `SAFETY_GLB_AON_BASE + 0x70` 的 bit 2，`pmu_read_pwr_down_ready()` |
| 发起主域唤醒 | 写 `SAFETY_PMU_BASE + 0xE4` 的 bit 0 |
| 主域 ready | 等待 `SAFETY_GLB_AON_BASE + 0x1C` 非零 |
| CPU power state | 等待 `0x06080008` 低 4 bit 为 0 |
| CPU sleep enable | 等待 `0x06080000` bit 0 清零 |
| 撤销唤醒请求 | 上述条件满足后写 `SAFETY_PMU_BASE + 0xE8` bit 0 |

`drv_pmu.c:81–99,257–287` 为本参考实现的寄存器条件，不能据此推导客户板的外部 PMIC 已断电、所有外设已掉电或 APP 已恢复。其唤醒条件结束后仍需 Linux 用户态重新握手。

## 状态与失败边界

`drv_pmu.h:79–88` 定义：

| 状态 | 含义 / 后续 |
| --- | --- |
| IDLE | 等待 Linux 握手 |
| READY | 可以请求下一轮休眠 |
| SLEEPING | 已发送请求，等待主域 ready |
| SLEEP_OK | 主域 ready 已确认，等待唤醒事件 |
| WAKING | 已发起唤醒，等待硬件条件及重新握手 |
| SLEEP_FAIL | 主域 ready 超时 |
| WAKEUP_FAIL | 硬件唤醒或重新握手失败 |

- 发送休眠请求失败会退回 READY；发送成功仅证明 IPC 发送，不证明主域已休眠。
- 休眠确认每 10 ms 检查一次，最多 250 次，轮询预算约 2.5 秒，另有调度开销。注释的“1s”与常量不一致，回答按常量。
- 三个硬件唤醒条件各自最多 1000 次、间隔 1 ms，每项约 1 秒，不是三个条件合计 1 秒。任一失败会清理唤醒请求并进入 WAKEUP_FAIL。
- 重新握手等待最多 200 次、间隔 10 ms；同时按从 work 中记录的唤醒起点计算 2000 ms 预算，包含硬件唤醒等待，不能理解为硬件等待完成后另有完整 2 秒。实际返回时间受调度影响。
- SLEEPING、SLEEP_FAIL、WAKEUP_FAIL 中的新 HANDSHAKE 被忽略。失败状态不会因重新发送握手自动恢复；`pmu_reset()` 或 reset deinit/reinit 可清理并回到 IDLE，之后重新建立握手。调用清理前先确认主域实际状态，不把软件 IDLE 等同于主域已醒。

证据：`drv_pmu.c:38–51,172–206,210–255,327–413,515–535`。

## 如何通过日志判断

下列为源码中的日志格式，数值为运行时填入，不是已执行的测试结果：

```text
[PMU] rpmsg sample init ok
[PMU] Handshake with Linux completed
[PMU] sleep latency: <N> ms (request to pwr_down_ready)
[PMU] wakeup triggered (<N> ms), waiting for handshake...
wakeup latency: <N> ms (from trigger to re-handshake)
[PMU] Handshake with Linux completed
```

- `sleep latency` 仅在读到主域 ready 并切到 SLEEP_OK 后打印，是本实现明确的主域休眠确认日志；它在进入该状态时打印，不是安全域 WFI 返回后打印。
- `wakeup triggered` 表示三个硬件条件已满足、正等待握手；单独出现它不能证明 Linux 用户态或业务恢复。
- `wakeup latency` 加本轮重新握手日志表示 sample 通路已返回；该时延从 workqueue 唤醒处理起点计时，不包括 ISR 到 work 开始执行的排队延迟，也不是纯内核恢复耗时。
- Linux `[SYS] calling AX_SYS_Sleep...` 只表示开始调用。`AX_SYS_Sleep()==0` 或重新握手本身不能代替本轮 `sleep latency`、内核与实际低功耗观测。

典型失败日志：

```text
[PMU] linux sleep timeout
[PMU] wakeup timeout waiting MAIN_READY
[PMU] wakeup timeout waiting CPU power state
[PMU] wakeup timeout waiting CPU sleep clear
[PMU] wakeup handshake timeout: <N> ms
```

这些常规日志不依赖 `PMU_DEBUG_PRINT`；该调试宏默认被注释，仅控制 `PMU_Debug()` 的附加打印。缺少日志时先区分 driver/sample 是否编入、初始化/握手是否完成、是否收到本轮触发及串口是否可见；不能直接断言休眠成功或失败。

## 集成注意点

- 安全域应在主域不可访问期间暂停主域寄存器和共享资源访问。参考实现的 `pmu_sleep_in_progress()` 在 SLEEPING、SLEEP_OK、WAKING、SLEEP_FAIL、WAKEUP_FAIL 均为真；`R/drivers/reset/reset_process.c:131` 和 `R/drivers/ipc/rpmsg/Ipc.c:1214` 据此跳过复位检查及主域心跳寄存器读取，避免 bus hang。其他客户线程访问主域资源也需自行协调。
- RT-Thread 的 `pmu_sleep` 不检查 `pmu_trigger_sleep()` 是否实际完成，只返回 shell 成功；以状态日志和硬件观测为准。
- sample 的 GOODBYE 清理是监控客户端退出通知，不是 Linux 内核已经关机的证明。参考握手不包含业务恢复校验；客户 APP 恢复结果需另行记录。
- 保持唤醒中断和 workqueue 可运行；不能一边依赖该驱动唤醒主域，一边自行停掉其 timer、复用引脚或阻塞工作线程。
