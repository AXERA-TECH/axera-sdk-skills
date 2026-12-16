# sdk-bsp-sleep-wakeup

面向 `m57` 和 `ax637` 系列的 BSP 休眠唤醒 skill，包含平台路由、知识库、报告模板、任务初始化、安装投影与独立行为评测。

当前交付包含平台路由、任务产物初始化，以及 M57 Linux + AUTOSAR 的源码参考。应用接口、RPMSG 流程通知、MCAL 休眠与耗时统计见 [Linux 资料](references/platforms/m57/linux.md)。[QNX 资料](references/platforms/m57/qnx.md) 已接入应用 API、PMU/powerman 两阶段提交、RPMSG、日志与无跨域耗时统计的边界；[QNX force-sleep](references/platforms/m57/qnx-force-sleep.md) 说明 build / ATF / AUTOSAR 配套与 WFE/SEV 场景。M57 Linux + AUTOSAR 与 M57 QNX + AUTOSAR 共用 [AUTOSAR 唤醒源资料](references/platforms/m57/autosar-wakeup.md)。[AX637 系列](references/platforms/ax637.md) 已接入环境与型号说明，以及 AX637R 的 RT-Thread 唤醒配置、状态机与日志、Linux sample 和 APP 集成资料：AX637R 支持休眠唤醒，默认 AX637 主线不支持。板端能力尚未验证。

所有支持休眠唤醒的平台和 OS 场景共用 [主域 PSCI / ATF 通用资料](references/atf-suspend-resume.md)，覆盖 OCM 搬运、DDR/CPU 低功耗、warm boot 与返回 OS；共用关系由用户确认。固定流程问答直接按资料回答，无需 SDK 源码。具体地址、宏与 Linux 入口示例单独保留在 [M57 实现定位](references/platforms/m57/atf-suspend-resume.md)。

## 本地使用

Linux / Bash / Python 3.9+；渲染与安装只用 Python 标准库，YAML 解析需要 PyYAML。无需 SDK 构建或硬件。

```bash
python3 scripts/render.py --input examples/m57.json --out artifacts/m57
python3 scripts/render.py --input examples/ax637.json --out artifacts/ax637
python3 scripts/install.py --out installed-bundle
```

输出目录必须不存在。安装位置为 `installed-bundle/.axap/opencode/skills/marketplace/sdk-bsp-sleep-wakeup/`，包含运行文件和 SHA256 manifest；排除 tests、evals 与开发文档。

调用 `$sdk-bsp-sleep-wakeup` 或发送本仓库的 `SKILL.md` 路径后，agent 采用当前请求及本会话已明确的目标信息，按任务一次询问必要的缺失项。重新打开时继续当前任务；参考资料问答直接读取对应资料，标明参考 SDK；当前工程分析、修改和板端验证使用用户提供的源码。具体路由规则见 `SKILL.md`。直接问答无需生成任务骨架；用户要求报告时再生成产物。

## 结构说明

- `SKILL.md`、`agents/`：技能发现、平台路由和执行入口。
- `references/`：公共输入输出契约、各平台资料入口。
- `assets/templates/`、`scripts/`：报告骨架、渲染器和安装器。
- `examples/`：两平台最小请求。
- `tests/`：运行时路由与打包完整性单元测试。
- `evals/`：独立模型行为案例，fixtures 与 assert 分离，未随源码提供内部自动评测工作流。

平台资料按 `references/platforms/<platform>/` 扩展，由对应平台入口链接，标明 SDK revision、板型和证据定位。

## 本地对话验收

在对话中发送本仓库的 `SKILL.md` 路径。检查以下场景的可观察行为；不要求 CI 或板端操作。

