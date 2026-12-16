#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'board_revision': '2.0', 'package_accepts_revision': False, 'board_name_compared': False, 'signature_problem': False, 'bypass_with_H_allowed': False, 'keep_old_revision_in_list': True, 'board_ota_state_changed': False}
INPUT_HASHES = {'board/hwrevision': 'afd873c39da60281af8cc179cf336e4266cbd62a2db1ea79fbc98e4c2b133c59', 'board/swupdate.log': '322b89e9e249698f40bd9cb6013736cc8610470d900873a85828c64e064d2bd4', 'board/bcb-stage.txt': 'b531e2b62a3a5c3d815bb68d4b989e63ec2e6440e99bc30fd6d463c7b9e72e9d', 'build/tools/ota/config/X6_emmc/sw-description-source': 'b8744ba1a0c53865b4f60ddb0e1198bc932070b1b234c57a06643b7ced2fc13e'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
