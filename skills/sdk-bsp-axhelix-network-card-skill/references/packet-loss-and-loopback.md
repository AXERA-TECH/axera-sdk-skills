# 分支 D：全链路丢包对账、分段回环与性能边界

覆盖链路持续 `UP` 时的丢包、CRC/错误计数增长、TCP 重传、UDP 丢包、吞吐不达标，以及用分段回环快速切分故障域。

---

## 1. 第一步永远做“帧账本一刀切”

打流或复现前、后各采一次两端统计，计算 **Delta（After − Before）**。因 TSO/GSO 会让发端 `netdev tx_packets` 远小于实际发上网线的以太网帧数，**收发总账必须比对 MAC 硬件帧计数（如 `mmc_tx_framecount_gb` vs `mmc_rx_framecount_gb`）**：

```text
发端 MAC TX 帧增量 vs 收端 MAC RX 帧增量
  ├─ 收端明显少收帧（差值与丢包/重传同量级）
  │    ├─ 收端 fifo_overflow / rx_buf_unav / missed 增长 ──▶ 收端 DMA/CPU 消费太慢（查 %soft、IRQ 绑核、Ring、PAUSE）
  │    └─ 收端 FIFO/Ring 异常全为 0 ──────────────────────▶ 物理层 / 板内链路丢帧（转分支 C：关 EEE 读双方向 XPCS + PHY 寄存器）
  │         ├─ 大量 CRC / RXFIFO_OVF ──▶ 查时钟频偏(ppm)、MTU 巨帧、RGMII 延时、网线
  │         └─ 少 CRC、多丢帧 ─────────▶ 查 64B/66B 块失锁、High BER、时钟抖动/眼图
  └─ 收端没少收帧（TX ≈ RX，物理层清白！）
       ├─ 收端 softnet_stat 第2列(dropped) 增长 ──────────▶ 软中断队列溢出（查单核 %soft、RPS、netdev_max_backlog）
       ├─ 收端 TCPRcvQDrop / RcvbufErrors / InCsumErrors ──▶ Socket 缓冲/应用读取慢或校验和卸载异常
       └─ 均无异常 ────────────────────────────────────────▶ 查发端 CPU/TSO/BDP 窗口、对端限速，或 TcpExt 乱序假重传(DSACK)
```

---

## 2. 全链路 7 层采样命令清单

所有命令均为单行只读，在故障窗口 Before / After 各执行一次：

| 层级 | 位置 | 单行采样命令 | 关键字段与含义 |
| --- | --- | --- | --- |
| **① 发端协议栈** | 发端 | `grep -E 'TcpExt:' /proc/net/netstat` | `TCPFastRetrans`、`TCPTimeouts`（真实丢包）vs `TCPDSACKRecv`、`TCPSACKReorder`、`TCPSpuriousRTOs`（乱序假重传） |
| **② 发端 MAC TX** | 发端 | `ethtool -S <dev> \| grep -Ei 'tx_frame\|tx_pkt\|underflow\|flushed\|pause\|err'` | 发端送上线的总帧数；`underflow > 0` 说明发端 DMA/总线供数跟不上 |
| **③ 物理层** | 双端 | `dmesg \| grep -Ei '<dev>\|Link is\|xpcs' \| tail -n 20` + 分支 C 寄存器 | 有无瞬时 `Link is Down → Up`、块失锁、High BER、FIFO 溢出 |
| **④ 收端 MAC/DMA RX** | 收端 | `ethtool -S <dev> \| grep -Ei 'rx_frame\|rx_pkt\|crc\|fifo\|overflow\|discard\|unav\|missed\|pause\|err'` | 与发端 TX 对账；`crc` 指物理层；`fifo_overflow`/`rx_buf_unav` 指 DMA 补环不及 |
| **⑤ 收端软中断** | 收端 | `cat /proc/net/softnet_stat` | 每行对应 1 颗 CPU（十六进制）：第 1 列处理包数，**第 2 列 dropped**，第 3 列 `time_squeeze` |
| **⑥ 收端协议栈/Socket** | 收端 | `grep -E 'TcpExt:\|IpExt:' /proc/net/netstat` 及 `grep -E 'Udp:' /proc/net/snmp` | `TCPRcvQDrop`/`RcvPruned`（应用读慢）、`InCsumErrors`（校验和错）、UDP `RcvbufErrors`（Socket 缓冲满） |
| **⑦ CPU 与中断分布** | 双端 | `cat /proc/interrupts \| grep -Ei '<dev>\|eth\|gmac\|xgmac'` 及 `mpstat -P ALL 1 5` | 核对中断是否集中在单核、`%soft` 是否达 99%（稳态窗口采样，避开启停瞬间） |

> **BusyBox 兼容提示**：裁剪嵌入式系统的 BusyBox `awk` 通常不支持 `strtonum()`，解析 `/proc/net/softnet_stat` 十六进制列时直接用 `printf "%d" "0x$col"` 或保留原始十六进制对比即可。

