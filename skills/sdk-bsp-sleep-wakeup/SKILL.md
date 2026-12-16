---
name: sdk-bsp-sleep-wakeup
description: 为 m57 和 ax637 系列组织 BSP 休眠唤醒分析、实现与板端验证，区分 AX637 主线与支持休眠唤醒的 AX637R。用户要求分析 suspend/resume、排查休眠失败或唤醒异常、接入唤醒源时使用。
---

# Axera Sleep / Wakeup

## When to use

- 分析应用业务、主域 OS 与安全域之间的休眠唤醒流程
- 诊断休眠失败、唤醒异常、业务恢复失败或耗时异常
- 核对或接入具体 timer / GPIO 唤醒源
- 修改休眠相关实现，或制定并执行板端验证

## Routing

1. 优先采用当前请求的参数，缺失项复用本会话中用户明确提供的平台、场景、SDK 路径和任务偏好；重新打开 skill 时继续当前任务。用户变更目标时，以最新说明为准。
2. 平台明确后读取对应平台入口，场景明确后按问题加载具体 reference。源码路径按任务需要取得，参考资料问答可直接进行。
3. 首次识别或目标变更时，以一句话说明目标和来源，例如“M57 Linux + AUTOSAR，沿用本会话选择”，随后处理请求。
4. 缺少会影响结论的目标信息时，按下节一次询问必要的缺失项。未登记的平台或场景说明资料状态，依据用户工程建立证据。

## Platform and target confirmation

按任务收集必要信息，已明确的字段直接使用：

| 信息 | 何时需要 | 选项或输入 |
| --- | --- | --- |
| 平台 | 平台相关问题 | `M57`、`AX637` 主线、`AX637R`；后两者均路由到 `ax637` 系列入口 |
| 平台场景 | 结论依赖主域 / 安全域环境时 | M57：`M57 Linux + AUTOSAR`、`M57 QNX + AUTOSAR` 均已接入，共用安全域与主域固件主线，QNX 另有 force-sleep 配套配置；AX637 系列：主域 Linux + 安全域 RT-Thread，AX637R 支持且共用主域固件流程，默认 AX637 主线不支持 |
| 源码路径 | 当前 SDK 分析、修改或板端验证时 | 用户提供的 SDK 根目录或源码片段；分仓库时分别提供主域、安全域位置 |

- 参考问答：平台和相关场景明确后直接读取资料并回答，标明参考 SDK。用户说“暂时不需要源码”时按此方式继续。
- 固定 SDK 问答：已收录的类型、配置代码、流程与成功日志直接按资料回答，引用 skill reference，无需提供或读取 SDK 源码。M57 安全域休眠流程、单核/锁步与双核 split 区别、两核休眠和 mailbox 唤醒顺序、常规休眠与主域掉电区别、配置条件及成功日志见 [AUTOSAR 休眠状态资料](references/platforms/m57/autosar-sleep-status.md)。AX637R 的 GPIO/TIMER 配置、安全域状态机、成功日志及 Linux sample / APP 集成见 [AX637 系列入口](references/platforms/ax637.md)，按问题读取其专题；实际板端结果按用户提供的观测判断。
- 主域固件问答：所有已登记且支持休眠唤醒的平台和 OS 场景，共用 [主域 PSCI / ATF 通用资料](references/atf-suspend-resume.md)，覆盖 OCM 搬运、DDR/CPU 低功耗、BL31 warm boot 和返回 OS。直接引用资料回答，无需读取 SDK 源码；具体函数、地址和宏按平台实现定位，OS 恢复入口不一律写成 Linux `cpu_resume`。默认 AX637 主线仍不支持；区分 SYSTEM_SUSPEND、CPU_SUSPEND、s2idle 与板级主域掉电。
- QNX 专属问答：应用 API、powerman 两阶段提交、RPMSG、日志与统计边界读取 [QNX 资料](references/platforms/m57/qnx.md)；模块先后顺序、完整数组、模块枚举或配置位置读取 [QNX 模块调度顺序](references/platforms/m57/qnx-dispatch-order.md)，先给出公共头文件中的默认 ID 升序，再说明私有分组仅强制调整部分模块，最后按需定位运行时数组；构建宏、WFE/SEV、硬件 ready、失败清理及唤醒配套读取 [QNX force-sleep](references/platforms/m57/qnx-force-sleep.md)。共用 AUTOSAR 代码不代表构建宏一致，固定问答无需再次索取 SDK。
- 当前工程任务：使用已提供的 SDK；缺少源码位置、板型或构建信息时，一次用一个简短问题收集本任务必需的缺失项，并继续可独立完成的资料分析。
- 场景映射：M57 的“Linux 主域”对应 `M57 Linux + AUTOSAR`，“QNX 主域”对应 `M57 QNX + AUTOSAR`。运行环境展示使用 AUTOSAR；用户输入的 MCAL 可识别为该场景，源码路径、代码标识符和驱动层名称保留实际写法。以用户明确提供的环境覆盖该映射。
- AX637 系列：直接采用已登记的 Linux + RT-Thread 环境，展示为 `AX637 Linux + RT-Thread` 或 `AX637R Linux + RT-Thread`。支持范围问答直接说明型号差异；具体休眠任务使用用户明确提供的型号，若仅指定系列且型号会影响任务，一次询问 AX637 主线还是 AX637R。默认 AX637 主线的请求直接说明不支持休眠唤醒；AX637R 主域 Linux 内核流程与已有 Linux 路径共用（用户确认），PSCI / ATF 使用通用资料，RT-Thread 和用户态 sample 使用本平台专题。工程实现与验证按其源码建立证据。
- 目标变更：检查原场景和 SDK 是否仍适用，只补充受变更影响且尚未明确的信息。仅打开 skill 而无具体任务时，询问本次分析目标。
- 首次问询：平台和运行环境未知时，在问题后附具体示例，例如“这次要分析哪个平台和运行环境，以及什么休眠唤醒问题？例如：M57 Linux + AUTOSAR，了解 GPIO 唤醒配置。”已知项直接使用，问题只收集缺失信息。

