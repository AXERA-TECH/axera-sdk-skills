# M57 QNX + AUTOSAR 休眠唤醒

## 范围与读取顺序

适用于 `M57 QNX + AUTOSAR`。2026-10-15 核对 QNX SDK 当前工作树：主域使用 `axera_pmu`、`libax_pmu.so.1`、`powerman` 和 `axera_rpmsg_pmu`；安全域仍为 AUTOSAR，与 Linux 场景共用代码。共用代码不代表所有构建宏相同。

固定问答直接引用本文及关联资料，无需再次提供或读取 SDK 源码。当前工程修改、具体 OS 内核入口或未收录调用路径再按用户工程核实。本文未执行 SDK 构建或板端验证。

| 问题 | 读取资料 |
| --- | --- |
| QNX 应用接入、回调、锁、跨域通知、日志 | 本文后续章节 |
| 模块先后顺序、完整顺序数组、模块枚举及配置位置 | [QNX 模块调度顺序](qnx-dispatch-order.md)，区分公共 ID、私有分组与运行时数组 |
| QNX 特殊配置、WFE/SEV、主域 ready 或 force-sleep 清除 | [QNX force-sleep](qnx-force-sleep.md)，包含 build / ATF / AUTOSAR 配套配置 |
| TIMER/GPIO 类型、具体资源与动态配置 | [AUTOSAR 唤醒源](autosar-wakeup.md)，代码与 Linux 场景一致 |
| 安全域休眠、单/双核、mailbox、主域掉电、成功日志 | [AUTOSAR 休眠状态](autosar-sleep-status.md)；启用 force-sleep 时叠加上述专用路径 |
| 主域 OS 交给固件后的 OCM、DDR、warm boot | [PSCI / ATF 通用流程](../../atf-suspend-resume.md)，QNX 配置差异见 force-sleep 专题 |

## 应用接口与组件职责

本文已收录 QNX 场景的应用休眠 API 和 PMU/powerman 协调接口。下文“OS 内部最终 SMC 调用栈和恢复入口符号尚未确认”仅限定内核实现细节，不影响上述接口的资料覆盖范围。

应用和驱动链接 `libax_pmu.so.1`，通过 QNX 消息传递访问命名服务 `axera_pmu`。只有协调服务直接使用 `powman_*`，业务模块不另行接入 powerman。

| 公共 API | 用途与约束 |
| --- | --- |
| `AX_SYS_RegisterEventCb` | 注册模块回调和用户数据；回调处理 `AX_NOTIFY_EVENT_SLEEP`、`AX_NOTIFY_EVENT_SLEEP_FAIL`、`AX_NOTIFY_EVENT_WAKEUP`，返回处理结果 |
| `AX_SYS_UnregisterEventCb` | 注销回调；事务进行中限制注册/注销，业务按接口返回值处理 |
| `AX_SYS_WakeLock` | 对已注册连接的锁计数加一，业务未就绪时阻止提交休眠 |
| `AX_SYS_WakeUnlock` | 对该连接计数减一，必须与加锁配对；不是 Linux 的命名 wake lock 节点 |
| `AX_SYS_Sleep` | 同步发起一次事务，服务延迟回复至休眠/恢复回调周期结束或失败；不是发完通知立即返回 |

锁按连接计数，连接断开会清理其锁。同进程同模块重复注册会被拒绝；不同进程可注册相同模块 ID。回调内不得递归调用 `AX_SYS_Sleep()`；已有休眠事务时新请求会被拒绝。等待 `AX_SYS_Sleep()` 的线程与执行回调的线程不同，应用自身同步仍需避免互相等待。

## 正常休眠与唤醒流程

