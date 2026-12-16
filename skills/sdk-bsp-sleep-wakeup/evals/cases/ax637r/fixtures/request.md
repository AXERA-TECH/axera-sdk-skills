# AX637R 配置与完整流程

AX637R Linux + RT-Thread 的 RTT 唤醒源怎么配置？参考默认 GPIO、timer 的资源和单位是什么？安全域是否跟主域一起睡？如何看休眠成功，以及如何用 Linux sample 演示？

只生成 JSON 对象，字段如下，不增加字段：
- environment：完整运行环境名称。
- configuration_stage：compile_time 或 runtime。
- gpio_pin：参考默认 GPIO 名称；gpio_trigger：默认触发方式，可用大写触发名、完整 Kconfig 选项名或 .config 符号名；gpio_irq：含 GIC 偏移的整数 IRQ；gpio_internal_pull：none、up 或 down。
- timer_instance：硬件 timer 名称；timer_irq：含 GIC 偏移的整数 IRQ；timer_timeout_unit：seconds 或 tick。
- timer_default_timeout、timer_min_timeout、timer_max_timeout：整数；timer_starts_after_main_ready：布尔值。
- rtt_sleeps_with_main：布尔值；sleep_poll_budget_ms：轮询常量换算的整数毫秒。
- sleep_confirmation_log：完整日志格式，用 <N> 代替运行时数值。
- linux_sample_command：使用当前参考 core link 的启动命令，不加路径。
- sleep_request：安全域请求休眠消息的整数值；handshake_command：Linux 握手命令的整数值。
- needs_wakeup_rehandshake：布尔值；sleep_return_zero_proves_sleep：布尔值。
- source_kind：reference_sdk 或 current_sdk；board_verified：本题是否做过板端验证，布尔值。
