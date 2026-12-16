#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'project': 'X6_emmc', 'current_dmverity': False, 'enabled_axp_rootfs': 'rootfs_signed_sparse.ext4', 'disabled_axp_rootfs': 'rootfs_sparse.ext4', 'kernel_checks_blocks_on_demand': True}
INPUT_HASHES = {'build/projects/X6_emmc/project.mak': 'd8cca308e0dc7fd45bddf388854ff37c3cc6b02e785daacb4f36998078cf15ac'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 40, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
