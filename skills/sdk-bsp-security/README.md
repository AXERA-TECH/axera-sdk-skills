# sdk-bsp-security

Axera M57/AX637 BSP Security skill，配合 `sdk-bsp-secure-boot` 覆盖启动链之外的安全功能。

入口见 [SKILL.md](SKILL.md)，平台识别见 [routing.yaml](routing.yaml)，维护边界见 [skill-card.md](skill-card.md)。

## 目录结构

```text
sdk-bsp-security/
├── SKILL.md
├── agents/openai.yaml
├── routing.yaml
├── platforms/{m57,ax637}.md
├── reference/{m57,ax637}/
├── skill-card.md
├── evals/{m57,ax637}/tasks.yaml
├── evals/suite.yaml
├── evals/cases/
├── scripts/install.py
└── tests/test_ci.py
```

参考 `sdk-bsp-secure-boot` 的根目录入口、平台路由、`platforms/`、`reference/` 与 `evals/` 结构；当前覆盖 M57 和已核对的 AX637 主题，具体范围见 [AX637 平台入口](platforms/ax637.md)。本包没有硬件操作脚本。

## 使用

将本目录放入工具支持的 skills 目录，安装后输入：

```text
使用 $sdk-bsp-security，比较 MCAL、TEE、Linux 和 MSP Crypto API 的算法支持。
使用 $sdk-bsp-security，定位 Secure Debug 次数耗尽后重启仍开放 UART 的原因。
使用 $sdk-bsp-security，评估目标 PLAT 的 Anti-Rollback 配置与验证步骤。
```

FAQ 包含四层硬件 HSM/Cipher 介绍、24 项 API 算法对照与实现限制；来源见 [参考索引](reference/m57/_index.md)。

## 验证与后续更新

[M57 验收场景](evals/m57/tasks.yaml) 与 [AX637 验收场景](evals/ax637/tasks.yaml) 保留用户验证反馈，供指定 SDK 或隔离夹具验收，不授权烧写或永久配置。问答清单不等于所有场景已自动化。

发现问题时保留请求、SDK/PLAT、实际回答、源码证据及预期行为；更新对应入口或参考文档，并为已复现问题补充验收场景。

## 离线评测

- 模型安装包仅包含 SKILL.md、agents、routing.yaml、platforms、reference，不包含 ci/tests/evals 或断言答案，也不修改本机全局技能。
- 首批用例覆盖 AX637 HSM 加载、OP-TEE、Cipher、eFuse，以及 M57 Secure Debug sec 权限与 Firewall 重叠/容量规则。模型根据随包基线生成 JSON 事实、中文解释和来源，独立断言检查关键事实与引用；不执行硬件命令、不依赖完整 SDK。

本地可运行 `python3 -m unittest discover -s tests`，核对安装边界和独立断言。内部工作流和运行记录不随包交付。

新增场景时，在 `evals/cases/<id>/` 提供 case.yaml、fixtures 和 evaluator-only assert.sh，并更新 `evals/suite.yaml` 的 case、smoke 和预算。当前单例预算 300 秒、全套预算 1080 秒。离线用例明确指定可读取的参考文件，完成答案文件后结束；完整 SDK 调查使用原 tasks.yaml 场景另行验证。提示词只描述任务和输出格式，断言保留预期值；现有 tasks.yaml 继续记录语义验收要求。单元测试会验证断言接受正确事实，并逐项拒绝错误事实和缺少来源的答案。

这些离线断言仅覆盖随包技术事实；新 SDK 或板端功能需另行验证。
