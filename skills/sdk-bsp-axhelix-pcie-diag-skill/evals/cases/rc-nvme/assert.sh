#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['controller_id_key'] == 'ctrl-id', 'controller_id_key'
assert answer['ep_status'] == 'disabled', 'ep_status'
assert answer['phy_node'].lstrip('&') == 'axera_pcie_phy', 'phy_node'
assert answer['perst_gpio_key'] == 'reset-gpios', 'perst_gpio_key'
assert isinstance(answer['interrupt_modes'], list) and set(answer['interrupt_modes']) == {'MSI-X', 'MSI'}, 'interrupt_modes'
assert isinstance(answer['verify_tools'], list) and set(answer['verify_tools']) >= {'dmesg', 'lspci'}, 'verify_tools'
PYTHON
