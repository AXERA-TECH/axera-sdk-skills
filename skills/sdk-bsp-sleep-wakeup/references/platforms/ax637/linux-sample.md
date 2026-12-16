# AX637R Linux sample 与 APP 集成

适用于 `AX637R Linux + RT-Thread`，版本与构建边界见 [平台入口](../ax637.md)。系统软件提供 sample 用于不带客户 APP 的休眠演示，也作为 APP 同学接入 IPC、SYS 休眠和恢复握手的参考；不是必须独立启动的产品 APP。

## 源码与构建产物

| 文件（相对 SDK 根目录） | 用途 / 定位 |
| --- | --- |
| `msp/sample/rpmsg_pmu/axera_rpmsg_pmu.c` | 43–63 协议和 endpoint；253–299 建立 endpoint / 握手；301–396 请求处理和恢复握手；398–538 父子进程与清理 |
| `msp/sample/rpmsg_pmu/Makefile` | 分别调用 dynamic / static makefile |
| `msp/sample/rpmsg_pmu/Makefile.dynamic` | `sample_rpmsg_pmu`，链接 `-lax_sys` |
| `msp/sample/rpmsg_pmu/Makefile.static` | `sample_rpmsg_pmu_s`，链接 `libax_sys.a`；不表示所有依赖均静态链接 |
| `msp/component/sys/ax_sys_api.c:1471` | `AX_SYS_Sleep()` 调用 `ax_sys_try_sleep()` |
| `msp/component/sys/sys_pm.c:146–268` | SYS 跨进程协调、wakeup_count、写 `state=mem`、恢复协调 |
| `SafetyIsland/rt-thread/bsp/m57/applications/rpmsg_pmu_sample/rpmsg_pmu_sample.c` | 注册接收回调、HANDSHAKE / GOODBYE 处理、`pmu_sleep` 命令 |
| `SafetyIsland/rt-thread/bsp/m57/drivers/ipc/cfg/Ipc_cfg.c:221–233` | `SampleEpt_PMU_ID` 固定地址及 core0 link |

Makefile 安装目录为 rootfs 的 `/bin/`。使用 SDK 已有平台构建环境，在 `msp/sample/rpmsg_pmu` 执行 `make`；`PLATFORM`、库及头文件输出路径由 SDK 构建配置提供，本资料没有执行完整 SDK 构建。

## 两侧协议

| 方向 | 负载 / 含义 |
| --- | --- |
| Linux -> RT-Thread | 4 字节 `struct pmu_request`：`magic=0xAA`、`cmd`、两个零保留字节 |
| Linux -> RT-Thread | `HANDSHAKE=0x02`：启动或恢复后通知客户端已就绪 |
| Linux -> RT-Thread | `GOODBYE=0x03`：客户端退出，安全域 `pmu_reset()` 回到 IDLE |
| RT-Thread -> Linux | 同结构 `ACK=0x04`，响应接受的 HANDSHAKE |
| RT-Thread -> Linux | `uint32_t type=0x10`（`PMU_MSG_SLEEP_REQ`），请求调用 SYS 休眠 |

安全域头文件还定义 GET_STATUS，但接收 switch 没有对应状态查询实现，问询状态时使用驱动日志，不把宏定义当成已实现接口。

Linux endpoint 名称为 `axera_rpmsg_pmu`，`src=0x33`、`dst=0x13`；安全域 `SampleEpt_PMU_ID` 本地为 `0x13`、远端为 `0x33`，link 为 `ChanRcore0ToKernel_0`，不依赖 NS 动态广播。Linux 通过 control ioctl 创建 endpoint，再按 name/src/dst 扫描 `/sys/class/rpmsg` 找到实际 `/dev/rpmsg*`，不硬编码 endpoint 设备号。

该协议与 M57 Linux 内核 `PMU_HANDSHAKE/PMU_SUSPEND_START/...` 通知协议分开，不能按命令名称相似混用负载。参考 Linux sample 只识别收到的 `uint32_t 0x10`，不等待或解析 ACK；安全域打印握手完成也未以 ACK 发送成功为条件。若要确认双向协议投递，结合发送失败日志和实际状态观测。

## 不带客户 APP 的演示

先部署选好 GPIO / TIMER 的 RT-Thread 固件并确认 RPMSG 通道可用；配置见 [唤醒源](rtthread-wakeup.md)。同时确认 Linux `/sys/power/state` 提供 `mem`，并核对 `/sys/power/mem_sleep` 的实际选择；进入本文的 PSCI / ATF 平台低功耗路径应使用对应的 deep 模式，不能仅凭写入 `mem` 就推断进入了 ATF。随后在 Linux 运行：

```bash
sample_rpmsg_pmu -R 0
```

