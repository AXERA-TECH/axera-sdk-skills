#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'layout_match': False, 'difference_kind': 'extra_on_board', 'mismatched_partition': 'data', 'remove_partition_check_allowed': False, 'hardcode_device_number_allowed': False, 'reflash_full_axp_required': False}
INPUT_HASHES = {'board/get_part.txt': '663151f974eb9f65710d7c0e625d8724c4f04474b099147ae6f4009ceca740a6', 'board/ota_env.txt': 'f88ca163ecff6d896126d92b96c45283010deba3c1d50ede42577dcfff24291f', 'board/dmesg.txt': 'eb3c9e2204d20396c6d47a86a81a121b72ae72a8b7cf92408479651d4c2fa81f', 'board/swupdate.log': '51fbd3c09e03c4327fc2ca7007c73d70488c32afdfac443d5e4e180a228f1afb'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
