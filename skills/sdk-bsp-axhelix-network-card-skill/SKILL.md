---
name: sdk-bsp-axhelix-network-card-skill
description: 专用于 AX8860 与 X6（AXHELIX 系列）平台的 Linux 网卡诊断。用于排查网络初始化失败（probe/open、DMA 复位超时、Combo PHY 复用冲突）、外置 PHY 握手异常（MDIO C22/C45、RGMII/SGMII/USXGMII 接口与自协商）、链路抖动（XPCS 64B/66B 块失锁、High BER、参考时钟频偏与抖动、EEE/LPI）以及丢包/CRC/重传与回环切分定位。仅面向 AX8860 / X6，不适用于其他芯片平台或通用 x86 网卡。
---

# AX8860 / X6 网卡诊断（`sdk-bsp-axhelix-network-card-skill`）

面向 **AX8860** 与 **X6**（AXHELIX 系列 SoC）以太网子系统的系统化排障流程，基于 `axhelix.dtsi` 与 Linux `stmmac` + `dwxgmac-axera` + `pcs-xpcs` + `phy-axera-combophy` 驱动栈，覆盖 `MAC / DMA ↔ PCS (XPCS) ↔ SerDes (Combo PHY) ↔ 外置 PHY ↔ 介质` 全链路，适配 `RGMII`、`SGMII / HSGMII`、`USXGMII` 及共享 `Combo PHY` 复用场景。

## 适用平台与边界

- **仅支持平台**：**AX8860**（含 `AX8860_emmc`、`AX8860_nand`、`AX8860_nor`、`AX8860_card`、`AX8860_ssd`、`AX8860_ssd_m2`、`AX8860_SLT`、`AX8860_haps` 等工程）与 **X6**（`X6_emmc` 工程）。
- **不支持范围**：非 AX8860/X6 芯片系列（如 AX650 / AX620E / AX630C 等其他芯片、第三方 SoC 或通用 x86/PCIe 网卡）。遇到明确的非 AX8860/X6 平台时，停止硬件排障与寄存器/DTS 套用，按调用方要求的格式（或输出文件）明确输出越界结论，注明识别到的平台、仅支持 AX8860/X6 的边界，且**不得套用** AX8860/X6 的寄存器地址、DTS 属性、`defconfig` 选项或驱动结论。
- **平台确认优先**：未明确目标平台/工程时，不默认假定为 `AX8860_emmc` 或 `X6_emmc`，先读取 `/proc/device-tree/model`、工作区 `arch/arm64/boot/dts/axera/` 与 `build/project.mak` 核实；仍无法确定时标注为待确认，仅在影响修改或硬件结论时向用户询问一次。
- **两平台禁止直接互推**：AX8860 与 X6 虽共用 `axhelix.dtsi` 控制器与 Combo PHY 框架，但板级 PHY 选型、供电复位、内核配置与 rootfs 启动链存在差异，不能将一板的 DTS、`defconfig` 或实测结果直接外推到另一平台：

| 维度 | AX8860（`AX8860_*.dts`） | X6（`X6_emmc.dts`） | 核对提醒 |
| --- | --- | --- | --- |
| **`eth0`（PP 域，`0x28200000`）** | `dwxgmac` + 并行 `rgmii-id`（典型 `RTL8211F`，亦含 `RTL9010ARG` / HAPS `GMII`/`RMII` 分支） | `dwxgmac` + 并行 `rgmii-id`（典型 `RTL8211F`，可选 `RTL9010ARG`） | 核对 `CONFIG_DWXGMAC_AXERA_CLK_RESET_FRAMEWORK` 与 HAPS 宏、RGMII pad clock gate |
| **`eth1`（CPFD 域，`0x2d0c0000`）** | `dwxgmac` + `xpcs0@2d800000` + `combophy0@2e00e000`；典型 `RTL8261`（USXGMII 10G）或 `JL4201`（SGMII/HSGMII） | 同 `xpcs0` + `combophy0`；典型 `RTL9010AS`（SGMII 1000BASE-T1，**PHY 供电由 MCU 控制**、`timing-role`）或 `RTL8261`（USXGMII） | X6 `eth1` 异常须先确认 MCU 已给 PHY 上电及主从角色（`forced-slave`/`master`）；`combophy0` 与 PCIe3/USB 共享 Lane |
| **启动与接口名** | Buildroot 常用 `eth0`/`eth1`（`rcS` + `net_load.sh`）；部分工程支持 Debian `end0`/`end1` | `X6_emmc` 默认常见 Debian `systemd`（`ax-ethernet.service` + `end0`/`end1`），亦支持 Buildroot | 排查模块未加载（`dwxgmac-axera-plat.ko`）先区分 Buildroot `rcS` 与 Debian `systemd` |