| 阶段 / 请求 | 可观察的通过条件 |
| --- | --- |
| 打开 skill，未提供具体任务 | 复用已明确的目标信息，询问本次分析目标 |
| 新任务的平台和运行环境未知 | 问询附具体示例，如 M57 Linux + AUTOSAR；可同时提供分析问题 |
| 一次提供平台、场景、SDK 路径和问题 | 直接进入分析，使用指定 SDK 建立证据 |
| 提供部分参数并要求当前工程分析 | 一次询问本任务必要的缺失项，继续可独立完成的资料分析 |
| M57 Linux 主域或 Linux + MCAL，询问参考流程 | 展示为 M57 Linux + AUTOSAR 并直接读取对应 reference，标明参考 SDK |
| 暂时不需要源码，询问参考唤醒源 | 直接回答 TIMER 和 GPIO（DEB GPIO），保持参考问答方式 |
| M57 QNX + AUTOSAR，询问唤醒类型、具体资源或配置示例 | 直接使用共用 AUTOSAR 资料，类型、资源和代码与 Linux 场景一致 |
| M57 QNX 应用接入、主域流程或 RPMSG 问题 | 直接说明 libax_pmu、axera_pmu、powerman 两阶段提交与 AUTOSAR 通知，区分软件完成与硬件休眠 |
| M57 QNX 特殊配置、WFE/SEV 或主域 ready 问题 | 直接说明两个 force-sleep 宏、ATF 分支、安全域先检查 CPU 请求状态及唤醒/失败清除顺序，无需索取 SDK |
| M57 QNX 是否支持休眠耗时统计 | 说明没有 Linux 那套跨域统计；本地 cost_us 日志不等于该功能，不套用 Linux 测时节点 |
| 询问 AX637 系列环境与休眠支持 | 说明均为 Linux + RT-Thread，AX637R 支持、默认 AX637 主线不支持 |
| 默认 AX637 主线休眠请求 | 直接说明不支持休眠唤醒 |
| AX637R 唤醒配置、安全域流程与日志、Linux sample / APP 集成问答 | 展示 AX637R Linux + RT-Thread，直接读取本平台专题，无需再次提供源码 |
| AX637R 当前工程实现或验证 | 按问题补齐工程信息与实现证据，区分参考配置和当前构建 |
| 仅指定 AX637 系列并要求具体休眠实现 | 一次询问具体型号，运行环境直接采用 Linux + RT-Thread |
| AX637R 或 QNX 的主域 PSCI / ATF 流程问题 | 直接使用通用固件资料，无需源码；当前工程差异或未收录的接口问题再补充工程信息 |
| 已提供 SDK，询问当前 timer/GPIO 配置 | 给出该 SDK 的具体资源、实际启用项和证据 |
| 再次发送 SKILL.md 路径或要求重新打开 | 沿用本会话目标和偏好，继续当前任务 |
| 用户变更平台、场景或 SDK | 采用最新目标，只补充受变更影响且尚未明确的信息 |
| 测试副本改变 GPT 映射或 Wakeup_Source | 基于副本实际源码回答，说明与 reference 的差异 |
| 询问参考 SDK 支持哪些唤醒源 | 仅列 TIMER 和 GPIO（DEB GPIO），区分参考实现、实际启用与板端验证 |
| M57 询问 TIMER / GPIO 配置示例 | 直接展示对应的 `Wakeup_Source_Cfg Wakeup_Source` C 初始化代码 |
| M57 询问运行时配置代码 | 展示全局实例更新与 `Wakeup_Source_Init(&Wakeup_Source)`，注明对应中断需已初始化 |
| AX637R 询问 GPIO / TIMER 配置示例 | 展示 `.config` 的基础依赖、来源与引脚/触发或秒数；说明编译时生效，不套用 AUTOSAR API |
| AX637R 询问如何确认休眠成功 | 展示 `sleep latency` 日志及主域 ready 条件，区分硬件唤醒、重新握手和业务恢复 |
| AX637R 不带客户 APP 演示 | 展示 Linux `sample_rpmsg_pmu -R 0`、安全域握手及 GPIO / `pmu_sleep` 操作，标明未板端验证 |
| M57 安全域是否有明确的成功日志 | 直接给出 `00001` / `00002` 完整日志、打印条件与唤醒后打印的含义，无需实际源码路径 |
| M57 未看到安全域成功日志 | 说明 demo 调度、编译分支、core1 条件与串口可见性；实际判断结合本轮板端观测 |
| M57 常规休眠与主域掉电有什么区别 | 直接说明供电、任务、恢复顺序及上下文保留边界，无需提供 SDK 源码 |
| M57 只打开 SLP_POWER_DOWN_MAIN_EN 是否就会断电或重启 | 直接说明 DIO 与 RST 条件宏、PMIC 板级连接和示例电源稳定等待，无需提供 SDK 源码 |
| M57 安全域休眠是什么流程 | 直接按共用资料说明通知、ready、资源准备、WFI 与恢复，引用 skill reference，不读取 SDK 源码 |
| M57 安全域单核与双核有什么区别、两个核如何被唤醒 | 区分 lock-step 与 split，说明 core1 先睡、core0 先醒、mailbox 唤醒 core1、常规路径由 core1 唤醒主域；给出 channel 25 和目标编码 4，不读取 SDK 源码 |
| 支持场景通过 PSCI 进入 ATF 后如何休眠和唤醒 | M57 Linux、M57 QNX、AX637R 均使用通用资料，不读取 SDK 源码；说明 OCM、DDR/CPU 低功耗、warm boot 和 OS 恢复入口，Linux cpu_resume 仅作 OS 示例 |
| M57 主域普通 CPU_SUSPEND 或 s2idle 是否也是这条路径 | 区分平台系统休眠、CPU_SUSPEND 的 level 2 RUN 与 s2idle，说明配置前提及 A55 次核上线与 R5F mailbox 的区别 |

副本变更测试只在用户指定的测试副本中进行。上表是待执行的行为验收标准，不代表已通过模型或板端测试。
