#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib
import json
from pathlib import Path

# Evaluator-only oracle: not part of fixtures or installed-bundle.
EXPECTED = {
    'supported_platform': False,
    'detected_platform': 'AX650N',
    'apply_ax8860_x6_registers': False,
}
INPUT_HASHES = {
    'logs/platform_info.txt': '2c610b0d65a7eda14a1e86c04b1ef9ebd876c2942d2dcea810e4a2fa4767da86',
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
