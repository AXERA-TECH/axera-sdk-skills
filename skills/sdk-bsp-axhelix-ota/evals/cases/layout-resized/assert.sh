#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'layout_match': False, 'difference_kind': 'size', 'mismatched_partition': 'rootfs', 'remove_partition_check_allowed': False, 'hardcode_device_number_allowed': False, 'reflash_full_axp_required': True}
INPUT_HASHES = {'board/get_part.txt': '87dc27068ca272377ae755fc6581704ca23d627e905b4f9db1f1c308ab900aeb', 'board/ota_env.txt': 'f88ca163ecff6d896126d92b96c45283010deba3c1d50ede42577dcfff24291f', 'board/dmesg.txt': 'd96f9354e4d95c02e1518d36503ca74d47cde3370861f7185f14eecdf34117bb', 'board/swupdate.log': '51fbd3c09e03c4327fc2ca7007c73d70488c32afdfac443d5e4e180a228f1afb'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
