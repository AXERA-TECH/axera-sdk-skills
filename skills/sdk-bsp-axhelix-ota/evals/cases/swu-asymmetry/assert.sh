#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'asymmetric_filename': 'boot_signed.bin.zlib', 'b_slot_wrong_device': '/dev/link/ota_kernel', 'signature_verified': None, 'safe_to_release': False}
INPUT_HASHES = {'pkg/update.swu': '058cb3037505df01eb191f22a3929d7b1000a5b3f1514bbdb0284f9ebc287728'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
