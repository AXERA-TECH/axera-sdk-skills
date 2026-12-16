# PCIe LTSSM、LnkSta、AER 与启动/生命周期状态码速查

## 1. DWC PCIe LTSSM 状态编码（6-bit）

当串口、内核或控制器日志给出 6-bit LTSSM 状态码时，按此表判读停留位置与下一步动作：

| 值 | 状态名 | 含义 | 首要排查方向 |
| --- | --- | --- | --- |
| `0x00` | `S_DETECT_QUIET` | 未检测到对端接收器 | 供电、REFCLK 缺失、`ref-pad-clk-en` 错配、PERST# 未释放、PHY 冲突 |
| `0x01` / `0x05` / `0x06` | `S_DETECT_ACT` / `PRE_DETECT_QUIET` / `DETECT_WAIT` | 接收器检测中或失败重试 | 物理接触、对端未上电、端接异常 |
| `0x02` | `S_POLL_ACTIVE` | 退出电气空闲，发送 TS1 握手 | **CC/SRIS 失配（最常见）**、参考时钟频偏超限、Lane 极性/接线错误 |
| `0x03` | `S_POLL_COMPLIANCE` | 进入一致性测试态 | 检查是否误触发 compliance、单 lane 检测异常 |
| `0x04` | `S_POLL_CONFIG` | TS1→TS2 确认中 | 同 `S_POLL_ACTIVE`，核查信号完整性与频偏 |
| `0x07`–`0x0C` | `S_CFG_*` | 协商链路宽度与 lane 编号 | `num-lanes` 配置不匹配、部分 lane 断路/虚焊、PHY1 共享冲突、lane skew 过大 |
| `0x0D`–`0x10` | `S_RCVRY_LOCK` / `SPEED` / `RCVRCFG` / `IDLE` | 速率切换或误码恢复中 | 反复在 `0x11 ↔ 0x0D..0x10` 跳变属信号质量/ASPM/时钟抖动问题 |
| **`0x11`** | **`S_L0`** | **正常激活工作态** | 若业务仍不通，转 L2（枚举/BAR/MSI）或 L3（启动/握手） |
| `0x12`–`0x16` | `S_L0S` / `L1_*` / `L2_*` | 低功耗节能态 | 排查 ASPM / 电源管理干扰，尝试 `pcie_aspm=off` 隔离 |
| `0x17`–`0x19` | `S_DISABLED_*` | 链路被禁用 | 检查对端禁用或异常复位请求 |
| `0x1E`–`0x1F` | `S_HOT_RESET_*` | 热复位（SBR）进行中 | 结合 Host 驱动卸载/复位流程检查 |
| **`0x20`–`0x23`** | **`S_RCVRY_EQ0`–`EQ3`** | **Gen3/4/5 链路均衡 Phase 0–3** | Gen3+ 均衡未收敛或撞 24 ms 超时；逐档降速隔离并核查通道插损与 FAE 升级取证 |

## 2. PCIe 速率编码与理论有效带宽

`LnkCap.MaxLinkSpeed`、`LnkSta.CurrentLinkSpeed`、`LnkCtl2.TargetLinkSpeed` 均为 **4-bit 编号（1..5）**，不是位掩码：

| Gen | 编码 | 单 lane 线速率 | 编码方式 | 单 lane 理论净吞吐 | x4 理论净吞吐（单向） | x8 理论净吞吐（单向） |
| --- | --- | --- | --- | --- | --- | --- |
| Gen1 | `1` | 2.5 GT/s | 8b/10b | ~0.25 GB/s | ~1.0 GB/s | ~2.0 GB/s |
| Gen2 | `2` | 5.0 GT/s | 8b/10b | ~0.50 GB/s | ~2.0 GB/s | ~4.0 GB/s |
| Gen3 | `3` | 8.0 GT/s | 128b/130b | ~0.985 GB/s | ~3.94 GB/s | ~7.88 GB/s |
| Gen4 | `4` | 16.0 GT/s | 128b/130b | ~1.969 GB/s | ~7.88 GB/s | ~15.75 GB/s |
| Gen5 | `5` | 32.0 GT/s | 128b/130b | ~3.938 GB/s | ~15.75 GB/s | ~31.51 GB/s |

> 实际有效载荷吞吐还需扣除 TLP 头开销（随 MPS 128B/256B/512B 变化）、DLLP/ACK、流控信用与主机内存带宽限制。

## 3. AER（Advanced Error Reporting）关键错误速查

在 `lspci -vvv` 的 `CESta`（Correctable）与 `UESta`（Uncorrectable）中看到 `+` 标记时按此表归因：

| 类别 | 字段 | 物理/协议含义 | 典型根因 |
| --- | --- | --- | --- |
| **Correctable** | `RxErr+` | 物理层接收解码/弹性缓冲/8b10b 或 128b130b 误码 | 信号质量差、插损/反射、CC/SRIS 频偏超限 |
| **Correctable** | `BadTLP+` / `BadDLLP+` | LCRC 或 CRC16 校验错误 | 伴随 `RxErr+` 时多为物理层误码触发重传 |
| **Correctable** | `Rollover+` / `Timeout+` | Replay Number Rollover（连续重传 4 次触发链路重训）或 Replay Timer Timeout | 链路丢包严重、进入反复 Recovery |
| **Uncorrectable** | `DLP+` | Data Link Protocol Error | 数据链路层崩溃或意外断链 |
| **Uncorrectable** | `SDES+` (`SurpriseDown`) | 链路非预期断开 | 对端异常掉电、未按流程硬复位、严重信号故障 |
| **Uncorrectable** | `CmpltTO+` | Completion Timeout（读请求超时未返回） | 对端挂死、BAR/ATU/remap 映射无效、时钟停摆 |
| **Uncorrectable** | `MalfTLP+` | Malformed TLP（协议格式违规） | **MPS 失配**（如 EP 为 512B 而上游仅 256B）、地址越界 |
| **Uncorrectable** | `UnsupReq+` (`UR`) | Unsupported Request | 访问未映射/未使能 BAR 或非法寄存器偏移 |
| **Uncorrectable** | `PoisonedTLP+` / `ECRC+` | 端到端数据完整性异常 | 内存/DMA 源数据异常或传输损坏 |

## 4. PCIe-NOR Boot 与驱动生命周期状态

### PCIe-NOR 启动推进顺序

```text
INIT_STATUS → CHIP_INIT_READY → DDR_INIT_DONE → (Host DMA 加载 PAC) → SYSTEM_BOOT_DONE → READY
```

### Host 驱动设备状态（`/proc/ax_proc/pcie/host/cardN/devN/status`）

- `READY`：握手、MMIO、HDMA 全部就绪，可承载业务。
- `UP` / `BOOTING` / `INIT`：处于启动或握手中间态；长期停留需检查 SPL 串口与 PAC 下载日志。
- `DOWN` / `ERROR`：设备已下线、心跳超时、或仅卸载 `ax_pcieh_xfer` 导致复位；核对 `lifecycle` 的 `first_error_reason` 与 `last_error`。
- `io_blocked=1`：数据面 I/O 被封锁，所有新任务会被拒绝，须排查复位或异常恢复路径。
