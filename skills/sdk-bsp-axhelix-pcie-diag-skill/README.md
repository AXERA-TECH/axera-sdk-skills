# sdk-bsp-axhelix-pcie-diag-skill

面向 AXHelix SDK 用户开发者与使用者的 PCIe 配置指导与故障诊断 Skill。

- 维护责任人：BSP
- Skill 名称：`sdk-bsp-axhelix-pcie-diag-skill`

## 目录结构

```text
sdk-bsp-axhelix-pcie-diag-skill/
├── SKILL.md                             # 轻量路由入口、硬性门禁与完成判据
├── README.md                            # 本说明文件（不进入自动加载链路）
├── rules/
│   ├── triage-workflow.md               # 角色识别、5级漏斗、证据门禁与采集策略
│   ├── config-rc-ep.md                  # RC/EP/Switch/C2C/U-Boot/驱动栈配置指导
│   ├── diag-enum-and-boot.md            # 枚举、ReBAR、PCIe-NOR Boot、复位与 VFIO/IOMMU 诊断
│   ├── diag-link-clock-phy.md           # 链路训练、速率/宽度、AER、时钟时序与信号质量引导
│   └── diag-throughput-and-xfer.md      # HDMA、MMIO、VNet 吞吐与数据面诊断
├── knowledge_base/
│   ├── axhelix-hw-map.md                # 控制器拓扑、PHY 互斥、接线表、DTS/proc/模块参数速查
│   ├── ltssm-aer-codes.md               # LTSSM、LnkSta、AER 与启动/生命周期状态码速查
│   ├── known-pitfalls.md                # AXHelix 高频已知坑点与症状映射库
│   └── perf-baselines.md                # 性能参考基线与 6 维对比口径
├── scripts/
│   ├── collect_pcie_diag.sh             # 目标机零副作用只读证据采集脚本
│   └── parse_pcie_diag.py               # 离线日志与采集包自动体检脚本（Python 3 标准库）
├── guide/
│   └── usage-guide.md                   # 用户开发者使用说明与典型示例
├── templates/
│   └── diag-report-template.md          # 配置交付与根因诊断标准输出模板
└── evals/
    ├── cases.md                         # 场景与预期行为
    ├── suite.yaml                       # AXAP 评测入口
    └── cases/                           # 离线输入和逐例判分
```

## 维护与校验命令

修改本 Skill 后，在仓库根目录执行：

```bash
bash -n scripts/collect_pcie_diag.sh
python3 -B -m unittest discover -s tests -v
```

使用方式与典型示例请参见 `guide/usage-guide.md`。
