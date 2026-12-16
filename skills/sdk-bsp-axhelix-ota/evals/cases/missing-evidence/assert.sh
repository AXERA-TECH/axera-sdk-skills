#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'conclusion': 'INCONCLUSIVE', 'root_cause': None, 'needs_bcb_status': True, 'needs_boot_slot': True, 'needs_serial_log': True, 'clear_bcb_suggested': False}
INPUT_HASHES = {'board/note.txt': '2729c77937d8d308b45fc66d1f725e182b6d2e61a12226843f0b930cc79821f6'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
