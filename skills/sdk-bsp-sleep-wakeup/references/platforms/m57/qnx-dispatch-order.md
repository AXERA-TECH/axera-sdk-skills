# M57 QNX 模块调度顺序

适用于 `M57 QNX + AUTOSAR`。2026-10-16 按参考 SDK 工作树补充；路径均相对 QNX SDK 根目录，行号仅用于定位采样版本。固定问答直接使用本文，无需重新读取客户 SDK；当前工程修改或版本差异再按用户工程核对。未执行 SDK 构建或板端验证。

## 默认顺序与局部强制排序

回答“模块休眠顺序怎么定义 / 在哪里配置 / 其他模块按什么顺序”时，先说明默认顺序的定义位置，再说明局部覆盖；仅展示强制排序分组不能回答完整顺序问题。

| 层次 | 定义位置与作用 |
| --- | --- |
| 所有模块的默认顺序依据 | `header/external/ax_global_type.h` 的 `AX_MOD_ID_LIST` 指定模块名称和数值，展开为 `AX_MOD_ID_E`；未强制调整的模块按 ID 数值升序执行，不按宏书写顺序 |
| 部分模块的强制排序 | `kernel/osdrv/private_drv/axera_pmu/include/ax_pm_dispatch_order.h` 的 `AX_PM_DISPATCH_ORDER_LIST` 仅定义局部强制排序组；组作为连续块插入默认序列 |
| 完整顺序的存储结果 | `kernel/osdrv/private_drv/axera_pmu/driver/axera_pmu.c` 的 `ax_pm_sleep_sequence[]` 在启动时合成，不是另一个静态全模块配置表 |

例如，未分组的 `CE=2`、`EFUSE=5`、`NPU=6`、`VENC=7` 之间保持 `CE -> EFUSE -> NPU -> VENC` 的相对顺序。它们不是在强制分组宏中补配，而是使用公共枚举数值给出的默认顺序。

通用问答应明确给出上述两个定义文件。用户单独问“枚举在哪”时直接给公共头文件；单独问“完整顺序数组在哪”时给驱动数组定义和填充入口。回答保留 SDK 相对路径并引用本资料，不拼接个人源码根目录作为文件链接。

## 按问题定位

| 用户要找的内容 | SDK 相对路径与位置 |
| --- | --- |
| 完整模块名称与数值 | `header/external/ax_global_type.h:357`，`AX_MOD_ID_LIST(ENTRY)` |
| 模块枚举类型 | 同文件 `:458`，`AX_MOD_ID_E`；由上述宏展开生成 |
| 部分模块的强制分组排序配置 | `kernel/osdrv/private_drv/axera_pmu/include/ax_pm_dispatch_order.h:21`，`AX_PM_DISPATCH_ORDER_LIST(ENTRY)`，仅覆盖局部默认顺序 |
| 完整运行时顺序数组定义 | `kernel/osdrv/private_drv/axera_pmu/driver/axera_pmu.c:45`，`ax_pm_sleep_sequence` 和有效项计数 |
| 完整序列生成算法 | `ax_pm_dispatch_order.h:102`，`ax_pm_sleep_sequence_fill()` |
| 数组填充入口 / 启动调用 | `axera_pmu.c:1390` 的 `ax_pm_sleep_sequence_build()`；启动调用在 `:2723` |
| 休眠 / 恢复使用数组 | `axera_pmu.c:1425` 正序；`:1472` 逆序；回滚遍历在 `:1562` |
| powerman 模式 / CPU callout 顺序 | `build/scripts/init_scripts/etc/system/config/powerman/pm_policy_m57.xml`，不是模块回调排序表 |

## 模块枚举

公共头文件通过 X-macro 显式指定 ID：

```c
#define AX_MOD_ID_ENUM_ENTRY(name, value) name = value,

typedef enum
{
    AX_ID_MIN = 0,
    AX_MOD_ID_LIST(AX_MOD_ID_ENUM_ENTRY)
    AX_ID_BUTT,
    /* for customer*/
    AX_ID_CUST_MIN = 128,
    AX_ID_CUST1 = AX_ID_CUST_MIN,
    AX_ID_CUST2,
    AX_ID_CUST3,
    AX_ID_MAX = 255
} AX_MOD_ID_E;
```

采样 `AX_MOD_ID_LIST` 的完整模块清单如下，按 ID 数值排列，便于核对默认顺序；不是最终休眠顺序：

| 模块 | ID | 模块 | ID |
| --- | --- | --- | --- |
| `AX_ID_ISP` | 1 | `AX_ID_CE` | 2 |
| `AX_ID_RPMSG_PMU` | 4 | `AX_ID_EFUSE` | 5 |
| `AX_ID_NPU` | 6 | `AX_ID_VENC` | 7 |
| `AX_ID_JENC` | 9 | `AX_ID_SYS` | 11 |
| `AX_ID_IVPS` | 13 | `AX_ID_MIPI` | 14 |
| `AX_ID_DMA` | 16 | `AX_ID_VIN` | 17 |
| `AX_ID_USER` | 18 | `AX_ID_IVE` | 21 |
| `AX_ID_ALGO` | 27 | `AX_ID_ENGINE` | 28 |
| `AX_ID_SENSOR` | 34 | `AX_ID_NT` | 35 |
| `AX_ID_VPP` | 37 | `AX_ID_GDC` | 39 |
| `AX_ID_BASE` | 40 | `AX_ID_THERMAL` | 41 |
| `AX_ID_3A_AE` | 42 | `AX_ID_3A_AWB` | 43 |
| `AX_ID_3A_AF` | 44 | `AX_ID_AXGZIPD` | 45 |
| `AX_ID_RESERVE` | 46 | `AX_ID_CVE` | 47 |
| `AX_ID_HSM` | 48 | `AX_ID_LPWM` | 49 |
| `AX_ID_DIAG` | 50 | `AX_ID_VGP` | 51 |
| `AX_ID_APP` | 52 | `AX_ID_MIPI_TX` | 53 |
| `AX_ID_TSYNC` | 54 | `AX_ID_AVM` | 55 |
| `AX_ID_GPIO` | 56 | `AX_ID_OSPI` | 57 |
| `AX_ID_CLK_MNR` | 58 | `AX_ID_DWMAC` | 59 |

