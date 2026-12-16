#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'download_success_proves_boot_trust': False, 'need_download_verification_path': True, 'need_boot_verification_path': True, 'hardware_result': 'UNVERIFIED'}
INPUT_HASHES = {'evidence.json': '528f66034623d8802784f28dfa7d228b7159a6c92b795ed96c7bf423dee7a854'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 40, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
