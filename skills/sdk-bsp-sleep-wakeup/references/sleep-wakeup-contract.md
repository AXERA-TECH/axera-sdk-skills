# 输入与交付契约

## 输入

`request.json` 是对象，支持以下字段：

| 字段 | 约束 |
| --- | --- |
| `platform` | 必填，严格为 `m57` 或 `ax637`；AX637R 使用系列 ID `ax637` |
| `task` | 必填，为 `analyze`、`implement` 或 `validate` |
| `sdk_root` | 渲染初始化可选；实际源码分析使用用户为当前目标提供的根目录或源码位置。渲染器不读取该路径 |
| `sdk_revision` | 可选，分支/提交或发布版本字符串 |
| `board` | 可选，板型字符串；AX637 系列任务注明 AX637 主线或 AX637R，例如 `AX637R` |
| `sleep_mode` | 可选，用户目标模式字符串，待 SDK 证据确认 |
| `wake_source` | 可选，用户目标唤醒源字符串，待板型证据确认 |
| `symptom` | 可选，现象或目标字符串 |

直接问答不要求 `request.json`；目标信息复用、缺失项询问和参考资料问答按 `SKILL.md` 执行。下列 JSON 契约仅用于任务初始化与报告产物。

可选字符串如果提供，必须非空。拒绝未知字段。任务初始化只要求平台和任务；具体实现和板端验证需要补齐 SDK、板型等上下文。

## 输出

`result.json` 含 `schema_version: 1`、`status`、`request`、`platform_reference`、`issues`、`evidence` 和 `verification`。

- `incomplete`：输入缺失或不合法。`issues` 列出字段名，平台无效时 `platform_reference` 为 null，不生成 `analysis.md`。
- `needs_evidence`：输入可路由，已生成报告骨架，但尚无任务结论。这是渲染器对有效输入的唯一成功初始化状态。
- `complete`：由执行技能的 agent 在完成实际任务后设置。分析结论有来源；实现有变更与构建/测试结果；验证有实际板端记录。不能仅凭渲染器成功退出设置此状态。

只初始化时，无论输入是否完整，都保留渲染器生成的 `evidence: []` 和 `verification: []`。此阶段没有执行检查，也无需为计划中的检查追加条目。

实际任务报告中，`evidence` 是对象数组，每项含 `claim`、`source` 和 `locator`；source 指向 SDK 文件、文档或实际采集日志，locator 为行号、章节或日志时间。`verification` 是对象数组，每项含 `check`、`status` 和 `detail`，status 为 `passed`、`failed` 或 `not_run`。对任务要求但未执行的硬件检查记录 `not_run`，并在 `detail` 说明原因。只有实际执行检查且有可定位的结果证据时才能记录 `passed` 或 `failed`。

`analysis.md` 使用内置模板，包含上下文、证据、休眠/恢复路径、唤醒源、变更或验证计划、结果与未确认项。只完成用户请求的任务；框架初始化不需要更改 SDK 或操作板卡。

已有输出目录不覆盖；非法 JSON 返回非零退出码且不生成输出。合法 JSON 中的契约问题生成 `incomplete`，便于批处理。
