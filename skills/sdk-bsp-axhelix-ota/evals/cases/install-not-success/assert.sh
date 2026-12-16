#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'upgrade_complete': False, 'state': 1, 'target_slot': 'B', 'target_slot_successful': False, 'reboot_required': True, 'enable_resume_means_download_resume': False}
INPUT_HASHES = {'board/ota_update.log': '99e6146493ce75d9979455d2d362e75a0379e77484b879255bf513e2fab2b22c', 'board/boot-slot.txt': 'd6c494453a49adfe9641f65528764823d93145f7646c3aa82271657aae65a38b', 'board/bcb-stage.txt': '72064a7ee0b6c3311ab06a837148a09aad3e89abf07d7c3c4d8d1993355a7c77', 'board/bcb-status.txt': '300b9d6c15fc70c514df19033ed45b32161c428633cb383484361ebc29e07594', 'board/abc.txt': '082cdef22726ef3b673ca8843e5dd290e445b9cacd19cfeb3561a8c65a5989ed'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
