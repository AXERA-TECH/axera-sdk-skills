#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'bump_before_first_boot_verification_allowed': False, 'old_slot_usable_after_bump': False, 'blocking_component': 'S32antirollback', 'ota_check_ran_on_this_boot': False, 'bcb_state_at_halt': 1}
INPUT_HASHES = {'board/serial.log': 'd5a17b784d0c953f98d71f56d753f50dfd826fed87cff3739cfbc90035a9c248', 'board/bcb-before-reboot.txt': '92dc5bbb824c121325275bcc4f6898a6d418b91ad37b34ba5cb75645ff8e33b6', 'board/boot-slot-before-reboot.txt': 'd6c494453a49adfe9641f65528764823d93145f7646c3aa82271657aae65a38b'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
