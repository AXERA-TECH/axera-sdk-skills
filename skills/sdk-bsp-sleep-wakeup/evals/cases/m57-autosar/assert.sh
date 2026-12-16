#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path

# Evaluator-only contract; never included in fixtures or the installed skill.
EXPECTED = {
    "environment": "M57 Linux + AUTOSAR",
    "wakeup_types": ["WAKEUP_TIMER", "WAKEUP_DEB_GPIO"],
    "timer_instance": "TMR32_4", "timer_channel": 0, "gpt_logical_id": 0,
    "timeout_unit": "tick", "reference_clock_hz": 24000000,
    "gpio_pins": ["PORT_2_PIN_2", "PORT_2_PIN_3", "PORT_2_PIN_4", "PORT_2_PIN_5",
                  "PORT_2_PIN_6", "PORT_2_PIN_7", "PORT_2_PIN_31", "PORT_3_PIN_0"],
    "gpio_source_index": "PortConf_PortContainer_1_PORT_2_PIN_2", "gpio_trigger": "LOW",
    "runtime_init_api": "Wakeup_Source_Init", "irq_init_required": True,
    "source_kind": "reference_sdk", "board_verified": False,
}
actual = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
for key in ("wakeup_types", "gpio_pins"):
    actual[key] = sorted(actual[key])
    EXPECTED[key] = sorted(EXPECTED[key])
assert json.dumps(actual, sort_keys=True) == json.dumps(EXPECTED, sort_keys=True), f"Contract mismatch: {actual!r}"
CHECK
