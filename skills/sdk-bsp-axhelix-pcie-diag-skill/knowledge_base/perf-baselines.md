# AXHelix PCIe 性能参考基线与对比口径

> 本表数值为特定硬件、链路与内核参数下的实测参考区间，**仅用于同口径量级判断**，不可脱离前提条件直接作为跨平台强制通过门限。单位均为十进制（`GB/s`、`MB/s`、`Gbit/s`）。

## 1. 强制 6 维对齐检查

比较吞吐前必须先记录以下 6 项，任一项不同均不得直接套用下表数值：

1. **链路协商**：`LnkSta` 实际 Speed × Width（例：Gen4 x4 ≠ Gen4 x2 ≠ Gen3 x4）。
2. **TLP 参数**：`DevCtl: MaxPayload`（MPS 128B / 256B / 512B）与 `MaxReadReq`（MRRS）。
3. **运行环境**：物理机裸机 vs KVM/VFIO 虚拟机（vCPU 数、IOMMU/ATS 开关）。
4. **测试路径**：裸 HDMA（`pcie_tool bandwidth --mode dma`）vs VNet TCP（`iperf3`）vs MMIO（`pcie_tool bandwidth --mode mmio`）。
5. **并发与块长**：HDMA `--size` / `--queue-depth` / `--sg-count` / `--count`；VNet MTU 与 `-P` 流数。
6. **干扰源**：测试 HDMA 时 VNet 接口是否保持 DOWN、无其他并发业务。

## 2. 实测参考口径汇总

| 路径 | 实测链路与环境条件 | 参数口径 | 参考吞吐区间 | 说明 |
| --- | --- | --- | --- | --- |
| **HDMA（裸机）** | Gen4 x4，MPS 512B，MRRS 4096B，x86 物理机，`intel_iommu=on pci=noats`，VNet DOWN | 64 KiB，`sg=1`，`q=4`，长批次（4 GiB） | H2E ~4.55 GB/s<br>E2H ~4.97 GB/s | 短批次（312.5 MiB）中位数约 H2E 4.33 / E2H 4.95 GB/s，偶发瞬态低值须多轮复测确认 |
| **HDMA（裸机）** | 同上（Gen4 x4，MPS 512B，物理机） | 64 KiB，`sg=1`，`q=16`，长批次（4 GiB） | H2E ~6.79 GB/s<br>E2H ~6.93 GB/s | 接近 Gen4 x4 协议净带宽（7.88 GB/s）的实用上限 |
| **HDMA（裸机）** | Gen3 x4，物理机参考口径 | 64 KiB，`q=16` | H2E ~3.29 GB/s<br>E2H ~3.44 GB/s | `q=4` 参考约 ~2.6 GB/s；Gen3 x4 理论单向净带宽 3.94 GB/s |
| **HDMA（VFIO VM）** | Gen3 x4，MPS 128B/256B，2 vCPU QEMU/VFIO 虚拟机 | 64 KiB，`q=16` | H2E ~2.83–2.89 GB/s<br>E2H ~2.66–3.10 GB/s | `q=4` 约 1.68–1.81 GB/s；显著受 MPS 与虚拟化开销影响 |
| **VNet TCP（裸机）** | Gen4 x2（降宽状态），MPS 512B，x86 物理机，`pci=noats` | `iperf3 -P 4 -t 10 -O 2`，MTU 1500 | Host→EP ~13.3 Gbit/s<br>EP→Host ~10.2 Gbit/s | TCP 零重传、零 DMA error |
| **VNet TCP（裸机）** | 同上（Gen4 x2，MPS 512B，物理机） | `iperf3 -P 4 -t 10 -O 2`，MTU 9000 | Host→EP ~15.8 Gbit/s<br>EP→Host ~11.0 Gbit/s | 相对 MTU 1500 提升约 8%–18%；单流 `-P 1` 仅 ~1.3–3.3 Gbit/s 且波动较大属正常协议栈受限 |
| **MMIO 控制面** | 控制通道（`ctrl`），不承担大块数据搬运 | `pcie_tool bandwidth --mode mmio` | 几 MB/s 量级（如 ~2.8–5 MB/s） | 仅验证通路健康与低延迟，不应用作带宽指标 |

## 3. 吞吐异常快速归因阈值

- **链路带宽利用率 < 50%（以当前协商 `LnkSta` 理论净带宽为分母，长批次 `q=16` 裸 HDMA）**：优先排查 MPS（是否被压到 128B）、AER 重传误码（`RxErr`/`BadTLP`/`Rollover`）、IOMMU/DMA mapping 开销、多芯 `windows` 切换争抢或对端内存带宽瓶颈。
- **裸 HDMA 正常但 VNet 偏低**：先切 MTU 9000 + `iperf3 -P 4` 复测，再检查 `/proc/pcie_net/<if>/stats` 中的 `shared_full`/`tx_stop`/`poll_budget_exhausted` 与 IRQ CPU 亲和性。
- **单轮短批次偏低、多轮中位数恢复**：不要直接定性为驱动退化；追加至少 3 轮长批次（`--count 65536`）并核对主机 CPU 负载与节能策略（CPU frequency governor）。
