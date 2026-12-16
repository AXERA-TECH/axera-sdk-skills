# 主域 PSCI / ATF 休眠唤醒通用流程

## 适用范围

用户确认：主域通过 PSCI 进入 ATF 后的休眠与唤醒软件流程，在本 skill 所覆盖的所有支持休眠唤醒的平台和 OS 场景下共用，包括 `M57 Linux + AUTOSAR`、`M57 QNX + AUTOSAR` 和 `AX637R Linux + RT-Thread`。默认 AX637 主线不支持休眠唤醒，不因共用资料而改变其能力。

共用范围从主域 OS 交给 PSCI/ATF 开始，到 ATF 返回 OS 恢复入口结束。不同 OS 的应用 API、内核挂起函数、恢复入口符号及安全域任务实现仍由对应场景说明，不能把 Linux 函数名作为 QNX 接口。

共用的是固件主线，不代表所有配置分支相同。M57 QNX 需要 [QNX force-sleep 配套](platforms/m57/qnx-force-sleep.md)：build / ATF 与 AUTOSAR 两侧宏、cluster/PLL 配置、CPU 请求状态检查、置 force 位及唤醒/失败清除均按该专题解释。

本文件是上述固件流程的唯一通用说明。固定流程问答直接读取本文并引用 skill 资料，无需提供或读取 SDK 源码。共用关系依据用户确认；M57 源码采样依据和具体地址、函数、宏见 [M57 实现定位](platforms/m57/atf-suspend-resume.md)，这些值不作为其他平台配置。未执行其他平台源码核对、固件构建或板端验证。

## 主域进入休眠

```text
主域 OS 完成挂起准备，保存上下文与恢复入口
-> PSCI SYSTEM_SUSPEND -> ATF / BL31
-> 校验、协调 CPU / cluster / system 状态，保存 OS 重入信息
-> 平台休眠回调：中断接口、cluster 与子系统低功耗准备
-> 将关键休眠和恢复代码搬运到 OCM，配置各核恢复入口
-> 缓存维护，关闭 EL3 MMU，转到 OCM 执行
-> DDR 低功耗 -> CPU 系统低功耗
-> 设置 CPU core powerdown enable -> 屏障 -> WFI
```

### PSCI 与平台准备

`SYSTEM_SUSPEND` 要求调用者是系统内最后一个 ON CPU；OS 在交接前协调次核并传入自己的恢复入口物理地址。ATF 保存非安全世界重入信息、协调各级电源状态，再执行平台休眠回调。pending interrupt 可使请求在最终 WFI 前提前退出。

平台回调处理 GIC CPU interface、cluster 和相关子系统的硬件低功耗准备。这一层不替代 OS 的设备与业务挂起，也不能把软件/PMU 状态 OFF 等同于板级 PMIC 已断电。

### OCM 搬运与最终 WFI

DDR 在休眠期间不可按正常运行状态访问，因此进入 DDR 低功耗前，把关键休眠、早期恢复和次核路径搬运到 OCM，并完成缓存维护。配置 CPU 恢复入口和 BL31 warm boot 地址后，再转到 OCM 执行。

OCM 中先配置 DDR 低功耗，再配置 CPU 系统低功耗，最后设置核 powerdown 并执行 WFI。DDR 低功耗后的执行路径不能依赖 DDR 内普通代码、栈或外部辅助函数；具体搬运范围和链接布局属于平台构建配置。

## 与安全域衔接

主域的休眠开始通知让安全域开始等待，不代表主域已完成 ATF 深度休眠。安全域依据主域硬件 ready 条件进入自身休眠，不把 ready 描述成 ATF 通过软件消息发送的完成 ACK。

M57 QNX 启用 force-sleep 时，安全域先确认 CPU 请求状态并置 force 位，再检查实际主域 ready；唤醒请求之后还需配套清除 force。具体顺序见上述 QNX 专题，不套用为所有平台的默认分支。

