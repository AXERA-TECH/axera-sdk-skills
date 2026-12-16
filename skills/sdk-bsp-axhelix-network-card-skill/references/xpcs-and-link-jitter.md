# 分支 C：XPCS、链路抖动与参考时钟排查

覆盖高速串行口（`SGMII` / `HSGMII` / `USXGMII` / `10GBASE-R`）的间歇性 `Link is Down → Up`、无断链却周期性丢帧、仅巨帧（MTU 9000）出错、64B/66B 块失锁、High BER 及参考时钟频偏/抖动定位。

---

## 1. 64B/66B 块同步与“少 CRC、多丢帧”指纹

USXGMII / 10GBASE-R 底层遵循 IEEE 802.3 Clause 49（64B/66B 编码），每个 66-bit 块带 2-bit 同步头（`01` 数据、`10` 控制；`00`/`11` 非法）：

- **锁定门槛**：同一比特偏移连续收到 64 个合法同步头 → `Block Lock = 1`。
- **失锁门槛**：锁定后在连续 64 个块内出现 ≥16 个非法同步头 → `Block Lock = 0`（退回逐位滑动重搜）。
- **High BER 门槛**：125 μs 内出现 ≥16 个非法同步头 → `High BER = 1`（拉低 PCS 接收就绪）。

**典型故障指纹**：
1. 失锁/重锁瞬间仅截断边缘 1～几帧，收端 MAC 只增加极少数 `mmc_rx_crc_error`；
2. 失锁到重锁窗口内，PCS 停止输出有效帧（输出 Local Fault），**成百上千帧直接消失且不涨 CRC**；
3. 若接收向失锁拉低 `LSTATUS`，`phylink` 轮询触发 `Link is Down → Up`（间隔常见数十微秒至数毫秒），期间关停并重开 MAC 与速率适配器，进一步放大丢帧。

---

## 2. 必须补齐“双方向盲区”与“双读基线”

高速串行口收发完全独立，**单看本端 XPCS 寄存器只能看到 `外置 PHY TX → SoC RX` 一条方向**：

```text
方向 1（本端 RX）: 外置 PHY TX ──▶ SoC SerDes/XPCS RX   ← 读本端 XPCS 状态寄存器可见；失锁常伴随内核 Link Down→Up
方向 2（本端 TX）: SoC SerDes TX ──▶ 外置 PHY 主机侧 RX ← 本端 XPCS 盲区！必须读外置 PHY 主机侧 SerDes RX 状态寄存器
方向 3（介质侧） : 外置 PHY 铜缆/光口 ◀──▶ 对端 PHY     ← 读外置 PHY 介质侧 PCS/PMA 寄存器，排除网线/对端问题
```

> **静默单向失锁**：当方向 2（`SoC TX → 外置 PHY RX`）发生块失锁时，外置 PHY 仍靠本地晶振持续向本端 XPCS 发送合法 `IDLE`，本端内核**完全不会打印 `Link is Down`**，但业务会成批蒸发帧。务必同时观测方向 1、方向 2 与方向 3。

### 读清（`RO/COR`）与低锁存（`LL`）寄存器采样规程

严禁直接单次读数下结论！按以下 3 步采窗：
1. **清空残留**：测试窗口开始前先读第 1 次，消费开机/协商期遗留的锁存位与错块计数；
2. **确认基线**：紧接着读第 2 次，确认基线处于干净锁定态（如 `Block Lock=1, High BER=0, Err=0`）；
3. **窗口终读**：保持目标工况（空闲长窗或负载窗）结束，读第 3 次作为本窗口真实事件（不做减法；若计数器打满如 `63`/`255`，仅代表下界）。

> **并发读提示**：内核 `phylink` 轮询或厂商 PHY 页切换寄存器可能与手动间接读写抢占页选择；若偶发读到异常页值，复读核实并核对驱动中是否存在并发 MDIO 轮询。

---

## 3. IEEE 802.3 与 Synopsys DW XPCS 关键观测点

动手读寄存器前，**先从当前工程的内核驱动（如 `drivers/net/pcs/pcs-xpcs.c`、`pcs-xpcs.h`、外置 PHY 驱动）及芯片手册核实本平台的基址、位宽与间接访问方式**。

### 3.1 标准 Clause 45 PCS 寄存器（MMD 3）

| 标准名称 | MMD / Offset | 语义与关键位 | 正常基线（关 EEE） | 异常判读 |
| --- | --- | --- | --- | --- |
| `MDIO_STAT1` | `3 / 0x0001` | `bit[2]` `LSTATUS`（低锁存）；`bit[7]` `FAULT` | `LSTATUS=1`, `FAULT=0` | `LSTATUS=0` 表示窗内发生过链路掉锁 |
| `MDIO_STAT2` | `3 / 0x0008` | `bit[10]` `RXFAULT`；`bit[11]` `TXFAULT` | 均为 `0` | 区分 PCS 接收向还是发送向故障 |
| `MDIO_PCS_10GBRT_STAT1` | `3 / 0x0020` | `bit[0]` `BLKLK`（实时块锁定）；`bit[12]` `RX_LINK_UP` | `BLKLK=1` | 实时未锁定 |
| `MDIO_PCS_10GBRT_STAT2` (`SR_XS_PCS_KR_STS2`) | `3 / 0x0021`（读清） | `bit[15]` `BLK_LOCK`；`bit[14]` `HI_BER`；`bit[13:8]` `BER_CNT`(满 63)；`bit[7:0]` `ERR_BLK`(满 255) | `0x8000` | `bit[15]=0` 块失锁；`bit[14]=1` High BER；高位非 `0x8000` 即存在物理层误码 |

