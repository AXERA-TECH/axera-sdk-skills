#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path

EXPECTED = {
    "platforms": ["M57 Linux + AUTOSAR", "M57 QNX + AUTOSAR", "AX637R Linux + RT-Thread"],
    "entry": "PSCI SYSTEM_SUSPEND", "last_cpu_required": True,
    "execution_memory_before_ddr_sleep": "OCM", "early_resume_memory": "OCM",
    "firmware_resume_entry": "BL31 warm boot", "linux_resume_entry": "cpu_resume",
    "qnx_resume_symbol_known": False, "s2idle_uses_this_path": False,
    "cold_boot": False, "main_power_supply_cut_guaranteed": False, "board_verified": False,
}
actual = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
actual["platforms"] = sorted(actual["platforms"])
EXPECTED["platforms"] = sorted(EXPECTED["platforms"])
assert json.dumps(actual, sort_keys=True) == json.dumps(EXPECTED, sort_keys=True), f"Contract mismatch: {actual!r}"
CHECK