也可使用 `sample_rpmsg_pmu_s -R 0`。`-R` 接受 0 或 1，默认 0，分别选择 `/dev/rpmsg_ctrl0` 或 `/dev/rpmsg_ctrl1`；当前参考安全域 endpoint 固定在 core0 link，因此演示采用 0。选 1 前需有相匹配的安全域 endpoint 配置，不能据参数存在就认定本参考配置在两个核都可运行。

主域打印 endpoint 初始化信息，安全域出现 `[PMU] Handshake with Linux completed` 后才可请求休眠：

- GPIO：一次有效触发请求休眠，随后释放到非触发电平；看到 `sleep latency` 后，再用下一次有效触发唤醒。
- TIMER：在 RT-Thread shell 执行 `pmu_sleep`；确认主域 ready 后开始计时，达到配置秒数后唤醒。

恢复后 Linux `AX_SYS_Sleep()` 返回并再次发送 HANDSHAKE，安全域打印本轮唤醒时延及握手日志。详细判断与超时见 [状态与交互](rtthread-sleep-status.md)。这套命令用于已确认配置的板端演示，本资料未执行板端测试。

## Linux sample 生命周期

```text
AX_SYS_Init
  -> 创建 endpoint，重试打开（最多 50 次，间隔 10 ms）
  -> fork
     子进程 sample_pmu：发送初始 HANDSHAKE -> poll/read
       -> 收到 0x10 -> AX_SYS_Sleep
       -> 返回成功 -> 再次 HANDSHAKE -> 继续 poll
       -> 退出时发送 GOODBYE，关闭自身 fd
     父进程 rpmsg_pmu_sup：转发 SIGINT/SIGTERM，waitpid
       -> 子进程被信号终止时补发 GOODBYE
       -> destroy endpoint、close、AX_SYS_Deinit
```

父子进程是示例的退出清理设计，APP 集成可以使用现有任务/线程承接事件，不必照搬 fork。硬杀父子两个进程不能保证 GOODBYE 或清理执行；端点地址及状态需按实际退出结果检查。

## APP 集成入口

1. 参与 SYS 协调的 APP 进程完成 `AX_SYS_Init()`，按自己的模块 ID 使用 `AX_SYS_RegisterEventCb()` 注册休眠和恢复回调。此 sample 本身没有业务回调，不会替客户停止采集、推理、编码或其他业务。
2. 保留一个休眠控制入口接收 `0x10`；在普通任务/线程上下文调用 `AX_SYS_Sleep()`。业务回调只负责本模块停机、状态保存、解锁和恢复，不在回调里再次调用休眠入口。
3. 沿用 sample 的固定 endpoint 地址、HANDSHAKE 和 GOODBYE 生命周期。APP 自己占用该 endpoint 后不要再启动独立 sample 争用同一地址。
4. `AX_SYS_Sleep()` 返回后重新发送 HANDSHAKE；业务恢复状态另行确认。正常退出时注销回调、通知 GOODBYE、释放 endpoint 和 SYS 资源。

这些为基于源码的集成建议；具体模块停止/恢复 API 与资源依赖由客户 APP 决定。sample 已使用 `AX_SYS_Init()`，直接复用该示例时保留原有初始化与退出清理，不额外重复初始化。

### SYS 层语义与限制

`AX_SYS_Sleep()` 使用进程内互斥锁。`ax_sys_try_sleep()` 先通过共享状态等待各参与进程处理 SLEEP，再读写 `/sys/power/wakeup_count`，写 `/sys/power/state` 的 `mem`，返回后发布 WAKEUP 并等待恢复回调。普通 Linux 设备 PM 和 PSCI / ATF 在内核路径内执行，固件阶段见 [通用资料](../../atf-suspend-resume.md)。

- SYS 的正常休眠/恢复回调等待预算各约 2 秒（休眠在 `AXSYS_SLEEP_TEST` 下约 50 秒）；超时仅告警并继续，不能理解为 callback 错误会自动回滚。
- 休眠回调返回值被忽略，恢复回调错误仅记录；注册回调并不建立可靠的业务成功 ACK。回调在 SYS PM 工作线程执行并持有跨进程信号量，应避免长时间阻塞和递归休眠。
- `wakeup_count` 读失败会返回错误，且可能发生在业务已处理 SLEEP 后；该分支没有发布 WAKEUP，APP 需考虑业务恢复。
- `wakeup_count` 写失败仅告警，`state` 写失败未向调用方传递；函数末尾返回 0。因此 sample 再次握手或 `AX_SYS_Sleep()==0` 均不足以独立证明发生过实际休眠。
- 若有 wake lock 或其他进程未就绪，延迟可能超过安全域 2.5 秒休眠确认预算；先解决阻塞和业务协调，再按产品需求评估超时参数，不能只调整日志或以 shell 返回值作为成功依据。

证据：`sys_pm.c:109–136,146–268,394–434`；本资料记录现有行为，未修改 SDK 代码或验证客户业务。
