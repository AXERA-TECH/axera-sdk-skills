# 吞吐异常与传输层（HDMA / MMIO / VNet）诊断

本规则用于定位 **L4（数据面吞吐偏低、波动、校验失败、丢包与通道瓶颈）** 问题。**前提**：L1 链路已稳定在 L0 且无持续 AER 误码，L3 设备状态为 `READY`。

## 1. 先对齐 6 项基线口径（Gate 3，禁止跨口径对比）

在判定“带宽是否异常”之前，必须逐一核对以下 6 项并对照 `knowledge_base/perf-baselines.md`：

1. **实际协商链路**：`lspci -vvv` 的 `LnkSta`（例如 Gen4 x4 理论单向峰值远高于 Gen4 x2 或 Gen3 x4；链路降宽一半带宽直接腰斩）。
2. **MPS / MRRS**：`lspci -vvv` 的 `DevCtl: MaxPayload`（128B / 256B / 512B）与 `MaxReadReq`（512B–4096B）；MPS=128B 对小包/高并发吞吐影响显著。
3. **宿主形态**：物理机裸机 vs KVM/VFIO 虚拟机（vCPU 数量、中断重映射、内存虚拟化会降低峰值并放大抖动）。
4. **通道与协议类型**：裸 HDMA 传输 vs VNet TCP/IP 协议栈 vs MMIO 控制面（三者设计目标与数量级完全不同）。
5. **并发度与块大小**：HDMA `queue-depth`（1 / 4 / 16）、`size`、SG 段数；VNet TCP 流数（`-P 1` vs `-P 4`）与 MTU（1500 vs 9000）。
6. **样本长度**：短批次（如 64 KiB × 5000）受瞬时调度影响波动大，不能单凭一轮短批次判定退化，须以多轮中位数及长批次（如 64 KiB × 65536）确认。

## 2. HDMA 吞吐与数据校验诊断

### 2.1 方向与通道映射（避免看反）

HDMA 引擎位于 Slave 侧，因此硬件读写与 Host 视角相反：
- **`PCIEH_DMA_H2D`（`h2e`：Host → Slave）** → 硬件 `DMA_READ`（通道 0–7，proc 中 `rd.*`）。
- **`PCIEH_DMA_D2H`（`e2h`：Slave → Host）** → 硬件 `DMA_WRITE`（通道 8–15，proc 中 `wr.*`）。

### 2.2 标准化复测命令（区分校验与纯带宽）

```bash
# 1) 数据正确性校验（注意：--check full 每任务对最终 buffer 校验一次，适合配合低队列与高队列分别跑）
pcie_tool dma --device 0 --direction h2e --size 65536 --count 200 --queue-depth 4 --pattern random --seed 1234 --check full
pcie_tool dma --device 0 --direction e2h --size 65536 --count 200 --queue-depth 4 --pattern random --seed 1234 --check full

# 2) 纯传输带宽压测（长批次，排除短批次抖动）
pcie_tool bandwidth --device 0 --mode dma --direction h2e --size 65536 --count 65536 --queue-depth 16 --sg-count 1 --warmup-count 0 --timeout 60000
pcie_tool bandwidth --device 0 --mode dma --direction e2h --size 65536 --count 65536 --queue-depth 16 --sg-count 1 --warmup-count 0 --timeout 60000
```

> 性能压测前建议保持 VNet 接口 DOWN（避免并发流量争抢通道），记录测试前后 `/proc` 差值。

### 2.3 从 `/proc` 精确定位瓶颈与故障

检查 Host 节点 `/proc/ax_proc/pcie/host/cardN/devN/hdma/`（并核对 `backend` 确认为 `hdma`）：

| 观测文件与关键字段 | 异常特征 | 根因与排查方向 |
| --- | --- | --- |
| `status` | `state!=READY` 或 `desc_pool!=ready` | 握手未完成或 BAR4 descriptor pool 未就绪 |
| `channels` | `aborts > 0`、`resets > 0`、空闲后仍 `RUNNING` 或 `prod != cons` | 通道硬件异常或完成中断丢失；可追加读取 `hdma/regs` 核对 `status`（正常空闲停止态为 `0x3`）与 `int_status` |
| `queues` | `pending` 长期堆积、`errors > 0` | 上层提交速率超出通道消化能力或出现终态错误；检查是否所有请求挤在单个低 `queue-depth` |
| `stats` | `req_error > 0`、`rd/wr.frontier_anomalies > 0` | 存在传输错误或完成前沿异常；需结合 `dmesg` 检查 DMAR/MSI-X/链路错误 |
| `windows`（多芯 C2C） | `switches` / `defers` 飙升 | 跨芯片动态 HDMA window 频繁切换争抢，并发请求被迫暂缓；排查多芯静态 aperture 覆盖或对齐访问地址 |
| `sg-count` 与块长 | 单次 USER_VA / 多段 SG 拆分后 descriptor 数量巨大 | LLP 每段按 1 MiB 拆分（`Σ ceil(len/1MiB) + 1`），1 MiB 共享 pool 紧张或大块未对齐导致额外映射开销；尝试连续 DMA buffer 或调大单块长度 |

