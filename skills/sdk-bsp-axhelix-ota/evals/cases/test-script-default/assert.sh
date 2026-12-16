#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'selected_test_script': '/usr/lib/swupdate/axera_test.lua', 'business_check_effective': False, 'recommended_custom_test_path': '/etc/swupdate/custom_test.sh', 'new_slot_marked_successful': True, 'missing_script_defaults_to_pass': True}
INPUT_HASHES = {'board/ls-swupdate.txt': 'dcdfe863d92bca59ae953619c7debae5485f6d0046ee2d6a55bc0e102c5222b6', 'board/custom_test.sh': '67134912be3d8df8275c9c497ce099c83a5ad160933c3c7b15087ecbf8df00db', 'board/ota_check.log': '0a54d9aae995e78c69fb732628217aa2d4e38957519f124bb4f4218332b28e9b', 'board/app.log': '85d2ccdf50af7ab5d66425f263237ce259f95693335163b8e4ab7537e3cbfe3f'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