## Instructions

1. **加载场景资料**：按路由读取相关 reference。参考问答据此给出结论；当前工程任务以用户 SDK 建立结论，源码与参考样本不一致时说明差异。普通 Linux 模块采用标准 suspend/resume 框架，重点追踪自定义业务接口、跨域流程和统计。
2. **核对源码范围**：当前工程任务仅访问用户为该目标提供的 SDK 或源码片段。检查文件可读性，通过符号定位实际版本和所选配置；缺失时询问对应位置或片段，保留已明确的信息。
3. **追踪实际流程**：根据问题核对应用入口、回调/锁、主域挂起恢复、跨域通知、安全域任务和硬件入口；M57 追踪 AUTOSAR，AX637R 追踪 RT-Thread。未读取的实现、未确认的构建选择与板级连接列为未确认。
4. **核对唤醒资源**：参考问答使用资料中已收录的 timer / GPIO 证据；当前工程任务读取驱动执行分支、所选生成配置、IRQ 初始化与板级证据，具体要求见下节。
5. **完成任务**：直接问答在对话中给出结论和源码定位，无需运行 CI 或生成文件。实现仅修改目标文件并运行已有最小检查；板端验证记录操作、实际观测和恢复方式。
6. **报告证据**：源码路径相对目标 SDK 根目录；分仓库时注明所属仓库。资料说明标为参考 SDK，源码结论引用当前文件/行号，板端未执行时标为未验证。

用户要求初始化或生成分析报告时，先读取[交付契约](references/sleep-wakeup-contract.md)，再用安装目录中的渲染器创建输出目录和骨架：

```bash
python3 <skill-dir>/scripts/render.py --input request.json --out out
```

`<skill-dir>` 为本文件所在目录。只初始化时，直接运行渲染器，成功后原样交付；输出目录由渲染器创建。只有用户要求继续分析、实现或验证时，才按实际证据补充报告。

参考问答若指定写入文件，先创建目标文件的父目录（如 `mkdir -p out`），再写答案，写完后读取核对。

## Wakeup source evidence

- **支持说明**：M57 Linux + AUTOSAR 与 M57 QNX + AUTOSAR 共用相同的 AUTOSAR 唤醒源类型、资源与配置代码，支持说明仅列 TIMER 和 GPIO（DEB GPIO）。
- **配置示例**：两种 M57 场景询问唤醒类型、具体资源或配置代码时，读取 [M57 AUTOSAR 唤醒源](references/platforms/m57/autosar-wakeup.md)，直接展示对应的 C 示例。配置实例使用 `Wakeup_Source_Cfg Wakeup_Source`；运行时配置使用已核实的字段更新和 `Wakeup_Source_Init(&Wakeup_Source)`，附必要的时钟或中断前提。
- **AX637R 配置**：读取 [RT-Thread 唤醒源](references/platforms/ax637/rtthread-wakeup.md)，支持说明仅列 TIMER 和 GPIO（DEB GPIO）。直接展示 Kconfig / `.config` 示例及基础依赖，注明选择在编译时生效。其驱动通过 `PMU_*` 宏配置，不套用 AUTOSAR 的运行时配置接口。
- **Timer**：所属域、硬件实例/channel、GPT 逻辑 ID、IRQ、超时值及单位/时钟依据。
- **GPIO**：完整候选引脚清单、Port 配置符号、复用、触发类型、IRQ；Port ID、Linux GPIO 编号、封装脚号和板上连接分别核实。
- **实际选择**：区分驱动可选资源、当前构建所选配置启用项和板端验证结果。默认值需注明来源和构建选择依据。
- **实现证据**：支持结论以驱动执行分支为依据。未知字段明确说明，不以参考样本补默认值。

## Boundaries

- SDK 结论以本轮用户源码为准，reference 不等于实际配置或板端验证。
- 修改或板端操作前，按任务补齐板型、工具链、构建入口和目标模式。
- skill 仓库及参考问答中的 SDK 证据统一使用 SDK 根目录相对路径；引用 skill 资料，不生成指向个人 SDK 目录的绝对路径链接。板端 `/sys`、`/proc` 等接口保留实际名称。

## 平台矩阵

| 平台 | 场景与资料状态 | 路由入口 |
| --- | --- | --- |
| `m57` | Linux 与 QNX 主域流程已接入，共用主域固件主线和 AUTOSAR；QNX 另有 force-sleep 配置与统计边界 | [references/platforms/m57.md](references/platforms/m57.md) |
| `ax637` | Linux + RT-Thread；AX637R 已接入唤醒配置、安全域状态机、Linux sample / APP 集成及共用主域固件；默认 AX637 主线不支持 | [references/platforms/ax637.md](references/platforms/ax637.md) |

主域 PSCI / ATF 问题统一读取通用资料。OS 专属问题按场景加载：M57 Linux 见 [Linux 资料](references/platforms/m57/linux.md)，QNX 见 [QNX 资料](references/platforms/m57/qnx.md)。AUTOSAR 唤醒源问题读取上文共用资料。
