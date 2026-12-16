#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert type(answer['status_generation']) is int and answer['status_generation'] == 2, 'status_generation'
assert type(answer['lifecycle_generation']) is int and answer['lifecycle_generation'] == 3, 'lifecycle_generation'
assert answer['merge_counters'] is False, 'merge_counters'
assert answer['finding_id'] == 'GATE2-GEN-MISMATCH-card0/dev0', 'finding_id'
PYTHON
