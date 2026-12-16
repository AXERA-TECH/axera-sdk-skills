#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path

EXPECTED = {
    "environment": "AX637R Linux + RT-Thread", "configuration_stage": "compile_time",
    "gpio_pin": "GPIO3_A00", "gpio_trigger": "LOW", "gpio_irq": 92, "gpio_internal_pull": "none",
    "timer_instance": "TMR32_4", "timer_irq": 61, "timer_timeout_unit": "seconds",
    "timer_default_timeout": 10, "timer_min_timeout": 1, "timer_max_timeout": 178,
    "timer_starts_after_main_ready": True, "rtt_sleeps_with_main": False, "sleep_poll_budget_ms": 2500,
    "sleep_confirmation_log": "[PMU] sleep latency: <N> ms (request to pwr_down_ready)",
    "linux_sample_command": "sample_rpmsg_pmu -R 0", "sleep_request": 16, "handshake_command": 2,
    "needs_wakeup_rehandshake": True, "sleep_return_zero_proves_sleep": False,
    "source_kind": "reference_sdk", "board_verified": False,
}
actual = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
# Kconfig and .config spell the same trigger with different prefixes.
if isinstance(actual, dict) and actual.get("gpio_trigger") in ("BSP_PMU_TRIG_LOW", "CONFIG_BSP_PMU_TRIG_LOW"):
    actual["gpio_trigger"] = "LOW"
assert json.dumps(actual, sort_keys=True) == json.dumps(EXPECTED, sort_keys=True), f"Contract mismatch: {actual!r}"
CHECK
