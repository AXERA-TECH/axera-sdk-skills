# Skill Card: sdk-bsp-security

| Field | Value |
| --- | --- |
| name | sdk-bsp-security |
| owner | Axera BSP Team |
| kind | reference + configuration + diagnosis |
| riskLevel | high；eFuse/RPMB key 或永久 gate 操作时 critical |
| platforms | M57 MCAL SDK；AX637 已核对主题见 platforms/ax637.md；其他范围需源码核验 |
| sources | `reference/m57/_index.md` 登记的随包 SDK FAQ 与源码基线 |
| reviewCycle | SDK、firmware、Crypto API、metadata、eFuse map 或芯片 revision 变更时 |

## Use case

解释、配置、验证和诊断 BSP 安全能力，覆盖 API 算法差异与硬件加速边界。启动链子任务由 `sdk-bsp-secure-boot` 处理。

## Known risks

eFuse、RPMB key、永久 gate 可能不可逆；跨域占用、asset 生命周期、metadata 越界可能破坏安全状态。包内事实是注明版本的 M57/AX637 快照，需复核当前源码。算法声明不等于已接入，验收场景不等于硬件通过。

## Evaluation

`evals/m57/tasks.yaml` 提供只读咨询与变更规划验收场景。已将用户确认的三轮 eFuse 问答（容量与规划、跨域接口、sample/cmd），以及 Secure Debug 的控制范围、USB 永久关闭与下载、量产维护授权、即时生效和 sec 位权限反馈纳入参考文档和验收场景，并纳入 Firewall 默认配置、重叠并集、region 容量、非法访问中断、DDR 动态配置、Master/Slave 与 GPIO 安全属性反馈；该确认来自交互反馈，不代表独立模型评测或硬件验证。

`evals/suite.yaml` 登记首批 6 个离线模型回归场景。它们使用随包知识、独立 JSON 事实断言与来源检查，测试安装包不包含 evals；与完整 SDK/硬件验证分开记录。
