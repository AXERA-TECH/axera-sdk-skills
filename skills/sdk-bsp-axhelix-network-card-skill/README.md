# SDK BSP Network Card Skill (`sdk-bsp-axhelix-network-card-skill`)

面向 **AX8860 与 X6（AXHELIX 系列）** 平台的 Linux 网卡排障技能包，基于 `axhelix.dtsi` 与 `stmmac` / `dwxgmac-axera` / `pcs-xpcs` / `phy-axera-combophy` 驱动栈开发，覆盖网络初始化失败、外置 PHY 握手异常、链路抖动、全链路丢包对账与分段回环，适配外置 PHY、`RGMII` / `SGMII` / `HSGMII` / `USXGMII`、`XPCS` 及共享 `Combo PHY` 复用场景。

> **适用范围**：仅面向 `AX8860`（`AX8860_*`）与 `X6`（`X6_emmc`）平台；不适用于其他芯片平台或通用 x86 网卡。

Agent 入口见 [SKILL.md](SKILL.md)。

## 目录

```text
SKILL.md                  Agent 入口与四步排障主流程
agents/                   技能发现元数据
references/               按症状分诊的四分支专项参考
scripts/                  板端只读快照脚本（nic_snapshot.sh）与安装投影器（install.py）
tests/                    安装投影、快照脚本与 eval 断言的离线单元测试
evals/                    四分支独立行为评测输入、case 契约与 evaluator-only 断言
```

## 快速使用

在目标板上采集只读基线快照（不改动网卡状态或硬件寄存器）：

```sh
sh scripts/nic_snapshot.sh eth1 /tmp/nic_diag before
```

打包仅包含运行文件的安装产物（排除评测、测试及内部工作流）：

```bash
python3 scripts/install.py --out installed-bundle
```

安装目标路径为 `installed-bundle/.axap/opencode/skills/marketplace/sdk-bsp-axhelix-network-card-skill/`。

## 静态检查与离线单元测试

```bash
python3 -m unittest discover -s tests
```

离线测试覆盖安装边界、只读快照脚本和评测断言。
`evals/suite.yaml` 登记 5 个独立行为用例；内部自动工作流与运行记录不随包交付。
