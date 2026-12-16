# M57 PSCI / ATF 实现定位

## 范围

主域进入 ATF 后的休眠、OCM 执行、warm boot 与返回 OS 的通用流程维护在 [主域 PSCI / ATF 通用资料](../../atf-suspend-resume.md)。固定流程问答读取通用资料；仅在需要 M57 的函数名、地址、配置或 Linux 入口示例时读取本文件。

以下是 2026-10-12 读取的 M57 `arm-trusted-firmware-2.8.0` 和 Linux `linux-6.1.83` 实现定位，不将具体地址、宏和 Linux 符号作为其他平台或 OS 的配置。未执行 ATF 构建或板端验证，SDK revision、实际 BL31 布局与最终 DTB 未确认。

## 源码证据

`A` 为 SDK 相对路径 `boot/atf/arm-trusted-firmware-2.8.0`，`M` 为 `A/plat/axera/m57`，`K` 为 `kernel/linux/linux-6.1.83`。行号用于定位采样版本。

| 文件 | 定位与作用 |
| --- | --- |
| `K/kernel/power/suspend.c:413–490` | 挂起设备、停次核、关中断、syscore、平台 enter 与恢复 |
| `K/drivers/firmware/psci/psci.c:486–524` | `cpu_suspend()` 包装、SYSTEM_SUSPEND、Linux 恢复物理入口、能力探测 |
| `K/arch/arm64/kernel/suspend.c:94–150`、`K/arch/arm64/kernel/sleep.S:101–160` | 保存上下文与 `cpu_resume` 返回路径 |
| `A/services/std_svc/std_svc_setup.c:117–133`、`A/lib/psci/psci_main.c:154–195` | SMC 分发、SYSTEM_SUSPEND 参数和在线核检查 |
| `A/lib/psci/psci_suspend.c:154–245`、`:279–334` | 通用休眠协调、平台回调、恢复到非安全世界 |
| `M/m57_pm.c:130–229`、`:253–324`、`:338–476` | OCM 搬运、系统休眠与恢复、PSCI 平台操作表 |
| `M/aarch64/m57_on_ram_func.S:8–181` | 次核 OCM 路径、系统 WFI、DDR 恢复、BL31 跳转 |
| `M/drivers/ddr_sys/ddr_sys.c:12–166`、`M/drivers/cpu_sys/cpu_sys.c:5–25` | DDR/CPU 硬件低功耗与早期恢复 |
| `M/drivers/wakeup/wakeup.c:7–16`、`M/m57_gicv2.c:118–127` | 子系统恢复与 GICv2 初始化 |
| `M/include/m57_def.h:81–102`、`M/platform.mk` | RVBAR/OCM 地址与平台源码构建路由 |

## Linux 入口示例

```text
suspend_enter -> 设备 noirq 挂起 -> pm_sleep_disable_secondary_cpus
-> 关本核中断 -> syscore_suspend -> 检查 pending wakeup
-> suspend_ops->enter -> psci_system_suspend_enter
-> cpu_suspend(0, psci_system_suspend)
-> PSCI SYSTEM_SUSPEND(cpu_resume 的物理地址)
```

Linux 在 `CONFIG_SUSPEND` 启用且固件报告支持 `SYSTEM_SUSPEND` 时注册 PSCI 平台休眠操作。`m57.dtsi:197–201` 的 PSCI 节点为 `method = "smc"`、默认 `disabled`，需板级 DTS 启用。`mem` 实际模式由 `/sys/power/mem_sleep` 决定，`s2idle` 不执行上述平台 enter。

成功恢复经 `cpu_resume` 返回 `cpu_suspend()`；若 suspend finisher 直接返回 0，Linux 将其转为 `-EOPNOTSUPP`。这些 Linux 函数和返回值不作为 QNX 接口名或行为。

## 平台实现与 OCM 地址

系统级准备依次调用 `m57_pwr_domain_suspend()`、`m57_cluster_pwrdwn_common()`、`m57_system_pwr_domain_save()`，最终由 `m57_pwr_domain_pwr_down_wfi()` 跳入 OCM。

