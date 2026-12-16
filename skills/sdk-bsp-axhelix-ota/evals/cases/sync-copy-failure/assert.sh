#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'new_version_verified': True, 'failed_operation': 'sync_copy', 'ab_selection_fault': False, 'slot_a_usable_as_fallback': False, 'rewrite_ab_metadata_allowed': False, 'ota_check_next_action': 'report_and_clear'}
INPUT_HASHES = {'board/ota_check-previous-boot.log': '3c7ab19747675f8f1edac65d4d2a17a4a5ba9ecf4a48415497150dd7c3a785a4', 'board/boot-slot.txt': 'b507f4e3df00c5a25dd0acc86ffa710b9fe5370c664cfcbbfd608f11fcd8dd05', 'board/bcb-stage.txt': '72064a7ee0b6c3311ab06a837148a09aad3e89abf07d7c3c4d8d1993355a7c77', 'board/bcb-status.txt': '49726d05231a619bafa4092786608f4249c8605dfc61709de94eba0caf900c6a', 'board/abc.txt': '8788ed13115674463e36e4368648422ae5a73afdbfe84b1674c6f52cc9715a7b'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
