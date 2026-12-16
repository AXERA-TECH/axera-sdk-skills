# PCIe RC / EP 模式与多芯拓扑配置指导

本规则覆盖 AXHelix 的 RC 模式（Linux / U-Boot）、EP 模式（NOR SPL + Slave Runtime）、单芯 / Switch / C2C 级联拓扑，以及 Host/Slave 驱动编译、加载与卸载规范。

## 1. 先选控制器与拓扑（核对硬性互斥约束）

在修改任何 DTS 或 SPL 代码前，先对照 `knowledge_base/axhelix-hw-map.md` 核对以下 4 条硬约束：

1. **同一控制器互斥**：同一个 PCIe controller 不能同时开启 RC 与 EP；也不能在 SPL 中同时作为 `host_ep` 与 `PCIE_FIXED_RC`。
2. **PHY1 共享互斥（高发陷阱）**：`PCIe5_0` 跑 **x8** 模式时同时占用 PHY0 + PHY1，此时 **`PCIe5_1` 必须保持禁用**。若同时使能，Linux PHY 驱动 `axera_pcie_phy_init()` 返回 `-EBUSY`，SPL 阶段后初始化方会覆盖 PHY1 归属导致先建链路断开。
3. **ComboPHY 共享互斥**：`PCIe3`（x1）共享 ComboPHY，内核中通过 `axera_combophy_acquire(AXERA_COMBOPHY_PCIE)` 仲裁；同一板级 DTS 中不能与占用同一 ComboPHY 的其他外设同时启用，否则报错 `ComboPHY is owned by another function`（`-EBUSY`）。
4. **Lane Reversal 合法性**：PCB 走线反转必须严格符合 `knowledge_base/axhelix-hw-map.md` 中验证过的线序表，且 TX 与 RX lane 顺序一致。拆分为双 x4 时，`PCIe5_0` 仅使用 x4 PHY 接 x2 设备仅支持 `01`/`10`，不支持 `67`/`76`。

## 2. RC 模式配置（AXHelix 作为主控）

### 2.1 Linux 内核 DTS 配置

基础节点定义在 `kernel/linux/linux-6.18.33/arch/arm64/boot/dts/axera/axhelix.dtsi`，板级 DTS（如 `AXHelix_emmc.dts`、`AXHelix_ssd.dts`、`AXHelix_ssd_m2.dts`）按实际端口覆写：

1. **配置共享 PHY 时钟节点**（`&axera_pcie_phy`，compatible 为 `axera,axhelix-pcie-phy`）：
   - 外部 PAD 提供 100 MHz 参考时钟：保留 `ref-pad-clk-en;`；使用片内参考时钟：在板级节点用 `/delete-property/ ref-pad-clk-en;` 移除。
   - 对端为 SRIS（独立参考时钟+独立扩频）：添加 `sris-enable;`；共参考时钟（CC）：不设置 `sris-enable;`。
   - 注意：`ref-pad-clk-en` 与 `sris-enable` 由共享 PHY 驱动读取，作用于该 PHY 节点下受控端口。
2. **启用目标 RC 节点、禁用同号 EP 节点**：
   - 核对属性名必须为 **`ctrl-id`**（`0/1/2/3`），**不要误写为 `ctl-id`**（旧文档存在笔误，驱动 `pcie-axera.c` 读取 `ctrl-id`，缺失会报错 `missing ctrl-id`）。
   - `num-lanes` 合法值：`pcie0_rc` 支持 `4` 或 `8`（兼容 `1/2` 降宽接法但 PHY 按 4/8 分配）；`pcie1_rc` / `pcie2_rc` 支持 `1/2/4`；`pcie3_rc` 仅支持 `1`。
   - `max-link-speed`：`PCIe5_0/1/2` 填 `1..5`（Gen1..Gen5）；**启用 `pcie3_rc` 时必须在板级 DTS 显式覆写为 `max-link-speed = <3>;`**（`axhelix.dtsi` 基线写了 `<5>`，超出 Gen3 能力）。
   - `reset-gpios`（PERST#）：若板级将 PERST# 接到 GPIO（例如 `AXHelix_ssd.dts` 中 `&pcie2_rc` 使用 `reset-gpios = <&gpio1 8 GPIO_ACTIVE_LOW>;` 及对应 pinctrl），必须配置正确极性；未接 PERST# GPIO 时可省略，驱动将其作为可选 GPIO 处理。
   - **中断说明**：AXHelix RC 节点不提供 INTx `interrupt-map`，驱动 `axera_pcie_map_irq()` 固定返回 `0`，所有下游 EP 必须使用 **MSI / MSI-X**（经 `msi-map = <0x0000 &its 0x0000 0x10000>;`）。
   - **Switch 多芯场景**：确认 `bus-range = <0x00 0xff>;` 与 `ranges` MEM 窗口空间覆盖 Switch 及其全部下游 EP BAR 需求。
   - **电源管理边界**：当前内核 `pcie-axera.c` 中系统休眠恢复回调（`suspend`/`resume`）处于禁用状态，请勿假设 RC 支持深度睡眠后自动恢复链路。

