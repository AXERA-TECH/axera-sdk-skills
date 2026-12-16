#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['hdma_regression_proven'] is False, 'hdma_regression_proven'
assert answer['mtu_order'] == ['down_both', 'host_mtu', 'ep_mtu', 'up_both'], 'mtu_order'
assert answer['isolation_tool'] == 'pcie_tool', 'isolation_tool'
assert answer['isolation_subcommand'] == 'bandwidth', 'isolation_subcommand'
assert answer['isolation_mode'] == 'dma', 'isolation_mode'
axes = answer['baseline_axes']
assert isinstance(axes, list) and set(axes) == {
    'speed_width', 'mps_mrrs', 'host_vm', 'transfer_path', 'concurrency', 'batch_length',
}, 'baseline_axes'
PYTHON