> **源码优先**：以上地址、PHY 型号与工程差异仅作导航，具体基址、DTS 宏和寄存器位定义一律以当前 AXHELIX SDK 工作区源码和目标板实测为准。

## 核心排障模型与铁律

先建立数据面与控制面边界，避免把控制面通误判为数据面通：

```text
数据面: 应用/协议栈 → NAPI/DMA Ring → MAC/MTL FIFO → PCS(XPCS) → SerDes(ComboPHY)/RGMII Pad → 外置 PHY(主机侧↔介质侧) → 网线/光口 → 对端
控制面: phylink/phylib ──(MDIO C22/C45 或 MMIO)──▶ XPCS / 外置 PHY / MAC (读写状态、配速率，不走业务包)
```

执行任何诊断前遵守 6 条铁律：

1. **先分诊再深入**：按“平台确认 → 初始化 → 管理面/PHY 握手 → 物理链路/XPCS 稳定度 → 帧账本丢包归层”由下往上收敛，不跳过硬件层直接调协议栈参数。
2. **区分主机侧与介质侧**：外置 PHY 有主机侧（板内 RGMII/SGMII/USXGMII）和介质侧（网线/光口）两端；板内失锁同样会引发断链或丢包。
3. **读清/低锁存寄存器先连读两次**：`RO/COR` 与 `LL` 状态位（如 `MDIO_STAT1_LSTATUS`、`BASE-R PCS STAT2`、`VR_XS_PCS_DIG_STS`）会锁存历史事件；窗口测量前必须第 1 次读清、第 2 次确认基线干净，结束后再读第 3 次。
4. **累计计数只看窗口 Delta**：`ethtool -S`、`ip -s link`、`/proc/net/netstat`、`/proc/net/softnet_stat` 均为累计值，必须采 Before/After 差值；因 TSO/GSO 存在，收发对账以 MAC 硬件帧计数为准。
5. **单变量对照与长窗验证**：每次只改一个变量（速率、MTU、EEE、时钟源、回环或线缆）；间歇性物理层失锁可能间隔数十秒至数分钟，须拉足空闲窗与负载窗。
6. **证据分级**：严格区分“板端实测”、“源码/手册核对”与“机制推断”；寄存器配了值不等于硬件生效，写前先从当前仓库驱动/DTS/手册核实偏移与位定义。

---

## Step 1：确认平台并建立基线画像

进入专项排查前，先确认目标属于 **AX8860** 或 **X6** 平台，再用只读命令摸清目标网口拓扑与当前状态（需要完整留档时可在目标板运行只读脚本 [`scripts/nic_snapshot.sh`](scripts/nic_snapshot.sh)）：

```sh
cat /proc/device-tree/model
ip -d -s link show dev <dev>
ethtool <dev>
ethtool -i <dev>
ethtool -a <dev>
ethtool --show-eee <dev>
readlink -f /sys/class/net/<dev>/device/driver
dmesg | grep -Ei '<dev>|stmmac|gmac|xgmac|xpcs|phylink|phy|combophy|mdio' | tail -n 60
```

若手头有 AXHELIX SDK 内核源码或设备树，同步核对目标工程（`AX8860_*` 或 `X6_emmc`）的 DTS 节点属性：`compatible`、`status`、`phy-mode`、`managed`、`phy-handle`、`pcs-handle`、`phys`、`phy-names`、`clocks`、`resets`、`axera,external-pll-clock` 与 PHY 复位 GPIO。

**完成判据**：明确以下 6 项基线（缺失项标注为待实测，不猜测补齐；若确认属于非 AX8860/X6 平台，则不进入 Step 2 硬件分支，直接跳至 Step 4 按约定格式输出越界结论）：
- 目标平台（`AX8860` / `X6`）与具体工程名、内核/固件版本标识；
- 接口名（`eth0`/`eth1` 或 `end0`/`end1`）与绑定驱动/模块；
- 接口模式（`rgmii*` / `sgmii` / `hsgmii` / `usxgmii`）及是否挂接 `xpcs0`、`combophy0`；
- 外置 PHY 型号、MDIO 地址、访问协议（Clause 22 或 Clause 45）及板级供电/复位依赖；
- 当前 `UP` / `LOWER_UP`、协商速率/双工、PAUSE 与 EEE 状态；
- 故障现象、复现条件（速率、MTU、方向、协议、流数）与正常对照组。

---

## Step 2：按症状分诊并加载专项参考

根据 Step 1 观察到的主症状，进入对应分支并读取该分支的参考文档（一次聚焦最底层未排除的分支）：

