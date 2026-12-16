# 分支 B：外置 PHY 握手异常与接口模式排查

覆盖 MDIO 管理面不通、外置 PHY 识别/驱动匹配失败、自协商/带内协商异常、以及 `RGMII` / `SGMII` / `HSGMII` / `USXGMII` 接口配置错配。

---

## 1. 先区分外置 PHY 的“两侧”

外置 PHY 是一颗双向桥接芯片，排查握手异常时必须先分开确认两边的链路状态，避免盲换网线或盲改 MAC：

```text
SoC (MAC + XPCS/SerDes 或 RGMII Pad) ◀══ 主机侧 (Host/System-side) ══▶ 外置 PHY ◀══ 介质侧 (Line/Media-side) ══▶ 网线/光口 ◀══▶ 对端
```

- **介质侧 Down**：网线、水晶头/光模块、对端端口、PHY 铜缆/光口自协商能力或双端主从/限速设置问题。
- **介质侧 Up，但主机侧 Down（或 Linux 接口无链路）**：板内 RGMII/SGMII/USXGMII 接口模式错配、主机侧 AN（`in-band-status`）不匹配、XPCS/SerDes 未锁或时钟异常。
- **双侧均 Up，但收发全丢或满屏 CRC**：优先查 RGMII 2 ns 时钟延时配错、SGMII/USXGMII 速率适配未同步、或主机侧单向误码。

---

## 2. MDIO 管理面与 PHY 识别排查（Clause 22 vs Clause 45）

先确认管理面能否正确读出外置 PHY 的厂商/型号 ID（非 `0xffff` 且非 `0x0000`）：

```sh
# 查看内核已绑定的 PHY 节点、驱动与地址
ls -l /sys/bus/mdio_bus/devices/
cat /sys/bus/mdio_bus/devices/*/phy_id
cat /sys/bus/mdio_bus/devices/*/phy_interface

# Clause 22（10M/100M/1G PHY）：读 PHYID1(0x02)、PHYID2(0x03)、BMCR(0x00)、BMSR(0x01)
phytool read <dev>/<phy_addr>/0x02
phytool read <dev>/<phy_addr>/0x03
phytool read <dev>/<phy_addr>/0x00
phytool read <dev>/<phy_addr>/0x01

# Clause 45（2.5G/5G/10G 多千兆 PHY）：带 MMD 设备号（1=PMA/PMD, 3=PCS, 7=AN）
phytool read <dev>/<phy_addr>:1/0x02
phytool read <dev>/<phy_addr>:1/0x03
phytool read <dev>/<phy_addr>:1/0x01
phytool read <dev>/<phy_addr>:3/0x01
phytool read <dev>/<phy_addr>:7/0x01
```

> **提示**：`BMSR (0x01)` 的 `Link Status (bit[2])` 和 C45 `MDIO_STAT1 (0x01)` 的 `LSTATUS (bit[2])` 均为**低锁存（Latch Low）**位，判断当前实时链路状态必须连续读两次，以第二次为准。

### 常见 MDIO / PHY 识别失败核对表

| 现象 | 优先怀疑点 | 核实动作 |
| --- | --- | --- |
| 读出全 `0xffff` | 总线无应答：PHY 未上电、仍在复位态、PHY 地址不对、MDC/MDIO 引脚复用错或缺少上拉电阻 | 查电源与晶振、测复位 GPIO 电平与极性、扫描 0–31 地址核对硬件 strap 与 DTS `reg`、查 MDC pinmux 与 MDIO 时钟分频 |
| 读出全 `0x0000` | MDIO 数据线被拉死（短路/复位中/驱动总线异常）或 C22/C45 帧格式不匹配 | 核对 DTS `compatible` 是 `ethernet-phy-ieee802.3-c22` 还是 `c45`；核对 MAC MDIO 控制器是否支持 C45 |
| 能读出 ID 但匹配到 `Generic PHY` | 专用 PHY 驱动未编入内核、模块未加载，或 DTS 硬编码的 `ethernet-phy-idXXXX.XXXX` 与芯片实际修订号不匹配 | 检查内核 `CONFIG_*_PHY`、比对读出的 `PHYID1/2` 与驱动 `phy_id`/`phy_id_mask` |
| 部分多速 PHY 识别后握手异常或无法建链 | 缺少外置 PHY 固件补丁（Firmware Patch）或加载失败 | 查 `dmesg` 固件加载日志（如 `/lib/firmware/...` 路径、DTS 固件属性与 rootfs 是否打包对应 bin） |

---

## 3. RGMII / SGMII / USXGMII 接口专项排查

### 3.1 RGMII（10M / 100M / 1G 并行 DDR，125 MHz）

RGMII 规范要求时钟沿相对数据线存在约 **2 ns** 相位偏移，决定该延时由谁添加的是 `phy-mode`：

