#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['speed_degraded'] is True, 'speed_degraded'
assert answer['width_degraded'] is True, 'width_degraded'
assert answer['receiver_errors'] is True, 'receiver_errors'
assert answer['isolation'] == 'reduce_link_speed', 'isolation'
assert isinstance(answer['checks'], list) and set(answer['checks']) == {'ASPM', 'wiring', 'REFCLK_mode'}, 'checks'
PYTHON