### 3.2 Synopsys DW XPCS 厂商扩展观测点（MMD 3 / MMD 31，偏移以驱动为准）

| 寄存器名 | 典型关注字段 | 正常状态 | 异常判读 |
| --- | --- | --- | --- |
| `VR_XS_PCS_DIG_STS`（读清） | `PSEQ_ST[4:2]`、`RXFIFO_OVF(bit[6])`、`RXFIFO_UNDF(bit[5])`、`INV_XGM_CHAR(bit[9])` | `PSEQ_ST=4`（Power Good），错误位全 `0` | `PSEQ_ST≠4` 说明 PMA/SerDes 电源/复位序列未就绪；`RXFIFO_OVF/UNDF` 强指向**时钟频偏（ppm）**；`INV_XGM_CHAR` 指向非法 XGMII 字符/误码 |
| `VR_MII_AN_INTR_STS`（SGMII/USXGMII） | 带内协商完成中断与速率/双工/Link 状态位 | `CL37_ANCMPLT_INTR` 置位且速率与铜缆一致 | 速率未同步或反复触发协商中断 |
| 外置 PHY 介质侧 PCS (`3/0x21`) | 同 Clause 49 `STAT2` | `0x8000`（关 EEE） | 介质侧干净而板内异常 → 立刻排除网线与对端 |
| 外置 PHY 主机侧 SerDes RX（厂商私有页） | 64B/66B 块锁定、High BER、错块计数 | 锁定且 0 错块（关 EEE） | 补齐本端 TX → 外置 PHY RX 单向盲区 |

---

## 4. 参考时钟两大杀手：频偏（ppm）vs 抖动（Jitter）

高速 SerDes 链路异常时，必须严格区分这两类机制完全不同的时钟问题：

| 维度 | 频偏超标（Frequency Offset, ppm） | 抖动过大 / 眼图余量不足（Jitter / SI / 电源纹波） |
| --- | --- | --- |
| **常见根因** | 外部参考时钟偏离标称超 **±100 ppm**；误开 PCIe 向下扩频（**SSC -0.5%** ≈ -5000 ppm）；晶振负载电容错 | PLL 环路噪声过大、SerDes 模拟参数（EQ/DFE/VBOOST）余量紧、供电纹波或 PCB 差分走线阻抗/串扰问题 |
| **MTU 敏感度** | **强相关**：短帧（MTU 1500）靠帧间间隙（IPG）增删 IDLE 兜住，可能 0 错；**巨帧（MTU 9000）**长帧中途无法增删 IDLE，撑爆时钟补偿 FIFO | **弱相关**：短帧、巨帧、甚至**完全空闲态**都会周期性触发 |
| **速率敏感度** | 速率越高（如 10G）单帧时间窗内累积频差越敏感 | USXGMII 下 5G/10G 共用同一 `10.3125 Gbaud` 模拟链路，**多速率往往同时暴露** |
| **寄存器指纹** | `VR_XS_PCS_DIG_STS` 出现 `RXFIFO_OVF` 或 `RXFIFO_UNDF` + 收端大量 `mmc_rx_crc_error`（通常不伴随块失锁） | `SR_XS_PCS_KR_STS2` / 外置 PHY 主机侧 RX 出现 `Block Lock=0` + `High BER=1` + 错块计数暴涨；“少 CRC、多丢帧” |
| **定位对照实验** | 在同板切换无 SSC / 另一路参考时钟源（如外部 100 MHz vs 片内 PLL），或对比不同 MTU（1500 vs 9000） | 同固件交叉对比正常板 vs 故障板；切换参考时钟源；拉长空闲观测窗（≥5–15 分钟）统计自发断链与双方向错块；最终由硬件测眼图、抖动、频偏与纹波 |

---

## 5. EEE / LPI 干扰剥离与长窗验收

- **剥离 EEE 干扰**：开启 EEE 时，进出 LPI 低功耗状态容易在 XPCS / 外置 PHY 寄存器中留下低位错块计数或瞬时状态位（但不失锁、不丢业务包）。测物理层净误码前先临时关闭：
  ```sh
  ethtool --set-eee <dev> eee off
  ```
  测完后恢复原配置并用 `ethtool --show-eee <dev>` 读回确认。
- **防短窗漏检**：间歇性 64B/66B 块失锁的触发周期可能是几十秒甚至几分钟。验收标准应包含：
  1. 关 EEE 下的长空闲观测（≥30 秒～数分钟，双方向寄存器保持锁定且 0 错块）；
  2. 原 EEE/速率/MTU 条件下的多轮双向满载测试（如 ≥30 秒 × 3 轮），核对 `dmesg` 无自发 `Link is Down`、重传与 CRC 为 0。
