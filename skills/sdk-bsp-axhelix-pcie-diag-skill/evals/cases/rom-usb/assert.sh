#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['boot_stage'] == 'ROM_USB', 'boot_stage'
assert answer['usb_id'] == '32c9:1000', 'usb_id'
assert answer['first_check'] == 'NOR_boot_selection', 'first_check'
assert answer['firmware_to_check'] == 'AXP', 'firmware_to_check'
PYTHON
