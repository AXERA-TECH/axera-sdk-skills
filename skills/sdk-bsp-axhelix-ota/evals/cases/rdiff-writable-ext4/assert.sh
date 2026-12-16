#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'rdiff_allowed_for_writable_ext4': False, 'old_axp_alone_enables_rdiff': False, 'version_match_proves_baseline': False, 'rdiff_keeps_zlib_compression': False, 'recommended_rootfs_type': 'raw_fs'}
INPUT_HASHES = {'build/tools/ota/config/X6_emmc/sw-description-source': 'ce8d0f1d68cde402b87d718ea48cfab1213766e6cdd4692548d25c0efa0755ca', 'board/mounts.txt': '4ee0e16b7b9e84531d8ffbcbd3466ae51599b443b74b021fb40640d5f8f8c312'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
