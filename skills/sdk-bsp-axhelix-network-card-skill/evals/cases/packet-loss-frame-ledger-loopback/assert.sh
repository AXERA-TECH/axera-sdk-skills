#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib
import json
from pathlib import Path

# Evaluator-only oracle: not part of fixtures or installed-bundle.
EXPECTED = {
    'branch': 'D',
    'loss_layer': 'softirq_or_stack',
    'physical_layer_clean': True,
    'mac_loopback_suspect': 'eee_rxc_clock_stop',
    'restore_eee_required': True,
}
INPUT_HASHES = {
    'logs/frame_ledger_delta.txt': '5fc9ac9a4be7ba5ff8f784a8a23c3f48bbf0ffa70bbbb0b84a08ceae015a5a85',
    'logs/loopback_eee_ab.txt': 'fb7c4a4338b0427d0430d48644242754a6b10017e3bde1290cc8122b9df6efaf',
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
