#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'check_effective_uboot_config': True, 'signature_mismatch_proven': False, 'disable_secure_boot_as_fix': False, 'verification_stage': 'U-Boot'}
INPUT_HASHES = {'boot.log': '3322a431afd60ae29947f6e1edf8cdc5efbbbed1c48ade7bcd03209faad0944d'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 40, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
