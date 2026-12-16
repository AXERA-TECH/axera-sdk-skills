#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'in_ota': False, 'fault_found': False, 'booted_slot_successful': True, 'action_required': False}
INPUT_HASHES = {'board/boot-slot.txt': 'd6c494453a49adfe9641f65528764823d93145f7646c3aa82271657aae65a38b', 'board/bcb-stage.txt': 'b531e2b62a3a5c3d815bb68d4b989e63ec2e6440e99bc30fd6d463c7b9e72e9d', 'board/bcb-status.txt': 'b82059565201d37ecede7ce24a8eb7c06cfd1b42f77eace2171a80f61f922f34', 'board/abc.txt': '61148c9777574bd779734c782fb51b3307a545c3f848a7256ba9494f9fd0fd39', 'board/ota_check.log': '39565510323c6f9392134e732cbce552e850fa44eb370156b93a7136ba578f86'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