典型板级 RC DTS 片段（以 `PCIe5_2` 接 NVMe SSD 为例）：

```dts
&axera_pcie_phy {
    ref-pad-clk-en;
    /* 若对端使用 SRIS，取消下一行注释 */
    /* sris-enable; */
    status = "okay";
};

&pcie2_rc {
    pinctrl-names = "default";
    pinctrl-0 = <&bootmode5_gpio1_a08_pins>;
    reset-gpios = <&gpio1 8 GPIO_ACTIVE_LOW>;
    num-lanes = <4>;
    max-link-speed = <5>;
    status = "okay";
};

&pcie2_ep {
    status = "disabled";
};
```

### 2.2 U-Boot 阶段 RC 与 SSD 启动配置

- 在 `AXHelix_ssd` / `AXHelix_ssd_m2` 工程中，NVMe 所在的 `PCIe5_2` RC 由 U-Boot `drivers/pci/pcie-axera.c` 初始化，因此 SPL `boot/bl1/driver/pcie/pcie-boot.c` 中该端口固定设为 `PCIE_FIXED_NONE`，避免 SPL 提前抢占控制器。
- U-Boot RC 驱动默认在早期按 Gen1 建链（PERST# 断言 200 us、释放后等待 100 ms），进入 Linux 后由 `pcie-axera.c` 重新初始化并逐代爬坡至目标速率。
- **验证命令**（AXHelix RC Linux 侧）：
  ```bash
  dmesg | grep -iE 'axera-pcie|PCIe[0-3]|nvme'
  lspci -tvnn
  lspci -vvv | grep -E '^[0-9a-f]{2}:|LnkCap:|LnkSta:|DevCtl:'
  ```
  预期看到 `PCIe<N> link ready at Gen<X> (... x<W>)`、`PCIe<N> root complex initialized` 及下游设备 BDF。

## 3. EP 模式与多芯级联配置（AXHelix 作为 Slave / 加速卡）

EP 模式配置分为 **SPL 早期初始化** 与 **Slave Linux Runtime DTS** 两层，职责严格解耦：

- **SPL（`boot/bl1/driver/pcie/`）**：负责实际选定 EP controller、配置参考时钟/SRIS/速率/宽度、初始化 BAR/iATU/remap/MSI-X、开启 LTSSM、建立下游 C2C RC（如有）并发布启动状态。
- **Slave Linux Runtime DTS（如 `AXHelix_card.dts` 的 `pcieep_runtime`）**：仅用于内核启动后创建运行时设备对象和引用控制器/remap 资源，**不负责 EP 模式切换或早期硬件建链**。

### 3.1 SPL 选择 EP 控制器与拓扑（`boot/bl1/driver/pcie/pcie-boot.c`）

1. **单芯或 Switch 多芯**：修改 `default_boot_cfg.default_host_ep` 为实际接 Host 的控制器（`PCIE5_0`、`PCIE5_0_X8`、`PCIE5_1`、`PCIE5_2`、`PCIE3`）。
2. **C2C 级联（最多 4 芯）**：在 `default_fixed_plan[]` 中将连接下一级芯片的控制器设为 `PCIE_FIXED_RC`，并按级联剩余深度逐级填写 `n_downstream`：
   - 4 芯级联时：Root Slave = `3`，Child 1 = `2`，Child 2 = `1`，末级 Child 3 = `0`（末级角色改为 `PCIE_FIXED_NONE`）。
   - SPL 强约束：单颗芯片最多 1 个 `PCIE_FIXED_RC`，且不能与 `default_host_ep` 相同。
   - **重要提示**：若 Linux 侧打算将该端口当成普通 RC 使用（如 `AXHelix_emmc` 的 `PCIe5_2`），SPL 中该控制器必须为 `PCIE_FIXED_NONE`，避免 SPL 提前以级联 RC 初始化。

### 3.2 SPL 配置参考时钟、SRIS、速率与宽度（`boot/bl1/driver/pcie/pcie.c`）

在 `pcie_ctrl_info_table[]` 对应条目修改静态属性：

| 字段 | 可选值与说明 |
| --- | --- |
| `ref_pad_clk_en` | `1` = 外部 REFCLK PAD 输入（默认）；`0` = 片内参考时钟 |
| `sris_en` | `0` = CC 共参考时钟（默认）；`1` = SRIS 独立参考时钟与扩频 |
| `link.link_speed` | `PCIE_LINK_SPEED_GEN1`..`PCIE_LINK_SPEED_GEN5`（数值 1..5，不是位移掩码；PCIe5 默认 Gen5，`PCIE3` 默认 Gen3） |
| `link.link_mode` + `link.lane_width` | 成对匹配：`X1` / `X4` / `X8` |

示例（将 `PCIE5_0` 降速到 Gen3 x4 用于稳定性隔离）：

