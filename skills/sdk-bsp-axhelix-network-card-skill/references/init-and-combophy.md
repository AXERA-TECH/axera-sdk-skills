# 分支 A：网络初始化失败与 Combo PHY 复用排查

覆盖网口未创建、`probe` 失败、KO 未绑定、`ip link set <dev> up` 报错（尤其 DMA 复位超时）以及多协议共享 Combo PHY 复用冲突。

---

## 1. 启动与绑定检查链（从驱动到 `ndo_open`）

按顺序执行只读检查，定位初始化停在哪一阶段：

```sh
ls -l /sys/class/net/
cat /sys/module/<drv_module>/initstate
readlink -f /sys/class/net/<dev>/device/driver/module
dmesg | grep -Ei 'stmmac|dwmac|xgmac|xpcs|combophy|mdio|eth[0-9]|end[0-9]|defer|failed|error'
ls /sys/bus/platform/drivers/
cat /sys/kernel/debug/devices_deferred
```

| 阶段 | 典型现象 / 错误码 | 高频根因 | 核对要点 |
| --- | --- | --- | --- |
| **KO / 模块未加载** | `/sys/class/net/` 无目标网口，`dmesg` 无 probe 日志 | 驱动编成 `=m` 未 `insmod`；Buildroot `rcS` 与 Debian `systemd` 启动路径不一致；驱动包/rootfs 不配套 | 查 `/sys/module/<mod>/initstate`、`modinfo <ko>`、启动脚本与 `systemd` unit |
| **Deferred Probe 卡死** | `devices_deferred` 长期残留网口设备 | 依赖资源未就绪：`pcs-handle`（XPCS）、`phys`（Combo PHY）、`clocks`、`resets`、MDIO/GPIO 控制器未 probe | 逐项核对 DTS 引用节点的 `status = "okay"` 及对应内核 `CONFIG_*` |
| **DTS / 资源解析失败** | `-EINVAL` / `-ENODEV` / `-ENOENT` | `phy-mode` 不被该 MAC 实例支持（如不支持 RMII/USXGMII）；缺少 `phy-names = "serdes"` 或 `pcs-handle`；寄存器/时钟名不匹配 | 对照驱动 `of_match_table`、`devm_phy_optional_get`、`devm_clk_get` 源码 |
| **Combo PHY 复用冲突** | `-EBUSY`（如 `ComboPHY is owned by another function`） | 共享 SerDes Lane 已被 PCIe 或 USB 占用（详见第 3 节） | 查所有引用同一 `&combophy` 的 DTS 节点与已加载驱动 |
| **`ndo_open` DMA 复位超时** | `ip link set <dev> up` 返回 `Connection timed out`（`-110`），日志 `Failed to reset the dma` | 见第 2 节专门排查矩阵 | 绝不直接拉大超时掩盖问题 |

> **易错提示**：当 `ip link set <dev> up` 失败后，`ethtool <dev>` 可能显示伪值（如 `PHYAD 0`、`autoneg off`），不能据此推翻 `dmesg` 中已成功 attach 的 PHY 地址。

---

## 2. DMA 复位超时（`Failed to reset the dma`）专项排查

Synopsys DWMAC / XGMAC 在 `ndo_open` 阶段会置位 DMA 软件复位（`SWR`）并轮询硬件自动清零。硬件清零 `SWR` **必须同时具备有效总线时钟与 MAC 接口收发时钟**。

**MDIO 能识别外置 PHY 不代表数据接口时钟已接通**（MDIO 是独立低速管理总线）。按以下顺序核查：

1. **RGMII Pad 时钟门控（Clock Gate）与延时耦合坑**
   - 核查平台胶水驱动是否把 **Pad RX/TX 时钟使能位（Gate）** 与 **RGMII 延时选择位（Delay）** 绑在了同一条件分支中。
   - **经典故障模式**：板子采用 `phy-mode = "rgmii-id"`（由 PHY 提供延时，因此 DTS 不配 SoC 延时属性），驱动若只在纯 `"rgmii"` 或存在延时属性时才写系统寄存器，会漏开 Pad RX/TX 时钟门控，导致 DMA 复位超时。
   - 核查 `resume` / `plat_init` 路径是否同样恢复了时钟门控与多路复用器（深度休眠可能丢失硬件状态而 CCF 仍缓存旧频率）。
2. **外置 PHY 未输出 `RXC` 时钟**
   - PHY 处于复位态（复位 GPIO 极性反或释放后未满足手册最小等待延时）、供电异常、处于 Power Down，或因 EEE/LPI 停钟。
   - 查 PHY `BMCR (0x00)` 是否误置 `PDOWN (bit[11])` 或 `ISOLATE (bit[10])`。