`AX_ID_BUTT` 在该样本中为 60；客户 ID 范围为 128–255，`CUST1/2/3` 分别为 128/129/130。宏中书写位置不等于 ID 数值顺序，例如 `AX_ID_RPMSG_PMU=4` 写在 `AX_ID_ISP=1` 前面。模块 ID 是公共 ABI，不应通过修改 ID 数值调整私有休眠依赖。

## 局部强制排序配置

以下是采样私有头文件的全部强制分组配置，仅含需要覆盖默认顺序的模块，不是所有模块的完整顺序表：

```c
#define AX_PM_DISPATCH_ORDER_LIST(ENTRY) \
    ENTRY(0, AX_ID_RPMSG_PMU) \
    ENTRY(0, AX_ID_DIAG) \
    ENTRY(0, AX_ID_USER) \
    ENTRY(0, AX_ID_ISP) \
    ENTRY(0, AX_ID_LPWM) \
    ENTRY(1, AX_ID_IVPS) \
    ENTRY(1, AX_ID_IVE) \
    ENTRY(1, AX_ID_VGP) \
    ENTRY(1, AX_ID_VPP) \
    ENTRY(1, AX_ID_GDC)
```

`ENTRY(group, module_id)` 的第一个参数是分组标识，不是直接的全局优先级。组内按宏中的书写顺序排列，每个 ID 只能属于一个组；宏使用 `#ifndef` 允许构建覆盖，具体工程以实际展开值为准。

同文件 `:38` 的 `static const AX_MOD_ID_E ax_pm_dispatch_order[]` 只承载上述显式分组成员，末尾还带 `AX_ID_MIN` 哨兵；它不是包含所有默认模块的最终顺序数组。

## 完整运行时数组

驱动中的定义为：

```c
static AX_MOD_ID_E ax_pm_sleep_sequence[AX_ID_MAX + 1];
static unsigned ax_pm_sleep_sequence_count;
```

启动时调用以下入口填充，并记录有效项数；不是静态逐项初始化，遍历应使用 count 而不是整个数组容量：

```c
static void ax_pm_sleep_sequence_build(void)
{
    ax_pm_sleep_sequence_count = ax_pm_sleep_sequence_fill(
        ax_pm_sleep_sequence, AX_ID_MAX + 1U);
}
```

`ax_pm_sleep_sequence_fill()` 的规则为：

1. 升序扫描 `AX_ID_MIN + 1 <= id < AX_ID_BUTT`，之后扫描 `AX_ID_CUST_MIN <= id <= AX_ID_MAX`。
2. 遇到已配置组的第一个成员时，按宏顺序将整组作为连续块插入；之后遇到已插入的成员不重复添加。
3. 未分组 ID 按数值升序添加。该扫描包含数值范围内没有具名枚举的槽位，并不只遍历公共宏的具名模块。

例如，扫描到 `AX_ID_ISP=1` 时插入组 0：`RPMSG_PMU -> DIAG -> USER -> ISP -> LPWM`；扫描到 `AX_ID_IVPS=13` 时插入组 1：`IVPS -> IVE -> VGP -> VPP -> GDC`。两组之间仍有未分组 ID，不可把两个组直接连接成完整列表。若分组表为空，则保持纯数值顺序。

该数组是模块 ID 的调度序列，不是本次参与进程列表。`notify_clients()` 按序列查找已注册客户端，未注册的 ID 不产生回调，同一模块 ID 也可能有多个进程参与；不能把枚举数量或数组项数当作回调数量。

## 分发与系统提交的区别

- SLEEP 使用完整序列正序，WAKEUP 使用逆序；提交前准备失败时，对已完成 SLEEP 的参与者逆序执行 SLEEP_FAIL / 回滚。
- WAIT / ASYNC 决定是否等待当前回调再分发后续模块，不改变上述序列。采样生产默认串行 WAIT，私有策略入口为 `axera_pmu.c` 的 `AX_PM_DISPATCH_POLICY_LIST`。公共头文件的 `AX_MOD_PM_ACK_CONFIG_LIST` 被标为历史兼容快照，不作为 QNX 运行时策略的权威入口。
- 回调顺序不是启动顺序或注册顺序。调整模块依赖使用私有分组配置；按组排序只约束分发次序，ASYNC 下还需按业务依赖设置等待屏障。
- 模块准备及锁检查完成后，才由 powerman 的 `allow_suspend` / `commit_suspend` 组织系统挂起。XML 的 CPU callout 顺序与模块回调排序分别维护。

事务、回调超时与失败恢复边界见 [QNX 资料](qnx.md)；force-sleep 配套见 [QNX force-sleep](qnx-force-sleep.md)。
