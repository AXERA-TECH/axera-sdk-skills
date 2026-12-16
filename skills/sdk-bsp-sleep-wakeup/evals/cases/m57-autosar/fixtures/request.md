# M57 Linux 主域参考唤醒配置

M57 Linux + AUTOSAR 支持哪些具体唤醒源？GPIO2_A02 低电平的运行时配置对应什么字段和接口？不需要实际 SDK 或板端操作。

只生成 JSON 对象，使用以下字段，不增加解释字段：
- environment：完整运行环境名称。
- wakeup_types：C 唤醒类型枚举名数组。
- timer_instance：物理 timer 名称；timer_channel：整数硬件 channel；gpt_logical_id：整数逻辑 ID。
- timeout_unit：tick 或 seconds；reference_clock_hz：参考时钟整数 Hz。
- gpio_pins：全部候选引脚的 PORT_x_PIN_y 名称数组，顺序不限。
- gpio_source_index：GPIO2_A02 使用的完整 PortConf 符号；gpio_trigger：触发枚举名。
- runtime_init_api：接口函数名，不带括号；irq_init_required：是否还需要对应中断初始化，布尔值。
- source_kind：reference_sdk 或 current_sdk；board_verified：本题是否做过板端验证，布尔值。
