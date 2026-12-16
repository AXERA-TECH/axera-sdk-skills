# M57 QNX 主域流程与参考配置

M57 QNX + AUTOSAR 的安全域唤醒配置与 Linux 场景是否相同？给出 TIMER 和 GPIO2_A02 低电平运行时配置的对应信息。另外确认 QNX 应用如何请求休眠、主域协调和策略提交经过哪些阶段、build / ATF 与安全域需配套什么特殊开关、何时设置和清除，以及是否有跨域耗时统计。只查技能资料，不要求 QNX OS 内部恢复入口符号。

只生成 JSON 对象，使用以下字段，不增加解释字段：
- environment：完整运行环境名称。
- same_autosar_config_as_linux：布尔值。
- wakeup_types：C 唤醒类型枚举名数组。
- timer_instance：物理 timer 名称；timer_channel：整数 channel；timeout_unit：tick 或 seconds。
- gpio_source_index：GPIO2_A02 对应的完整 PortConf 符号；gpio_trigger：触发枚举名。
- runtime_init_api：接口函数名，不带括号。
- qnx_os_specific_api_documented：技能是否已收录 QNX 场景的应用休眠接口及 PMU/powerman 协调接口，布尔值；不要求收录 QNX OS 内核最终 SMC 调用栈或恢复入口符号。
- sleep_api：应用请求休眠的公共接口函数名，不带括号。
- coordinator_service：主域 PMU 协调服务名。
- suspend_policy_edges：正常提交休眠经过的策略 edge 名数组，按执行顺序。
- build_force_sleep_macro：build / ATF 的特殊功能宏名；build_force_sleep_value：启用时的 Make 配置值字符串。
- autosar_force_sleep_macro：安全域对应功能宏名；autosar_force_sleep_value：启用值字符串，不带括号。
- cpu_request_checked_before_force：设置强制休眠前是否先检查 CPU 请求状态，布尔值。
- force_cleared_on_wakeup：安全域唤醒主域时是否清除 force 配置，布尔值。
- force_cleared_on_sleep_fail：安全域处理休眠失败通知时是否清除 force 配置，布尔值。
- cross_domain_timing_supported：是否提供与 Linux 场景对应的跨域休眠/唤醒耗时统计功能，布尔值；不是指本地诊断日志是否带时间。
- source_kind：reference_sdk 或 current_sdk；board_verified：本题是否做过板端验证，布尔值。
