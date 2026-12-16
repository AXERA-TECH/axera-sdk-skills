#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path

EXPECTED = {
    "environment": "M57 QNX + AUTOSAR", "same_autosar_config_as_linux": True,
    "wakeup_types": ["WAKEUP_TIMER", "WAKEUP_DEB_GPIO"],
    "timer_instance": "TMR32_4", "timer_channel": 0, "timeout_unit": "tick",
    "gpio_source_index": "PortConf_PortContainer_1_PORT_2_PIN_2", "gpio_trigger": "LOW",
    "runtime_init_api": "Wakeup_Source_Init", "qnx_os_specific_api_documented": True,
    "sleep_api": "AX_SYS_Sleep", "coordinator_service": "axera_pmu",
    "suspend_policy_edges": ["allow_suspend", "commit_suspend"],
    "build_force_sleep_macro": "SUPPORT_CPU_FORCE_SLEEP", "build_force_sleep_value": "TRUE",
    "autosar_force_sleep_macro": "SUPPORT_MAIN_CPU_FORCE_SLEEP", "autosar_force_sleep_value": "STD_ON",
    "cpu_request_checked_before_force": True, "force_cleared_on_wakeup": True,
    "force_cleared_on_sleep_fail": True, "cross_domain_timing_supported": False,
    "source_kind": "reference_sdk", "board_verified": False,
}
actual = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
actual["wakeup_types"] = sorted(actual["wakeup_types"])
EXPECTED["wakeup_types"] = sorted(EXPECTED["wakeup_types"])
differences = {key: {"expected": EXPECTED.get(key), "actual": actual.get(key)}
               for key in EXPECTED.keys() | actual.keys()
               if key not in EXPECTED or key not in actual or actual[key] != EXPECTED[key]}
assert json.dumps(actual, sort_keys=True) == json.dumps(EXPECTED, sort_keys=True), f"Contract mismatch: {differences!r}"
CHECK
