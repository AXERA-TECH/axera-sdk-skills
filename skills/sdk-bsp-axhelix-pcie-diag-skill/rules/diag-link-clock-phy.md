# 链路不稳定、速率训练与时钟时序诊断

本规则用于定位 **L1（物理链路、LTSSM、EQ、AER、时钟与复位时序）** 故障。所有调优坚持**单变量原则**：每次只改一项配置并记录前后基线。

## 1. 症状快速分流

| 症状 | 首选观测指标 | 第一怀疑方向 |
| --- | --- | --- |
| 链路完全起不来（`LnkSta` 无有效宽度/速率，或 RC 日志无 `link ready`） | `dmesg` RC/EP 日志、PERST#/REFCLK 测量、LTSSM 阶段 | 供电、REFCLK 缺失、`ref-pad-clk-en` 失配、PERST# 未释放、PHY 冲突 |
| 停在 Gen1（2.5 GT/s）不提速 | 当前启动阶段、两端 `LnkCap` 与 `LnkCtl2` | ROM 阶段预期停在 Gen1；或对端 `LnkCap`/`LnkCtl2` 限速；或 SPL/RC 目标速率未配高 |
| 协商降速或降宽（如 Gen5→Gen3、x4→x2） | `lspci -vvv` `LnkCap` vs `LnkSta`、RC 逐档爬坡日志 | 单/多条 lane 损伤、Lane Reversal 接线超限、Gen3+ 均衡（EQ）失败回退 |
| 链路已到 L0 但反复掉链 / 抖动 / 误码 | `lspci -vvv` AER Correctable/Uncorrectable、`dmesg` `AER:` / `Link Down` | 信号完整性（欠均衡/过均衡/反射/抖动）、ASPM L0s/L1 干扰、CC/SRIS 频偏超限 |

## 2. 先排除 4 个高频“假故障”

1. **ROM 阶段 Gen1 属预期行为**：芯片 ROM 引导阶段刻意保持 Gen1，高速训练由后续 SPL 或主控驱动完成。确认当前观测点处于 SPL/Linux 运行态后再判断提速问题。
2. **AXHelix RC 必须逐代爬坡**：`pcie-axera.c` 明确要求逐代请求速率切换（Gen1 → Gen2 → Gen3 → Gen4 → Gen5），一次性跨代跳速在本控制器上不会收敛。若看到日志出现 `settled at Gen<X>, target Gen<Y> not reached (endpoint may cap lower)`，先对比下游设备 `LnkCap` 最大速率，区分“对端本身能力上限”与“链路训练退化”。
3. **`pcie3_rc` DTS 速率越界**：`PCIe3` 物理上限为 Gen3 x1，若板级 DTS 继承了 `max-link-speed = <5>` 导致尝试爬坡到 Gen4/Gen5，请先在板级 DTS 显式改为 `max-link-speed = <3>;`。
4. **ASPM 节能状态干扰**：若仅在轻载或空闲后出现偶发链路抖动/超时，检查 `lspci -vvv` 中 `LnkCtl: ASPM`。可在 Host 侧临时添加 `pcie_aspm=off`（需重启确认）或通过 sysfs 关闭对应端口 ASPM 做隔离验证。

## 3. 时钟与复位时序专项排查

### 3.1 REFCLK 来源与 CC / SRIS 匹配

| 检查项 | RC（Linux DTS） | EP（SPL `pcie.c`） | 失配现象 |
| --- | --- | --- | --- |
| **参考时钟源** | `&axera_pcie_phy` 的 `ref-pad-clk-en`（有=外部 PAD，无=内部 PLL） | `pcie_ctrl_info_table[].ref_pad_clk_en`（`1`=PAD，`0`=内部） | 无有效参考时钟时 PHY 不工作，LTSSM 永久卡在 Detect |
| **时钟架构（CC vs SRIS）** | `&axera_pcie_phy` 的 `sris-enable`（有=SRIS，无=CC） | `pcie_ctrl_info_table[].sris_en`（`1`=SRIS，`0`=CC） | 一端 CC 一端 SRIS 时能完成接收检测，但 Polling 阶段 TS1/TS2 反复失败或高速频繁 SKP 溢出/掉链 |
| **扩频（SSC）与频偏** | CC 模式两端共用同一 100 MHz 时钟源；SRIS 模式下允许两端独立时钟与独立扩频（最大 -5000 ppm） | 同左 | 共时钟模式下若两侧接了不同晶振且开启 SSC，会出现周期性 Recovery 与 BadTLP/RxErr |

**核查动作**：
- 用示波器核实板卡金手指/连接器处 100 MHz 差分 REFCLK 幅度、频率与上电时序（PCIe CEM 要求 REFCLK 稳定至少 100 us 后再释放 PERST#）。
- 对照板级原理图确认 `ref_pad_clk_en` 与 `sris_en` 两侧完全一致。

