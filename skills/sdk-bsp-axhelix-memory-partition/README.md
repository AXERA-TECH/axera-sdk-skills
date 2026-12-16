# sdk-bsp-axhelix-memory-partition

AX8860（AXHELIX）BSP 内存与存储分区 Skill。以选定 AXHELIX SDK 的 `partition.mak` 和实际板卡为准，规划 Linux/CMM 和固件预留内存，审计 eMMC、SPI NAND、SPI NOR、NOR+NVMe 分区，并比对源码、AXP/OTA 产物和板端布局。

## 安装与使用

将本仓库放入代理的技能目录并保留相对路径。例如，Codex 使用 `${CODEX_HOME:-$HOME/.codex}/skills/sdk-bsp-axhelix-memory-partition`。也可直接让代理读取 [SKILL.md](SKILL.md)。目标工程以实际 `p=` 和板端日志为准，不按工作区中存在的板型目录推断。

```text
使用 $sdk-bsp-axhelix-memory-partition 只读审计 AX8860_emmc。
对照当前 SDK 和 AXP 中的 XML，说明 rootfs 的镜像大小、实际分区大小和首启扩容条件。
```

## 文档导航

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | 工作流、项目选择与验收边界 |
| [DDR 布局与生效链](references/ddr.md) | OS/CMM、64 位地址、DDR 档位、固件预留和板端取证 |
| [存储分区与固件传播](references/storage.md) | 介质分支、分区增删扩容、A/B、AXP/OTA 和板端一致性 |

## 评测与 CI

本仓库同时提供 skill 的回归评测和 CI 门禁，结构与 `sdk-bsp-sys-diag-skill` 一致。

- `evals/`：2 个只读审计用例，覆盖默认 DDR 档位的 Linux/CMM 划分，以及 `_L2` 档位与 DT memory 限制。`semantic-rubric.json` 定义评分项，`SEMANTIC_REVIEW.md` 说明两阶段协议。
- `scripts/`：评测编排与单元测试。`install.py` 只投影运行时文件（`SKILL.md`、`agents`、`references`）。
- `ci/`：静态检查 + 单元测试 + `axap-eval` + 独立语义评审。

本地可先跑以下检查：

```bash
python3 scripts/sync_eval_assertions.py --check
python3 scripts/test_eval_assertions.py
python3 scripts/test_semantic_ci.py
```

首版已离线核对 6 个工程的 Make 展开、5 个工程的 XML 生成，以及 eMMC A/B 与新增数据分区的模拟结果。没有进行完整 SDK 构建或板端刷写验证。Skill 默认只读审计，分区变更和实际刷写分别按 [SKILL.md](SKILL.md) 的条件执行。