3. **内核时钟/复位框架配置不匹配**
   - 对比已知正常板卡的 `.config`，核查平台时钟复位框架开关（如硅片配置与 FPGA/HAPS 特例宏冲突），确认未漏配 `CLK`/`RESET` 框架宏导致驱动走空或走错复位分支。
4. **SGMII / USXGMII SerDes 时钟未就绪**
   - 高速口 DMA 复位可能依赖 XPCS/SerDes 提供的 `rx_clk` / `tx_clk`；若 Combo PHY `phy_init`/`phy_power_on` 失败、参考时钟未起振或 XPCS 处于 `PSEQ` 未就绪态，同样会触发 DMA 复位超时。

```sh
cat /sys/kernel/debug/clk/clk_summary | grep -Ei 'eth|emac|gmac|xgmac|rgmii|xpcs|combo|serdes'
```

---

## 3. Combo PHY 复用（PCIe / USB / Ethernet 共享 SerDes）排查

许多 SoC 的高速 SerDes（Combo PHY / Multi-PHY）在 PCIe、USB3 与 Ethernet（SGMII / HSGMII / USXGMII）之间硬件复用同一条物理 Lane。初始化失败或链路异常时，按以下 4 步核查：

### 3.1 核查 Lane 所有权互斥
- 检索当前系统及 DTS 中所有引用同一 `combophy` 节点的消费者（PCIe、USB3、ETH）：
  ```sh
  dmesg | grep -Ei 'combophy|serdes|pcie|usb|xpcs|ebusy|owned'
  ls -l /sys/class/phy/
  ```
- **典型冲突**：DTS 中同时将共享同一 Lane 的 `pcie` / `usb` 与 `eth` 均设为 `status = "okay"`，先 probe 的驱动抢占所有权，后 probe 的驱动返回 `-EBUSY`。
- **排查原则**：确认板级原理图物理连线归属；禁用不使用的复用控制器，或在热切换/驱动卸载路径确认 `phy_power_off()` + `phy_exit()` + 互斥锁释放均成对执行。

### 3.2 核查 `phy` 框架绑定与调用链
完整调用链通常为：`devm_phy_optional_get(dev, "serdes")` → `phy_init()` → `phy_set_mode_ext(PHY_MODE_ETHERNET, interface)` → `phy_set_speed(lane_speed)` → `phy_power_on()`。
- 核对 DTS 节点是否同时配齐 `phys = <&combophyX>;` 与 `phy-names = "serdes";`（名称必须与驱动中 `devm_phy_optional_get` 字符串逐字一致，否则拿到 `NULL` 静默跳过初始化！）。
- 核对 `lane_speed` 与 `phy-mode` 对应关系：
  - `sgmii` → `1000`（1.25 Gbaud）
  - `hsgmii` / `2500base-x` → `2500`（3.125 Gbaud）
  - `usxgmii` → `10000`（固定 10.3125 Gbaud，低速靠数字层符号重复，**不能把 SerDes 线速降频**）
- 核对休眠唤醒（`suspend` / `resume`）是否成对执行 `phy_power_off` / `phy_power_on` 并触发 XPCS/PMA 重新初始化。

### 3.3 核查 Combo PHY 参考时钟源与 SSC 扩频
- 共享 PCIe/ETH 的 Combo PHY 常提供**外部 100 MHz 时钟**与**片内 PLL 时钟**两种来源：
  - **关键雷区**：PCIe 常开启向下扩频时钟（SSC，-0.5% ≈ -5000 ppm），而 IEEE 802.3 以太网要求参考时钟频偏在 **±100 ppm** 内。若以太网复用了带 SSC 的 PCIe 参考时钟，会导致 SGMII/USXGMII 失锁或巨帧 FIFO 溢出。
  - 若从源码/DTS 切换了外部时钟与片内 PLL（例如 `external-pll-clock` 类属性），**必须读回实际硬件时钟多路选择寄存器与 PLL 输出使能寄存器**，确认 DTB 确实生效。

### 3.4 核查模块依赖与生命周期
- 若 MAC 驱动或 Combo PHY 驱动为可加载模块（KO），核实加载顺序（先 Combo PHY provider / XPCS，再 MAC 平台驱动，否则触发 deferred probe）。
- 确认 `phy_ops->owner = THIS_MODULE`，避免消费者持有期间意外卸载 Combo PHY 模块导致空指针或悬空回调。