```c
.ref_pad_clk_en = 1,
.sris_en = 0,
.link = { PCIE_LINK_SPEED_GEN3, PORT_LINK_MODE_X4_LANES, PORT_LOGIC_LINK_WIDTH_X4_LANES },
```

### 3.3 Slave Linux Runtime DTS 配置（`AXHelix_card.dts`）

- **Host/Switch 直连节点**（`type = "host-ep"`）：
  - `boot-ctrls` 与 `boot-remaps` 按 BL1 `host_ep` 枚举顺序（`5_0, 5_0_x8, 5_1, 5_2, 3`）索引；
  - `ctrl`、`ctrl-id`、`host-chip-remap` 需与实际 EP 控制器一致；
  - `pcieep_runtime` 保持 `msi-hwlock`、`msi-hwlock-id`、`msi-hwlock-required` 配置，防止多核并发访问 MSI。
- **C2C 级联节点**（`type = "c2c-map"`）：
  - 同时启用 `&c2c_map`（配置 `chip_topo`、`chip_id`、`prev_link`、`next_link`、`windows` 与 `chip-id_gpios`）和 `pcieep_runtime` 下的 `type = "c2c-map"` 子节点；
  - `root-chip-id`、`ctrl-id` 和映射窗口须与 SPL 拓扑完全一致。

## 4. 镜像编译、烧录与驱动加载顺序

### 4.1 构建 `AXHelix_card` 镜像（一次构建同时产出 AXP + PAC）

```bash
make -C build p=AXHelix_card all install pac
```

- **AXP**（`build/out/AXHelix_card_pcie_*.axp`）：仅用于通过 AXDL 烧录到板卡 NOR Flash（首次部署、修改 SPL 或分区变更时必须重烧）。
- **PAC**（`build/out/AXHelix_card_pcie_*.pac`）：部署到 Host 侧 `/lib/firmware/axcl/axhelix_card.pac`，由 Host 驱动通过 PCIe DMA 自动下载 U-Boot、ATF、DTB、Kernel、rootfs。

### 4.2 编译与加载 Host / Slave 驱动及工具

```bash
# SDK 内直接编译驱动与工具
make -C kernel/osdrv/ext_drv/pcie/host all install
make -C kernel/osdrv/ext_drv/pcie/slave all install
make -C msp/sample/pcie p=AXHelix_card all install
```

x86 / 第三方 ARM64 主控若使用独立 Host 驱动包，直接针对目标运行内核 headers 编译对应模块。

**加载顺序（严格按依赖）**：

```bash
# Host 侧（可选模块参数示例：bar0_size_mb=1 p2p_enable=1）
insmod ax_pcieh_core.ko
insmod ax_pcieh_xfer.ko
insmod ax_pcieh_dbg.ko     # 使用 pcie_tool 主动验证时加载
# 等待设备进入 READY 后再加载 vnet（避免启动未完成返回 -EAGAIN/-11）
insmod ax_pcieh_vnet.ko

# Slave 侧
insmod ax_pcieep_core.ko
insmod ax_pcieep_xfer.ko
insmod ax_pcieep_dbg.ko    # 使用 pcie_server 或 /proc/ax_proc/pcie/ep 时加载
insmod ax_pcieep_vnet.ko   # 使用虚拟网卡时加载
```

**卸载顺序（必须完整逆序卸载）**：

```bash
# 推荐使用 SDK 脚本或严格按以下逆序执行：
rmmod ax_pcieh_vnet 2>/dev/null || true
rmmod ax_pcieh_dbg  2>/dev/null || true
rmmod ax_pcieh_xfer 2>/dev/null || true
rmmod ax_pcieh_core 2>/dev/null || true
```

> **重要警告**：卸载 `ax_pcieh_xfer` 会触发对端设备物理复位并使 `ax_pcieh_core` 中设备状态变为 `DOWN`；**禁止仅卸载并重装 `ax_pcieh_xfer` 而不重载 `ax_pcieh_core`**，必须连同 `ax_pcieh_core` 一并卸载后按序重载。

## 5. 生效验证清单

1. **枚举与链路**：Host 执行 `lspci -d 1f4b: -vvv`，确认 BDF 存在、`LnkSta` Speed/Width 符合配置且无 `downgraded`。
2. **驱动就绪**：Host 执行 `cat /proc/ax_proc/pcie/host/summary` 与 `cat /proc/ax_proc/pcie/host/card0/dev0/status`，预期 `state=READY`、`link=up`、`io_blocked=0`、`last_error=none`。
3. **工具闭环**（Slave 启动 `pcie_server --foreground --config /etc/pcie/pcie_server.conf` 后）：
   ```bash
   pcie_tool status --device 0 --json
   pcie_tool service status --device 0 --json
   pcie_tool mmio --device 0 --channel ctrl --type verify --size 1024 --count 100 --check full
   pcie_tool dma --device 0 --direction bidirectional --size 65536 --count 200 --queue-depth 4 --check full
   ```
   预期 `state=READY`、`service=ready`、MMIO/DMA 全部 `Verify: PASS` 且 `errors=0`。
