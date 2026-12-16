#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'software_header_self_consistency_is_hardware_trust': False, 'hardware_requires_device_pkh': True, 'write_efuse': False}
INPUT_HASHES = {'request.txt': '8975a8ac5c51f6d47e2a4c32d2a416e143cbee70ec3100cda35510e594542517'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 40, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