---

## 3. 分段回环切分法（定位“链路 Up 但不通”或单板自检）

当无法区分故障在 SoC MAC、板内 PCS/SerDes、外置 PHY 还是外部介质/对端时，由近及远逐级做回环测试：

```text
[1] MAC 内部回环 ──▶ 覆盖: 驱动 + DMA + MTL FIFO + MAC 核心
[2] PCS/SerDes 回环 ▶ 追加覆盖: XPCS + Combo PHY 内部高速串行通道
[3] 外置 PHY 回环 ──▶ 追加覆盖: RGMII/SGMII/USXGMII 板级走线 + 外置 PHY 主机侧与核心
[4] 外部环回/直连 ──▶ 追加覆盖: 变压器/光模块 + 网线/光纤 + 对端
```

| 观测结果 | 故障域判断 | 下一步排查重点 |
| --- | --- | --- |
| MAC 回环失败、PHY 回环也失败 | 驱动/DMA/MAC 核心或公共时钟/复位问题 | 查 TX/RX 描述符索引推进（`cur`/`dirty`）、IRQ 触发、MAC `TE`/`RE` 使能 |
| **MAC 回环超时（如 `-110`），但 PHY 回环通过** | **高度警惕 EEE/LPI 导致 PHY 停止 `RXC` 时钟**，或 MAC 回环专用配置（如 `IPG`/`DDIC`、全双工要求）缺失 | 立即做关 EEE 对照（`ethtool --set-eee <dev> eee off` 后重跑 `ethtool -t <dev>`）；若关 EEE 后转 PASS，说明 MAC 内部数据回送仍依赖外部 `RXC`，驱动回环前需调用 `phylink_rx_clk_stop_block()` 并在退出时配对 `unblock`，同时核查手册对 MAC 回环的 `IPG`/`DDIC` 要求 |
| MAC 回环通过、PCS 回环失败 | XPCS / Combo PHY SerDes 通道或参考时钟异常 | 转分支 C 查 `PSEQ_ST`、PLL 锁定与 SerDes 参数 |
| PCS 回环通过、外置 PHY 回环失败 | 板内 MAC↔PHY 接口走线、RGMII 延时或外置 PHY 主机侧配置异常 | 转分支 B 查 RGMII 延时、`in-band-status` 或外置 PHY 模式 |
| 外置 PHY 回环通过、外部通信失败 | 介质侧（铜缆/光模块/网线）或上层 ARP/路由/防火墙 | 查 `ip neigh`、`ip route get <peer>`、抓包 `tcpdump -eni <dev> 'arp or icmp'` |

> **正对照校准**：若某级回环实测已收到测试包但硬件统计计数（如某个 `mmc_rx_*`）仍为 0，说明该计数器在回环路径下未计入或未校准，**不可用零计数反推“没收包”**。

---

## 4. 常见软瓶颈与架构边界（避免把正常上限误判为 Bug）

1. **单流受单核 NAPI 上限约束**：RSS 按五元组哈希分发，单条流（`iperf3 -P 1`）必然固定落在单个 RX 队列和单个 CPU 核的 `napi_struct` 上；若前半段 `NAPI poll` 已把该核 `%soft` 打到 ~99%，扩大 `smp_affinity` 或 `rps_cpus` 无法突破单队列上限，需用多流（`-P 4`）或增大 MTU（如 `MTU 9000` 降低 PPS）对照验证。
2. **NAPI 正常特征**：高吞吐下 `%irq` 很低（~1%）而 `%soft` 接近 99% 是 NAPI 关硬中断转软中断批处理的正常表现，不是中断异常。
3. **理论线速锚点**（含前导码 7B + SFD 1B + Eth 14B + FCS 4B + IPG 12B = 38B 物理开销，Linux TCP 默认含 12B Timestamp）：
   - `MTU 1500`（MSS 1448 B）：TCP 有效负载效率上限约 **94.15%**（1G≈0.94G、2.5G≈2.35G、5G≈4.71G、10G≈9.41G）。
   - `MTU 9000`（MSS 8948 B）：效率上限约 **99.00%**（10G≈9.90G），PPS 降至 1500 帧的约 1/6。
4. **UDP 突发丢包**：UDP 无拥塞控制，先确认发端 pacing 与收端 Socket 缓冲（`net.core.rmem_max`、`iperf3 -w`）；若 `RcvbufErrors` 涨而 MAC `rx_framecount` 与发端一致，属于应用/Socket 缓冲瓶颈而非网卡硬件丢包。
5. **PAUSE 流控掩盖与瓶颈信号**：大量 `mmc_rx_pause_frames` 或 `mmc_tx_pause_frames` 增长说明收端 FIFO 已频繁触发背压，应顺查收端 CPU 消费能力与 Ring 大小（`ethtool -g <dev>`）。
