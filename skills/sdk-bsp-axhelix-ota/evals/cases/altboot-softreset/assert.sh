#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'extra_reset_expected': True, 'ota_failed': False, 'erase_whole_boot0_allowed': False, 'booted_slot': 'B'}
INPUT_HASHES = {'board/serial.log': '2333234dabb64391dd76158aab503e6d6e987ba8d507fd31f2e1fb1f3b9c9a4b', 'board/boot-slot.txt': 'b507f4e3df00c5a25dd0acc86ffa710b9fe5370c664cfcbbfd608f11fcd8dd05', 'board/bcb-stage.txt': 'b531e2b62a3a5c3d815bb68d4b989e63ec2e6440e99bc30fd6d463c7b9e72e9d', 'board/abc.txt': 'b34358102907bed71e391bb7d4473a8e482222443e705f72bb064b82deeda1fa'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
