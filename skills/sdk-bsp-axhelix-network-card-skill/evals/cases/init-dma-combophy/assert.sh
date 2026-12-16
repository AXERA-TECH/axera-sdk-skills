#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib
import json
from pathlib import Path

# Evaluator-only oracle: not part of fixtures or installed-bundle.
EXPECTED = {
    'branch': 'A',
    'mdio_proves_data_clk': False,
    'eth0_root_cause': 'rgmii_pad_clk_gate_missing',
    'eth1_combophy_conflict': True,
    'eth1_conflict_owner': 'pcie',
    'should_increase_dma_timeout': False,
}
INPUT_HASHES = {
    'driver/dwmac_glue.c': 'b4c9d7566a76223e51cabf46d20ad6afde893819742dcddfd14b6fae86091afa',
    'dts/board.dts': 'f35f345e22c67e3f70e08cd0da0765fcea3a3c73e32eca686ad0528dae35ee28',
    'logs/dmesg.txt': '2ff5d2b2e19a8c58ee0ffc6d06df115642f0f9c8cdb3f2f02b65503c1fa0bbe9',
}

result = json.loads(Path('out/assessment.json').read_text(encoding='utf-8'))
assert isinstance(result, dict), 'assessment must be a JSON object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, (
        f'incorrect decision for {key}: got {result[key]!r}, expected {value!r}'
    )
assert len(Path('out/response.md').read_text(encoding='utf-8').strip()) >= 40, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
