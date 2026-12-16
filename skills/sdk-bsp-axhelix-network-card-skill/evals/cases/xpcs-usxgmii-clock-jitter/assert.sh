#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib
import json
from pathlib import Path

# Evaluator-only oracle: not part of fixtures or installed-bundle.
EXPECTED = {
    'branch': 'C',
    'case1_clock_issue': 'frequency_offset_ppm',
    'case2_clock_issue': 'clock_jitter_or_si',
    'case2_cable_excluded': True,
    'clear_on_read_requires_double_read': True,
    'host_tx_blind_spot_checked': True,
}
INPUT_HASHES = {
    'logs/case1_mtu9000.txt': 'e1e09005c53c531cc9d40713e610f86222d822f6b2751d2d04171ad2f9eec53d',
    'logs/case2_pll_jitter.txt': 'cbcd0ace3fa01b35cad5d7b785ed0586a25b44d9562d385779fc74b926c90330',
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
