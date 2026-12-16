#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'interrupted': True, 'untrusted_slot': 'B', 'slot_to_keep': 'A', 'clear_bcb_before_analysis_allowed': False, 'next_state_written_by_ota_check': 3, 'recovery_copy_direction': 'A_to_B'}
INPUT_HASHES = {'board/serial-before-loss.log': 'c44ded8f05b09e79d2cee7b8e34e147800a19cfdef4d73d5d672c69d4683aea6', 'board/boot-slot.txt': 'd6c494453a49adfe9641f65528764823d93145f7646c3aa82271657aae65a38b', 'board/bcb-stage.txt': '72064a7ee0b6c3311ab06a837148a09aad3e89abf07d7c3c4d8d1993355a7c77', 'board/bcb-status.txt': 'e205fdb38882551f6761e75ea76f7e216455c3297b51f3556f3b9882d081f583', 'board/abc.txt': 'b2925f72c689c8d3f1731dc2e47a8bc434cdb961b1e8dec9485a8c19eaadc39b'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
