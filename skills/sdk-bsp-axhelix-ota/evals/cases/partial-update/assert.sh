#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'target_slot': 'B', 'other_partitions_from_new_build': False, 'target_slot_marked_unbootable_during_install': True, 'missing_partitions_in_target_slot': 7, 'partial_package_recommended': False}
INPUT_HASHES = {'pkg/ota_env.txt': 'f88ca163ecff6d896126d92b96c45283010deba3c1d50ede42577dcfff24291f', 'build/tools/ota/config/X6_emmc/sw-description-draft': 'e6a6398e35ae9fd4f880117204b10f05392cb3d77e26db5fa2150ea798c4a266', 'board/boot-slot.txt': 'd6c494453a49adfe9641f65528764823d93145f7646c3aa82271657aae65a38b', 'board/abc.txt': '61148c9777574bd779734c782fb51b3307a545c3f848a7256ba9494f9fd0fd39'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