## 3. MMIO 控制面与消息通道诊断

MMIO 仅用于控制命令、状态同步和小包消息（`CTRL` / `DATA` / `DEBUG`），**不用于大块数据搬运**。

### 3.1 检查 Host `msg/` 与 Slave `mmio/` 统计

Host 路径：`/proc/ax_proc/pcie/host/cardN/devN/msg/{status,rings,ports,stats}`；Slave 路径：`/proc/ax_proc/pcie/ep/devN/mmio/{status,stats,ring,ports}`。

| 字段异常 | 含义与排查方向 |
| --- | --- |
| `enabled=0` 或 `valid=0` | 对应通道未完成握手初始化，或 `wp - rp > size` 出现指针异常 |
| `ring_full > 0` | 发送方写入快于接收方消费；核对 `rings` 中 `used_bytes`、`high_watermark` 与接收端 `rx_irq` 是否触发 |
| `invalid_magic > 0` | 共享 ring 内存被覆盖、映射偏移错位或跨复位未同步 |
| `no_handle > 0` | 对端往未注册 handle 的 port 发送消息，检查两端 port 协商逻辑 |
| `stale_drop > 0` | 跨 reset/generation 的过期事件被丢弃，结合 `lifecycle` 确认是否发生过复位 |
| `wp_update_timeout` / `rp_update_timeout`（Slave） | 对端消费停滞或 PCIe 读写阻塞 |

### 3.2 主动验证命令

```bash
pcie_tool mmio --device 0 --channel ctrl  --type verify --size 1024 --count 100 --pattern random --check full
pcie_tool mmio --device 0 --channel data  --type verify --size 1024 --count 100 --pattern random --check full
pcie_tool mmio --device 0 --channel debug --type verify --size 1024 --count 100 --pattern random --check full
```

## 4. VNet（PCIe 虚拟网卡）吞吐与丢包诊断

### 4.1 接口识别与正确配网/切 MTU 顺序

1. **按 PCI 位置反查接口名**：Host 端 `ax-vnet0` 常被 udev 重命名（如 `enp2s0` / `ens6`），用 `ls /sys/bus/pci/devices/<BDF>/net/` 确认实际名；启用 NetworkManager 的系统应设为 unmanaged 避免地址被改写。
2. **修改 MTU 的强制顺序**（常见坑）：
   - 必须**先将两端接口 DOWN → 先改 Host 端 MTU → 再改 EP 端 MTU → 最后两端 UP**。
   - 原因：EP 驱动 `change_mtu` 会校验 Host 共享 MTU；先改 EP 端会直接返回 `EINVAL`，两侧 MTU 不一致时发送大包会导致 `rx_dropped` 与超时。
   ```bash
   # Host 侧
   ip link set <host_if> down
   ip link set <host_if> mtu 9000
   # Slave 侧
   ip link set ax-vnet0 down
   ip link set ax-vnet0 mtu 9000
   # 两端拉起并验证无分片大包
   ip link set <host_if> up && ip link set ax-vnet0 up
   ping -c 5 -M do -s 8972 <ep_ip>
   ```

### 4.2 吞吐排查与 `/proc/pcie_net/<ifname>/` 核对

读取两端 `/proc/pcie_net/<ifname>/{link,rings,stats}`：

| 现象 / 指标 | 排查重点 |
| --- | --- |
| 加载 `ax_pcieh_vnet` 返回 `-11`（`-EAGAIN`） | Slave 尚未进入 `READY`，等待 `status` 为 `READY` 后再加载 |
| `link` 非 `UP` 或 carrier=0 | 确认 Slave 侧已加载 `ax_pcieep_vnet.ko` 且两端均已 `ip link set ... up` |
| 单流 `iperf3 -P 1` 远低于多流 `-P 4` 且波动大 | 属典型单核 TCP 软中断与队列并发受限；先用 `iperf3 -P 4 -t 10 -O 2`（MTU 9000）评估稳态带宽，区分单流波动与底层 HDMA 退化 |
| `dma_error > 0` 或 `dma_reset > 0` | 底层 HDMA 发生错误，立即回查 L4 HDMA 与 L1/L2 链路及 DMAR 日志 |
| `h2e_shared_full` / `e2h_shared_full` / `dma_submit_enospc` / `tx_stop` 高频增长 | 对端收包 NAPI 消费不过来或 ring 背压；检查 `poll_budget_exhausted` 与 CPU/IRQ 亲和性 |
| `rx_refill_fail > 0` | 接收端内存分配压力或 SKB 回收受阻 |
| `stale_generation > 0` | 期间发生过设备复位，须重建网络与连接 |

> **隔离原则**：当 VNet 吞吐偏低时，先停掉 `iperf3` 并用 `pcie_tool bandwidth --mode dma` 验证裸 HDMA 持续带宽；若裸 HDMA 达标而 VNet 偏低，问题在网络协议栈/MTU/流数/IRQ 绑核，而非 PCIe 物理链路或 HDMA 硬件。
