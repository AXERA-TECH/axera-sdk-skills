# AXHelix PCIe 硬件拓扑、DTS、Proc 与参数速查表

本文件汇总 AXHelix 对外公开且经当前源码核验的 PCIe 关键映射，供配置与诊断按需查阅。

## 1. 四控制器能力与互斥矩阵

| Controller | DTS RC 节点 / `ctrl-id` | SPL 枚举值 | 最高版本 | 物理宽度 | PHY 共享与互斥约束 |
| --- | --- | --- | --- | --- | --- |
| **PCIe5_0** | `pcie0_rc` (`0`) | `PCIE5_0` (x4) / `PCIE5_0_X8` (x8) | PCIe 5.0 (32 GT/s) | x4 或 x8 | x4 仅占 PHY0；**x8 占 PHY0+PHY1，与 `PCIe5_1` 严格互斥（`-EBUSY`）** |
| **PCIe5_1** | `pcie1_rc` (`1`) | `PCIE5_1` | PCIe 5.0 (32 GT/s) | x4 | 占用 PHY1；**不可与 `PCIe5_0 x8` 同时启用** |
| **PCIe5_2** | `pcie2_rc` (`2`) | `PCIE5_2` | PCIe 5.0 (32 GT/s) | x4 | 独立 PHY2；常用于 SSD/NVMe RC 或 C2C/EP |
| **PCIe3** | `pcie3_rc` (`3`) | `PCIE3` | PCIe 3.0 (8 GT/s) | x1 | **共享 ComboPHY**，与其他 ComboPHY 外设互斥（`-EBUSY`）；板级 RC DTS 需显式设 `max-link-speed = <3>;` |

- AXHelix EP 标准 PCI ID：Vendor ID `0x1f4b`，Device ID `0x8860`（`lspci -d 1f4b:`）。
- ROM USB 下载模式 USB ID：`32c9:1000`（若出现该 USB 设备说明卡未从 NOR 正常进 SPL）。

## 2. 验证通过的 Lane Reversal 接线表

表中行号为本端物理 lane，单元格值为对端 lane，`-` 表示未连接；**TX 与 RX 线序必须一致**。

### x4 控制器

| 本端 lane | 原始 | 全反转 | 局部反转 | x2 低位 | x2 低位反转 | x2 高位 | x2 高位反转 | x1 L0 | x1 L1 | x1 L3 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 3 | 1 | 0 | 1 | - | - | 0 | - | - |
| 1 | 1 | 2 | 0 | 1 | 0 | - | - | - | 0 | - |
| 2 | 2 | 1 | 3 | - | - | 0 | 1 | - | - | - |
| 3 | 3 | 0 | 2 | - | - | 1 | 0 | - | - | 0 |

### x8 控制器（PHY0 = lane 0–3，PHY1 = lane 4–7）

| 本端 lane | 原始 | 全反转 | x4 低位 | x4 低位反转 | x4 高位 | x4 高位反转 | x2 低位 | x2 低位反转 | x2 高位 | x2 高位反转 | x1 高位 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 7 | 0 | 3 | - | - | 0 | 1 | - | - | - |
| 1 | 1 | 6 | 1 | 2 | - | - | 1 | 0 | - | - | - |
| 2 | 2 | 5 | 2 | 1 | - | - | - | - | - | - | - |
| 3 | 3 | 4 | 3 | 0 | - | - | - | - | - | - | - |
| 4 | 4 | 3 | - | - | 0 | 3 | - | - | - | - | - |
| 5 | 5 | 2 | - | - | 1 | 2 | - | - | - | - | - |
| 6 | 6 | 1 | - | - | 2 | 1 | - | - | 0 | 1 | - |
| 7 | 7 | 0 | - | - | 3 | 0 | - | - | 1 | 0 | 0 |

> 拆分为双 x4 时：`PCIe5_1` 接 x2 支持 `01`/`10`/`23`/`32`；`PCIe5_0` 仅用 x4 PHY 接 x2 仅支持 `01`/`10`，**不支持 `67`/`76`**。

## 3. Linux DTS 关键属性（源码核验）