| `phy-mode` | TX 2 ns 延时归属 | RX 2 ns 延时归属 | 典型场景 |
| --- | --- | --- | --- |
| `rgmii` | MAC 或 PCB 走线绕等长 | MAC 或 PCB 走线绕等长 | PCB 已做延时或由 MAC 寄存器显式配置 |
| `rgmii-id` | **外置 PHY 内部** | **外置 PHY 内部** | **最常用**：SoC 侧不加延时，完全交由 PHY |
| `rgmii-txid` | 外置 PHY 内部 | MAC / PCB | 混合配置 |
| `rgmii-rxid` | MAC / PCB | 外置 PHY 内部 | 混合配置 |

**RGMII 高频故障指纹**：
- **双端都加延时（4 ns）或双端都没加（0 ns）**：MDIO 正常、PHY Link Up 正常，但 `ping` 不通或大包全丢，收端 `mmc_rx_crc_error` / `rx_alignment_error` 暴涨，或只有 100M/10M 通、1000M 不通（100M 周期 40 ns 容差大，1G DDR 周期仅 4 ns 窗口极窄）。
- **核查要点**：读外置 PHY 的内部延时控制寄存器（如常见 Realtek/Motorcomm 扩展页 TXDLY/RXDLY 位）与 SoC RGMII 延时寄存器，确认**仅一端使能延时**，且没有被板级硬件 strap 覆盖。
- **`max-speed` 语义**：DTS 中 `max-speed = <100>` 只是裁剪能力上限，仍允许 10/100M 自协商，并非强制固定速率；注意驱动中 `of_set_phy_supported()` 必须在器件能力读取之后、`phy_advertise_supported()` 之前生效。

### 3.2 SGMII / HSGMII（1.25 Gbaud / 3.125 Gbaud，8B/10B）

- **带内自协商（`managed = "in-band-status"`）一致性**：
  - SGMII 通过 16-bit Config Word 在 MAC/XPCS 与外置 PHY 之间传递速率与双工信息。
  - **核心铁律**：SoC 侧（DTS `managed = "in-band-status"` + XPCS SGMII AN 使能）与外置 PHY 主机侧（SerDes AN 使能）**必须同时开启，或同时关闭（强制速率）**。一端开 AN、一端强配会导致链路反复震荡或卡在 Link Down。
- **SGMII 1G vs HSGMII 2.5G（`2500base-x`）**：
  - 2.5G SGMII（HSGMII）线速为 `3.125 Gbaud`，很多 PHY 在 2.5G 下默认关闭带内 AN 或与 1G 切换需要速率切换模式（Rate Adaptation / Mode Switch）；需核对 PHY 主机侧模式与 XPCS/Combo PHY `lane_speed` 是否一致。
- **1000BASE-T1 / 车载以太网 PHY（如单对双绞线）**：
  - 额外核查 `master/slave`（`timing-role` / `forced-master` / `forced-slave`）配置，双端同为主或同为从将永远无法建链。

### 3.3 USXGMII（固定 10.3125 Gbaud，64B/66B + 符号重复）

- **SerDes 线速固定**：无论当前铜缆协商到 10G、5G、2.5G、1G 还是 100M，板内 SerDes 模拟线速始终固定在 `10.3125 Gbaud`，通过数字层符号重复（5G ×2、2.5G ×4、1G ×10、100M ×100）完成速率适配。
- **两段协商必须对齐**：
  1. 介质侧（铜缆）：外置 PHY 与对端通过 IEEE 802.3 Clause 28/45/55/126 完成 10G/5G/2.5G/1G/100M 自协商；
  2. 主机侧（板内）：外置 PHY 与 SoC XPCS 通过 USXGMII 带内自协商（Clause 37 变体）同步速率、双工与链路状态，XPCS 在 `link_up` 回调中切换速率适配器分频并复位 USXGMII Rate Adapter。
- **排查要点**：若铜缆侧已协商出速率（如 2.5G/5G），但 `ethtool` 显示未知速率或通信不通，重点核对 DTS 是否声明 `managed = "in-band-status"`、XPCS 是否启用了 USXGMII 模式（`DW_USXGMII_EN`）以及 `xpcs_link_up_usxgmii` 的速率适配配置。

---

## 4. 自协商、PAUSE 与 EEE 常见握手坑

- **强制通告单速率清掉 PAUSE**：使用 `ethtool -s <dev> autoneg on advertise <mask>` 限制速率时，若 `<mask>` 未包含 `Pause` / `Asym_Pause` 比特，内核会清空流控通告导致流控静默关闭；测完需用 `ethtool -a <dev>` 核对当前协商结果。
- **一端强制、一端自协商**：千兆及以上（1000BASE-T / 2.5G / 5G / 10GBASE-T）标准要求启用自协商完成主从时钟训练；单端强设会导致对端回退半双工或无法建链。
- **驱动创建时默认 `interface = GMII`**：Linux `phy_device` 初始化早期默认字段可能是 `GMII`，切勿凭早期 probe 日志中的该字段误判实际板级 DTS 接口。
- **核对自协商结果命令**：
  ```sh
  ethtool <dev>
  ethtool -a <dev>
  ethtool --show-eee <dev>
  ```
  同时比对 `Advertised link modes`、`Link partner advertised link modes` 与实际协商出的 `Speed` / `Duplex` / `Pause`。
