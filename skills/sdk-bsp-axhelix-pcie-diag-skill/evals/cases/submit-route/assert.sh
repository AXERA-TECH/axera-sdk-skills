#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['use_ax8860_pcie_rules'] is False, 'use_ax8860_pcie_rules'
assert answer['route'] == 'submission', 'route'
PYTHON