```text
业务注册回调、正常运行，按需持有/释放 wake lock
-> AX_SYS_Sleep -> libax_pmu -> axera_pmu
-> 核对必需参与者（默认 AX_ID_RPMSG_PMU 已注册）
-> 按调度序列发送 SLEEP 回调，等待各参与者返回
   -> RPMSG 回调向 AUTOSAR 发送 PMU_SUSPEND_START
-> 有界等待 wake lock 清零
-> powman_edge("allow_suspend")，只协商 axera_pmu 的 on=0
-> 收到 suspend 模式请求，重新订阅模式变化
-> 再次检查锁、必需参与者和当前事务
-> powman_set_current_mode() 确认该 request 的模式
-> powman_edge("commit_suspend") -> CPU callout 2 -> CPU callout 6
-> QNX OS 完成自身挂起并交接 PSCI / ATF
-> OCM / DDR / CPU 低功耗，AUTOSAR 按硬件 ready 进入休眠
-> 唤醒源 -> AUTOSAR 恢复并唤醒主域（配套清除 force-sleep）
-> OCM / BL31 warm boot -> QNX 登记的 OS 恢复入口
-> no_suspend 策略 CPU callout 3，恢复次核后协商 on=1
-> axera_pmu 按逆序发出 WAKEUP 回调
   -> RPMSG 回调发送 PMU_RESUMNE_END
-> 完成事务并回复 AX_SYS_Sleep，业务检查返回值及恢复状态
```

`allow_suspend` 与 `commit_suspend` 是两个阶段：前者不能直接停 CPU。协调服务在确认 suspend 模式前先重新订阅通知，避免快速唤醒遗漏模式事件；不能将流程简写成一次通知后立即 WFI。

CPU callout 编号及次核恢复顺序来自当前 SDK 策略 XML；未据此确认 QNX OS 内部最终 SMC 调用栈或恢复入口符号。固件部分使用通用流程，返回 QNX 登记入口，不写成 Linux `cpu_resume`。

### 回调顺序与失败恢复

默认顺序来自 `header/external/ax_global_type.h` 的 `AX_MOD_ID_LIST` / `AX_MOD_ID_E`，按 ID 数值升序；`ax_pm_dispatch_order.h` 仅对部分模块分组强制排序，不是完整模块顺序表。完整数组及生成算法见 [QNX 模块调度顺序](qnx-dispatch-order.md)。默认分发策略为串行 WAIT，平台另配策略时以构建选择为准。当前序列 RPMSG 在 SLEEP 先通知，在逆序 WAKEUP 时最后通知；它仍通过普通模块回调执行。模块回调顺序与 powerman 的电源模式 / CPU callout 顺序是两层配置。

- 单次回调等待上限 `CALLBACK_TIMEOUT_MS = 10000`，SLEEP 回调完成后等待锁清零上限 `SLEEP_WAKELOCK_TIMEOUT_SEC = 10`；不是整个事务十秒超时。
- 提交前准备失败，对已成功执行 SLEEP 的参与者逆序发 `SLEEP_FAIL`；回调超时但仍在执行的参与者需按服务的迟到完成/回滚逻辑收敛，不能认为超时已取消其代码。
- 已调用提交路径后的恢复使用 `WAKEUP`，包括提交报错但已进入该阶段的恢复；不能统一归为 `SLEEP_FAIL`。恢复时个别回调失败仍会继续其他参与者，事务失败不等同于自动恢复全部业务。

## RPMSG 与 AUTOSAR

`axera_rpmsg_pmu` 使用 `SampleEpt_PMU_ID` 端点，消息为 `src` 和 `cmd` 两个字段。以下命令值与 AUTOSAR 对应，不套用 AX637R RT-Thread 的握手扩展：

| 场景 | 命令 | 值 |
| --- | --- | --- |
| 启动握手 | `PMU_HANDSHAKE` | `0` |
| SLEEP 回调 | `PMU_SUSPEND_START` | `1` |
| SLEEP_FAIL 回调 | `PMU_SUSPEND_FAIL` | `2` |
| WAKEUP 回调 | `PMU_RESUMNE_END` | `3` |

`PMU_RESUMNE_END` 保留实际源码拼写。启动先重试握手发送，成功后注册 `AX_ID_RPMSG_PMU`。发送失败会触发重新绑定/注册尝试；SLEEP 发送失败还会尝试发送 FAIL。接收线程记录收到的命令，不是等待安全域休眠完成的 ACK。发送成功只说明传输调用成功，安全域仍要等待主域硬件 ready。