| OCM 代码 | M57 参考地址 |
| --- | --- |
| `core_run_on_ram` | `0x14100000` |
| `second_core_wakeup_from_ram` | `0x14101000` |
| `suspend_on_ram` | `0x14102000` |
| `ddr_sys_sleep` | `0x14103000` |
| `ddr_sys_wakeup` | `0x14104000` |
| `cpu_sys_sleep` | `0x14105000` |
| `core_wakeup_from_ram` | `0x14106000` |

NPU 运行时使用 OCM，因此每次休眠时重新搬运代码；搬运后清理 `NPU_OCM_ADDR` 起始 2 MiB 的 D-cache。ATF 将各核 RVBAR 指向 `CORE_RUN_ON_RAM_ADDR`；最终休眠核另存 `bl31_warm_entrypoint` 到 `CPU_GLB_DUMMY_SW0/1`，并将自身 RVBAR 改为 `CORE_WAKEUP_FROM_RAM_ADDR`。

子系统休眠调用顺序为 `pin_glb -> ISP -> NPU -> VPU -> FLASH -> MM -> PERIPH`；`wakeup_sys()` 恢复顺序为 `PERIPH -> MM -> FLASH -> ISP -> NPU -> VPU -> pin_glb`，不是严格逆序。NPU 分支含 idle 等待和 bypass 配置，不将这些调用等同于全部子系统物理掉电。

`ddr_sys_sleep()` 配置 DDRC port auto sleep、DDRMC deep sleep、时钟/总线低功耗和 no-reset bypass，等待 DDR PMU OFF；`cpu_sys_sleep()` 清 core0 force-on，设置 CPU sleep/idle、硬件中断禁用、no-reset bypass 和 CPU PMU sleep。

恢复入口 `core_wakeup_from_ram` 调用 `ddr_sys_wakeup()`。该函数先释放 CPU PMU sleep、触发 CPU wake，清 CPU LPC/中断禁用，恢复 core0 force-on，清 core1–3 的 RVBAR，再唤醒 DDR、恢复时钟/LPC、取消 DDRC auto sleep 并清 wake 标志。DDR 恢复后从 `DUMMY_SW0/1` 跳回 BL31。

`m57_pwr_domain_suspend_finish()` 在 system-OFF 恢复时调用 `m57_system_pwr_domain_resume()`，先执行 `plat_m57_gic_resume()`，再执行 `wakeup_sys()`，最后启用 GIC CPU interface。`plat_m57_gic_resume()` 初始化 GICv2 Distributor 和 per-CPU 接口；`plat_m57_gic_save()` 为空，不是全量寄存器快照恢复。

## 次核与配置边界

- M57 主域参考配置为 4 个 A55 核，与安全域 split 双核不同。次核 CPU_OFF 后的非 system-OFF 路径清 RVBAR、等待新入口，系统休眠准备将入口改为 OCM `core_run_on_ram`，次核设置恢复入口并执行 powerdown WFI。
- `second_core_wakeup_from_ram` 等待对应中断禁用条件解除及有效 RVBAR。CPU_ON 的 `m57_pwr_domain_on()` 写入 `bl31_warm_entrypoint`，按 reset 状态清中断禁用位或释放 reset；BL31 根据 ON_PENDING 走 CPU_ON finisher。
- `!ARM_BL31_IN_DRAM` 控制 SYSTEM_SUSPEND 状态回调注册；该回调将 level 0–2 设为 OFF。源码的 “fake SYSTEM_SUSPEND / 降到 cluster” 注释与当前执行分支不一致，解释以代码和条件宏为准。
- `SUPPORT_CPU_FORCE_SLEEP` 影响 cluster powerdown 位与 PLL force 配置。QNX 要求的 build / ATF / AUTOSAR 配套、CPU 请求状态与 force 位清理由 [QNX force-sleep](qnx-force-sleep.md) 维护。`m57_validate_power_state()` 将普通 CPU_SUSPEND 的 level 2 强制设为 RUN；`m57_cpu_standby()` 为空。
- NPU idle、DDR/CPU PMU state、DDR 时钟状态及次核入口等待没有对应函数内超时；`m57_pm.c` 忽略子系统调用返回值，不能假设自动回滚。
- 已收录 ATF 入口无固定“休眠成功”或“恢复成功”打印；固定安全域日志见 [AUTOSAR 休眠状态资料](autosar-sleep-status.md)。具体配置与日志属于 M57，不作为 AX637R 安全域实现。
