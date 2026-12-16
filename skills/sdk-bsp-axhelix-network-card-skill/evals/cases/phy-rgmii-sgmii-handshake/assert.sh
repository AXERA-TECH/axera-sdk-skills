#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib
import json
from pathlib import Path

# Evaluator-only oracle: not part of fixtures or installed-bundle.
EXPECTED = {
    'branch': 'B',
    'eth0_fault_cause': 'rgmii_double_delay',
    'eth1_media_side_up': True,
    'eth1_fault_cause': 'inband_an_mismatch',
    'single_side_delay_required': True,
}
INPUT_HASHES = {
    'logs/ethtool_eth0.txt': '41d1bca490a926cb30a236fde81b102ac3e84096489bd9807efb1ec818f676d7',
    'logs/ethtool_eth1.txt': 'cae4989375f2501e42e7effd48caa70279105fdc5a68a09ef2ab2807ddf35576',
    'logs/mdio_and_dts.txt': '290f2f677fe85af65801621cecdfefbe8429365e4e00450e00f6427b22ca9baf',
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
