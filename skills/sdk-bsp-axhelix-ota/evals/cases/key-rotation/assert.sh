#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'disable_signature_check_allowed': False, 'board_public_key_path': '/usr/lib/swupdate/public.pem', 'pub_key_input_format': 'PKCS1', 'rerunning_swu_updates_board_key': False, 'old_key_device_accepts_new_key_package': False, 'rebuild_rootfs_and_axp_required': True}
INPUT_HASHES = {'board/swupdate.log': '23bed86e776b4719f81fcf2b94a61890c197101ee567d33053fd1db272478fbf', 'build/projects/common.mak': 'd78c1ad2964b13eccd1931e2e5aa058b8abe4b0898c7b756c680a9e54254fab7'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