### 3.2 PERST# 与 CLKREQ# 时序

1. **PERST# 复位脉宽与释放后等待**：
   - PCIe CEM 要求电源稳定且 REFCLK 有效后，PERST# 维持有效至少 100 us；释放后 EP/NVMe 需等待足够恢复时间（AXHelix Linux RC 驱动释放前后各等 100 ms，U-Boot RC 断言 200 us、释放后等 100 ms）方可发起配置空间访问。
   - 若板级 RC 启用了 `reset-gpios`，检查 `GPIO_ACTIVE_LOW` 极性是否与硬件电路（有无反相器）一致；极性写反会导致 EP 一直被按在复位态。
2. **CLKREQ# 信号**：
   - EP 侧 `pcie_clkreq_init()` 会将 CLKREQ# 复用引脚（GPIO1_A08）配置为输出低电平以向主板请求参考时钟。若自定义底板未接或上拉异常，主板可能关闭槽位 REFCLK，需用万用表/示波器确认 CLKREQ# 已拉低。

## 4. 按阶段逐档隔离法（定位降速、降宽与 EQ 故障）

遇到高速（Gen3/Gen4/Gen5）建链失败、降宽或频繁掉链时，严格按以下 4 步缩小变量：

1. **步骤 1 — 锁定最低基线（Gen1）**：
   - RC 侧在 DTS 临时将 `max-link-speed = <1>;`（或 EP 侧 SPL 改为 `PCIE_LINK_SPEED_GEN1`），验证能否稳定进入 L0 且无 AER 错误。
   - 若 Gen1 都无法稳定 → 问题在基础供电、REFCLK、PERST#、CC/SRIS 或物理接触/接线错误，先解基础链路。
2. **步骤 2 — 测试 Gen2（无 EQ 阶段）**：
   - 升至 Gen2（5.0 GT/s）。Gen2 不执行动态链路均衡（EQ）；若 Gen1 稳、Gen2 失败，重点检查时钟质量、倍频/速率配置与信道基础损耗。
3. **步骤 3 — 逐档测试 Gen3 → Gen4 → Gen5（含 EQ 阶段）**：
   - Gen3 及以上必须完成 4 阶段均衡（Phase 0–3，标准超时 24 ms）。Gen5 32 GT/s 需扫描多组 TX Preset，裕量不足时极易触发 24 ms 超时而回退到低速率或降宽。
   - 每升一档均检查 `lspci -vvv` 的 `LnkSta`（是否降速/降宽）、`LnkSta2`（`EqComplete+`、`EqPhase1/2/3+`）以及 AER 计数，记录第一个出现退化的速率档位。
4. **步骤 4 — 结合 AER 区分物理层与事务层**：
   - `RxErr`、`BadTLP`、`BadDLLP`、`Rollover`、`Timeout`（Correctable）持续增长 → 物理链路误码导致数据链路层不断重传（Retry）。
   - `SurpriseDown`、`DLP`、`Completion Timeout`、`Malformed TLP`（Uncorrectable）→ 链路瞬断、掉电、热复位异常或 MPS/协议违规（参考 `knowledge_base/ltssm-aer-codes.md`）。

## 5. 物理层信号质量现象判别与 FAE 升级取证

当完成上述 1–4 步后，确认**软件配置（控制器、PHY 归属、CC/SRIS、PERST#、ASPM）完全正确**，仅在 Gen3/4/5 出现 EQ 不收敛、降宽或持续 `RxErr`/`BadTLP` 时，问题归属为**物理通道/板级 SI（Signal Integrity）或 PHY 参数适配**。

- **常见硬件排查方向**（供硬件工程师自查）：
  - AC 耦合电容值与对称性、连接器/转接卡/延长线插损过大、高速差分对长度偏差（lane 间 skew 过大）、阻抗不连续（过孔 stub/焊盘反射）以及板卡散热/供电纹波。
  - 若使用转接板或延长线，先直插主板插槽复测以排除转接件插损。
- **向原厂 FAE 升级时提交的标准取证包**（避免来回沟通）：
  1. `scripts/collect_pcie_diag.sh --tar` 采集包（含完整 `lspci -vvv`、AER、内核日志与 DTS）；
  2. 逐档（Gen1/Gen2/Gen3/Gen4/Gen5）测试记录：每一档的协商 Speed/Width、`LnkSta2` EQ 状态位与 60 秒 AER 增量；
  3. 硬件背景：主板型号/CPU/PCIe Switch 型号、板卡版本、是否使用延长线/转接卡、REFCLK 架构（CC/SRIS）与实测 100 MHz 时钟/PERST# 波形截图；
  4. 如需进一步做芯片内部 PHY 眼图扫描或均衡参数调优，由原厂 FAE 依据上述基线提供专用校准与测试指引。