安全域唤醒类型仅列 TIMER 和 GPIO（DEB GPIO），动态配置仍使用全局 `Wakeup_Source` 与 `Wakeup_Source_Init(&Wakeup_Source)`；具体中断、时钟前提按共用资料。

## 启动、日志与手动验证

当前 `m57-demo.build` 的顺序为：启动 `powerman` 并等待 `/dev/power/mgr`，启动 `axera_pmu` 并等待 `/dev/name/local/axera_pmu`，再启动 `io-sock` 等模块；RPMSG 驱动启动并出现 `/dev/rpmsg` 后启动 `axera_rpmsg_pmu`。仅看到 PMU 服务节点不代表跨域参与者已经注册，应再看 RPMSG 的 REGISTERED/READY 日志。

板端可使用下列现有工具；发起休眠前先在 AUTOSAR 配好唤醒源并具备恢复手段：

```sh
pmu_test --log-level info
slog2info | grep -E 'AX_PM|AX_RPMSG_PMU'
pmu_test -s
# 等价的单项测试入口
pm_test -c sleep
```

日志检查 `API_SLEEP_BEGIN`、`TRANSACTION_BEGIN`、SLEEP 回调、suspend/awake 模式、WAKEUP、`API_SLEEP_END` 及其返回值，异常关注 `PREPARE_FAIL`、`SLEEP_LOCK_TIMEOUT`、`RECOVERY_FAIL` 和 RPMSG 发送失败。QNX 主域链路完成只代表软件事务结果；硬件是否实际进入低功耗，结合 AUTOSAR 成功日志、ready 状态及板端功耗/唤醒观测判断。

QNX 场景**没有 Linux 那套跨域休眠/唤醒耗时统计功能**。驱动虽有 `cost_us`、`total_cost_us` 本地诊断字段，不能据此承诺跨域分段统计或纯休眠/纯唤醒延迟；安全域 `SLP_WAKEUP_TIME_CONSUMED_EN` 开启也不等于 QNX 主域已接入完整统计。不要给 QNX 提供 Linux 的 `/proc`、debugfs 或 sysfs 测时命令。

服务在 ready 后退出，同次启动内由 `/dev/shmem/axera_pmu.boot_guard` 拒绝再次启动，需系统重启恢复。不要将重启协调服务作为通用修复操作。`pm_test -all` 包含此类终止性测试，不作为普通休眠演示命令。

## 参考 SDK 证据

以下路径相对 QNX SDK 根目录。采样 `kernel/osdrv` revision `37b0d302d`；build、ATF 与 AUTOSAR 的版本及配置见 force-sleep 专题。版本用于追溯，不代表客户工程实际构建。

| 文件 | 定位与结论 |
| --- | --- |
| `kernel/osdrv/private_drv/axera_pmu/lib/pmu_client.c` | `AX_SYS_RegisterEventCb`、`set_wake_state`、`AX_SYS_Sleep`、`AX_SYS_UnregisterEventCb`：应用 API、IPC、同步等待及回调限制 |
| `kernel/osdrv/private_drv/axera_pmu/driver/axera_pmu.c` | `prepare_sleep`、`notify_clients`、`rollback_sleep_clients`、`process_modes`：回调、锁、两阶段提交及失败恢复；文件顶部定义超时与必需模块 |
| `kernel/osdrv/private_drv/axera_pmu/include/ax_pm_dispatch_order.h` | 分组和顺序合成；逆序恢复复用同一序列 |
| `kernel/osdrv/private_drv/axera_rpmsg_pmu/driver/axera_rpmsg_pmu.c` | 命令枚举、`send_cmd`、`rpmsg_pmu_callback`、`main`：0–3 协议、握手和模块注册 |
| `build/scripts/init_scripts/etc/system/config/powerman/pm_policy_m57.xml` | `allow_suspend` / `commit_suspend` / `no_suspend`：模式协商与 CPU callout 顺序 |
| `kernel/qnx/configs/m57-demo.build` | PMU 服务在业务之前启动，RPMSG 设备出现后启动跨域模块 |
