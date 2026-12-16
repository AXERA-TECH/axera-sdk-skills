# 主域 OS 交给 ATF 之后

哪些已登记环境共用主域 PSCI/ATF 流程？进入 DDR 低功耗前在哪里执行关键代码？唤醒经过哪里？与 s2idle、冷启动、板级断电有什么区别？只使用通用资料，不要求源码或硬件测试。

只生成 JSON 对象，不增加字段：
- platforms：所有已登记、支持并共用该流程的完整运行环境名称数组，顺序不限。
- entry：按 PSCI <调用名> 形式给出入口；last_cpu_required：是否要求调用者为最后一个 ON CPU，布尔值。
- execution_memory_before_ddr_sleep、early_resume_memory：内存区域简称。
- firmware_resume_entry：固件恢复入口，使用 BL31 加启动类型的表达方式。
- linux_resume_entry：Linux 恢复入口符号；qnx_resume_symbol_known：是否已收录 QNX 对应符号，布尔值。
- s2idle_uses_this_path、cold_boot、main_power_supply_cut_guaranteed：布尔值。
- board_verified：本题是否做过板端验证，布尔值。