唤醒源先使安全域恢复，安全域再设置主域硬件唤醒请求，主域进入 OCM 早期恢复路径。安全域核间协调按 AUTOSAR 或 RT-Thread 场景资料处理；它与主域 CPU 次核上线是不同流程。

具体唤醒类型、资源和配置读取对应平台资料；共用主域固件流程不将 M57 的 TIMER/GPIO 配置复制为 AX637R 配置。

## 主域唤醒恢复

```text
安全域发起主域硬件唤醒
-> OCM 中的 core 恢复入口
-> 释放/恢复 CPU 系统相关状态，唤醒 DDR 并恢复其访问条件
-> 跳转 BL31 warm boot 入口
-> PSCI warm boot 处理 -> suspend finisher
-> 平台恢复：GIC 与子系统，启用中断接口
-> 准备非安全世界上下文，退出 EL3
-> OS 预先登记的恢复入口
-> OS 恢复上下文、次核、设备和业务
```

早期 CPU/DDR 恢复在 OCM 内完成，DDR 可访问后才回到 BL31 的正常执行路径。平台恢复按其调用表执行，不假设所有子系统恢复都是休眠顺序的严格逆序，也不假设 GIC 恢复必定采用全量寄存器快照。

关键区别是：成功 powerdown 唤醒经过 OCM、BL31 warm boot 和 OS 恢复入口，而不是从原 SMC 调用顺序直接返回。这是 suspend/resume，不是重新执行完整冷启动；前提是所需内存内容与恢复信息保持有效。

## 次核与其他模式

系统休眠前由 OS 协调次核，恢复后再启用。次核的 CPU_ON 与系统休眠核的 suspend finisher 是不同路径：BL31 warm boot 根据 ON_PENDING 等状态选择 CPU_ON 或 suspend 恢复处理。具体核数、RVBAR 地址和 reset/中断控制位属于平台配置。

上述流程针对系统级休眠，不把普通 `CPU_SUSPEND`、CPU_OFF、standby 或 Linux `s2idle` 当作相同入口。各平台状态校验及能力宏按实现定位资料说明；共用流程本身不代表任意模式都会进入 DDR 低功耗。

## OS 入口示例

Linux 已收录的调用是 `psci_system_suspend_enter()` -> `cpu_suspend()` -> `PSCI SYSTEM_SUSPEND`，传入 `cpu_resume` 物理地址；ATF 恢复后经 `cpu_resume` 返回挂起上下文。`s2idle` 不执行这条平台 enter，实际模式由 `/sys/power/mem_sleep` 决定。

QNX 的应用 API、PMU/RPMSG 和 powerman 两阶段提交已收录在 [QNX 资料](platforms/m57/qnx.md)。完成自身挂起准备后进入同一固件主线，ATF 返回 QNX 登记的 OS 恢复入口；OS 内部最终 SMC 调用栈和恢复入口符号尚未确认，涉及这些细节时再补充工程资料。

## 注意事项

- 固件必须向 OS 暴露所需 PSCI 能力，恢复入口、BL31 布局、OCM 搬运代码和保持内存必须有效；实际地址与条件宏按平台配置，不跨平台套用。
- 休眠准备后其他使用者不能覆盖 OCM 执行代码或恢复入口；低功耗阶段新增日志、栈访问和辅助调用需考虑 DDR、UART 与时钟是否仍可用。
- 发送开始通知、PSCI 提前返回或单个状态变更不证明执行到最终 WFI。按 OS 交接、ATF、OCM、DDR/CPU PMU、BL31 warm boot、OS 恢复入口分段判断。
- 超时保护、错误返回、自动回滚和成功日志以已收录实现为准，不从通用流程推定这些机制存在。
- 主域固件恢复、OS 恢复和业务恢复分别判断；实际低功耗深度、功耗与驻留时间需要本轮板端观测。
- 板级 PMIC 断电需要额外的上电、稳定等待、解除隔离和恢复设计；通用 suspend/resume 不保证任意断电范围下 DDR 或原业务上下文仍然保留。
