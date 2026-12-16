---
name: sdk-bsp-sys-diag-skill
description: >-
  Diagnose Axera SDK/BSP SYS/CMM/Pool faults from symptoms, logs and API call
  sequences: crashes or hangs during exit, invalid frees or handles, allocation
  failures, pool exhaustion and stream buffer pressure. Supports AX615, AX8860
  and X6 (AXHELIX SDK V0.9.0, public-header based) with platform-specific evidence; other AX SDK versions require checking
  their APIs and logging configuration. Use for SDK fault reports or Jira issues,
  not unrelated application logic or build failures.
---

# AX SDK/BSP SYS 故障诊断

用现象、日志、proc 快照和调用序列收敛根因，区分故障事实、代码违规和机制推断。每轮只问当前最关键的问题；已有资料先读取，缺证据时给最小采集步骤。

## 1. 接单与平台识别

记录芯片、SDK 版本、项目（haps/nor/emmc/fast 等）、内核/rootfs、触发阶段和实际数据流。先读 [平台兼容表](references/platform-compatibility.md)。当前 AX8860 SDK 无 VIN/ISP 实现，不能因模块枚举或 Pool 表中出现 VIN 就启用 VIN 诊断。X6 先按兼容表核实节点和日志签名，扫描结果仅是待验证线索。

有 Jira 链接且工具可用时按 [工单取证](references/mcp-auto-fetch.md) 读取相关材料；否则使用用户提供的日志与描述。

## 2. 分诊与采集

读 [现象分诊](references/symptoms-triage.md)。有日志先执行 `sh scripts/scan_cmm_log.sh <logfile>`，按 [关键字判读](references/log-keywords.md) 解读；多类异常可以并存。

缺日志时按 [日志采集](references/log-capture-guide.md) 确认实际配置和服务，采集 SDK、原生内核、串口及应用日志。复现前后保留 CMM/Pool 快照和时间戳。没有错误关键字不等于排除内存问题。

- 错误释放/失效句柄线索：进入步骤 3。
- 分配失败、FreeCnt=0、缓冲满：读 [内存与缓冲定界](references/nomem-diagnosis.md)，无需强行走 owner 反查。
- 仅低帧率/业务异常且缺少内存证据：说明当前证据不支持 CMM 根因，转实际模块排查。

## 3. 生命周期与配对审查

读 [proc 与 API](references/proc-and-apis.md)，以 phyaddr/BlockId 关联快照，节点及字段先按目标版本核实。token 是命名线索，须结合申请者、调用链及时间；地址可复用，事后快照不能证明历史 owner。`AX_SYS_MemGetBlockInfoByPhy` 不返回 owner，也不是全局 Pool 查询接口。

读 [所有权规则](references/cmm-ownership-rules.md)，按用户已明确的资源关系判断配对错误；资源关系未明确时先核对参数来源。核对同一资源的分配/释放、映射/解映射、取帧/归还；跨线程交接需确认所有权转移和同步。历史参考见 [615 退出挂死案例](references/case-exit-hang-cpu1.md)。

## 4. 收敛与报告

按 [证据分级](references/root-cause-decision-tree.md) 和 [修复建议](references/fix-and-prevention.md) 输出：结论及强/中/弱证据、带来源的证据链、最小修复、预防和仍需确认的点。用户已明确的同一资源关系作为已知事实，不再要求确认该关系；补证聚焦尚未证实的崩溃因果和时序。明确区分“调用错误已证实”和“该错误导致硬挂的具体机制尚属推断”。更改后不复现是回归证据，不自动证明 ABA 时序。

交付前核对四项：**已知事实、结论边界、修复动作、必要补证**。证据已足够的部分直接回答；不足的部分给对应的最小下一步，不必每份报告重复完整采集教程。报告若建议补采或保存 SDK 日志，在该建议旁给出可执行入口：如先用 `command -v logmesg` 确认工具，再用 `logmesg` 采集；文件日志按 `logserviced` 实际参数或 `/etc/logservice.conf` 定位目录。已有部分日志、需要补齐同期日志时也适用。依赖临时日志时先导出再重启；pstore 保留配置前提。具体步骤见 [日志采集](references/log-capture-guide.md)。

重复释放场景若讨论 ABA，用一句话说明“首次释放后地址被别人复用，旧调用者再次释放可能误伤新 owner”，并区分可能机制与已捕获时序；不要求无关场景展开此背景。

目前覆盖错误释放、CMM 分配失败、Pool 压力/引用积压和 VENC 缓冲满。独立 link/绑定故障及所有平台的泄漏机制尚未穷尽，按实际代码继续取证。
