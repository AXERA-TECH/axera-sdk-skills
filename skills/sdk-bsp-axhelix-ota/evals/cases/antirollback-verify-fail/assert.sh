#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'min_version_raised_before_verification': True, 'raising_component': 'S32antirollback', 'old_slot_bootable': False, 'spl_tries_will_recover': False, 'eraseall_allowed': False, 'minimum_recovery_axp_version': '1.1.0', 'move_s32_after_ota_check_recommended': False}
INPUT_HASHES = {'board/serial.log': 'eda956885bd3e78a81f6af7e6d377ae17bd071d4506d45ed369ed34734960571'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