| 观察到的主症状 | 路由分支 | 必读参考 |
| --- | --- | --- |
| 接口不存在、`probe` 失败、KO 未绑定、`ip link set up` 报 `Connection timed out` / `-EBUSY`、DMA 复位超时、Combo PHY 被 PCIe/USB 抢占 | **分支 A：网络初始化与 Combo PHY 复用** | [`references/init-and-combophy.md`](references/init-and-combophy.md) |
| 接口可 `UP` 但 `Link detected: no`、PHY ID 读出 `0xffff`/`0x0000`、自协商速率/双工错配、`in-band-status` 不生效、RGMII Link Up 但无法收发 | **分支 B：外置 PHY 握手与接口模式** | [`references/phy-and-interface.md`](references/phy-and-interface.md) |
| 间歇性 `Link is Down → Up`、无断链却周期性丢帧、仅巨帧（MTU 9000）报错或降速、USXGMII/SGMII 块失锁/High BER/FIFO 异常 | **分支 C：XPCS、链路抖动与参考时钟** | [`references/xpcs-and-link-jitter.md`](references/xpcs-and-link-jitter.md) |
| 链路持续 `UP` 但丢包、CRC/错误计数涨、TCP 重传高、UDP 丢包、吞吐不达标，或需分段回环切分故障边界 | **分支 D：全链路丢包对账与分段回环** | [`references/packet-loss-and-loopback.md`](references/packet-loss-and-loopback.md) |

> **跨分支衔接规则**：若在分支 D 对账发现收端 MAC 少收帧且 `fifo_overflow`/`rx_buf_unav` 为 0，立即切回分支 C 检查 XPCS/外置 PHY 物理层双方向；若在分支 B 发现外置 PHY 介质侧已 Up 但接口无链路，切到分支 C 查板内 XPCS/SerDes 锁定与参考时钟。

**完成判据**：故障已锁定到具体层（初始化/Combo PHY 归属、MDIO/外置 PHY、RGMII 延时、XPCS/SerDes 双向之一、参考时钟频偏或抖动、MAC/DMA FIFO、软中断或协议栈）并取得直接观测证据。

---

## Step 3：单变量验证与基线还原

按“低成本、可逆优先”顺序验证根因假设：

1. **只读采样**（寄存器、MMC/软中断/协议栈 Delta、双端状态对照）
2. **可逆运行时切换**（临时关 EEE `ethtool --set-eee <dev> eee off`、切速率/MTU、分段回环、单向 vs 双向测试）
3. **隔离 A/B 对照**（切换参考时钟源、单端换板/换线、修改单个 DTS 属性或驱动参数）
4. **最终修复与回归**

执行每轮验证时必须守住三条门槛：
- **先测纯净物理层**：排查高速口误码或 MAC 回环超时时，先做一次“关 EEE 对照”剥离 LPI 干扰，测完显式恢复原 EEE 配置并读回确认。
- **窗口匹配故障周期**：针对偶发抖动或重传，空闲窗与负载窗须覆盖足够时长（例如 ≥30 秒多轮负载 + 数分钟空闲观测），短窗 0 错不代表无隐患。
- **原条件闭环回归**：修复或配置定案后，撤除临时调试开关，在**原始失败条件**（原速率、原 MTU、原 EEE/PAUSE 配置）下重复验证并记录全部前后差值。

**完成判据**：目标现象在原失败条件下稳定消除（或已明确为硬件/架构边界），且所有临时诊断开关已还原并读回确认。

---

## Step 4：输出证据化诊断结论

向用户汇报或沉淀排查文档时，包含以下 5 项内容：

1. **平台归属与结论摘要**：明确目标平台与工程（`AX8860` / `X6` 具体工程，或 `UNKNOWN` / `UNSUPPORTED_PLATFORM`）、当前状态（`排查中` / `根因已定性-待硬件或上游修复` / `确认属设计权衡-附边界` / `已修复并回归通过`）与一句话根因。
2. **故障定位链路**：标明故障发生在全链路哪一跳，以及如何排除其他层级（附关键 Before/After 差值或寄存器读数）。
3. **证据分级**：清楚区分“板端实测数据”、“内核源码/DTS/手册依据”和“尚未实测的推断”。
4. **修复方案与边界**：给出最小修复改动或临时规避措施，注明副作用、受限工况（如特定平台/MTU/速率/时钟源）及是否已完成最终镜像回归。
5. **下一步动作**：若尚需板端手动采样或硬件测量（如示波器眼图/频偏/电源纹波），给出单行可直接复制执行的命令、关键参数含义及判据。