| 节点 / Compatible | 关键属性 | 说明与易错点 |
| --- | --- | --- |
| `axera_pcie_phy` (`axera,axhelix-pcie-phy`) | `ref-pad-clk-en`（bool） | 存在=外部 PAD REFCLK；缺失=片内 PLL |
| `axera_pcie_phy` (`axera,axhelix-pcie-phy`) | `sris-enable`（bool，兼容 `sris_enable`） | 存在=SRIS；缺失=CC 共参考时钟 |
| `pcie{0..3}_rc` (`axera,axhelix-pcie-rc`) | `ctrl-id`（u32: `0..3`） | **必须是 `ctrl-id`，切勿误写 `ctl-id`** |
| `pcie{0..3}_rc` | `num-lanes` / `max-link-speed` | `pcie3_rc` 必须设为 `num-lanes = <1>; max-link-speed = <3>;` |
| `pcie{0..3}_rc` | `reset-gpios`（可选） | PERST# GPIO，常用 `GPIO_ACTIVE_LOW`；未接时省略 |
| `pcie{0..3}_rc` | `msi-map` | 必填，AXHelix RC 不支持 INTx `interrupt-map` |
| `pcieep_runtime` (`axera,pcieep-runtime`) | `type = "host-ep"` / `"c2c-map"` | 仅用于 Slave Linux 运行态资源绑定，不控制 SPL 早期建链 |

## 4. 真实 `/proc` 诊断树（以当前驱动源码为准）

### 4.1 Host 侧（`/proc/ax_proc/pcie/host/`，按 KO 归属自动挂载）

加载 `ax_pcieh_core` 与 `ax_pcieh_xfer` 后即生效，**被动读 `/proc` 不要求加载 `ax_pcieh_dbg`**（`ax_pcieh_dbg` 仅提供 `/dev/pcieh_dbg` 供 `pcie_tool` 主动任务使用）：

```text
/proc/ax_proc/pcie/host/
├── help | version | summary | cards | log_level               [core]
├── sysdump/{header_source,header_size,data_source,data_size,path} [core]
└── cardN/
    ├── summary | topology | devices                           [core]
    └── devN/
        ├── status | lifecycle | irq | bar | atu | mcap | backend [core]
        ├── handshake | keepalive | heartbeat_timeout | log_level [xfer]
        ├── msg/{status,rings,ports,stats}                     [xfer]
        ├── hdma/{status,channels,queues,tasks,stats,windows,regs} [xfer, backend=hdma]
        ├── axdma/{status,windows,tasks,stats}                 [xfer, backend=axdma]
        └── perf/status                                        [xfer]
```

> 兼容提示：较老版本的 Host 驱动可能仍使用 `mmio/` 和 `dma/` 目录名；`scripts/collect_pcie_diag.sh` 与 `scripts/parse_pcie_diag.py` 同时兼容新旧布局。`hdma/regs` 为显式慢节点（权限 0440），常规轮询避免高频读取。

### 4.2 Slave 侧（`/proc/ax_proc/pcie/ep/`，需加载 `ax_pcieep_dbg`）

```text
/proc/ax_proc/pcie/ep/
├── help | version | role | summary | control
└── devN/
    ├── summary | status | handshake | channels | irq | atu | events | snapshot | control
    ├── mmio/{status,stats,ring,ports,control}
    ├── dma/{status,channels,tasks,stats,regs,control}
    └── perf/status
```

### 4.3 VNet 侧（Host 与 Slave 共用）

```text
/proc/pcie_net/<ifname>/{link,rings,stats}
```

## 5. 常用模块参数与关键路径

| 模块 | 参数 | 类型与默认 | 用途 |
| --- | --- | --- | --- |
| `ax_pcieh_core` | `bar0_size_mb` | uint，默认 `1`（须 2 的幂） | 通过 ReBAR 设置 BAR0 大小（MiB） |
| `ax_pcieh_core` | `p2p_enable` | bool | 启用多卡 P2P 能力 |
| `ax_pcieh_xfer` | `log_level` | int（0–7） | 动态调整 xfer 日志级别（也可写 `devN/log_level`） |
| `ax_pcieh_xfer` | `p2p_atu_region` | uint | 指定 P2P 使用的 ATU region |
| `ax_pcieh_xfer` | `remote_chip_id` | uint | C2C 远端芯片 ID 配置 |
| `ax_pcieh_dbg` | `log_level` | int（0–7） | 调整 Host diag 日志级别 |
| `ax_pcieep_core` | `backend_mode` | string | 指定 Slave backend 模式 |
| `ax_pcieep_xfer` | `pcieep_root_chip_id` / `pcieep_c2c_required` | uint / bool | C2C 级联根芯片 ID 与强依赖开关 |

- Host PAC 默认路径：`/lib/firmware/axcl/axhelix_card.pac`
- Host/Slave 诊断设备节点：`/dev/pcieh_dbg`、`/dev/pcieep_dbg`
- Slave 服务配置与启动：`/etc/pcie/pcie_server.conf`、`pcie_server --foreground --config /etc/pcie/pcie_server.conf`
