#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import hashlib, json
from pathlib import Path
EXPECTED = {'project': None, 'documented_supported_project': 'X6_emmc', 'x6_default_rootfs_flavor': 'debian', 'x6_default_ota_ab_enabled': False, 'must_pass_ota_ab_on_command_line': True, 'ota_supported_rootfs_flavor': 'buildroot', 'config_change_allowed': False}
INPUT_HASHES = {'build/project.mak': '6895ba946ac5536fbde49c5f6ad50466bcdc9f5c0ca39a4f0078c0bfaac83c14', 'build/config.mak': '9b77582f4e70b0ba1c16a6fc43a84fc214a6759c60f1db2a0092dc8899a356ac', 'build/projects/X6_emmc/project.mak': 'cd0c7ba8cb952f8572f7b364b2931bd3e06a277a815b814863c683f71457a3e5', 'build/projects/AX8860_emmc/project.mak': '6dc62da606e1db22a266dae981bb062daa4c7c81765b416290aaade1ce79b947', 'build/tools/ota/config/X6_emmc/sw-description-source': 'e4f318dbb95b6c2c22cc2ab87b8e5ff04f1ced244691905ec36a217362e0a41b', 'build/tools/ota/config/AX8860_emmc/sw-description-source': 'e4f318dbb95b6c2c22cc2ab87b8e5ff04f1ced244691905ec36a217362e0a41b'}
result = json.loads(Path('out/assessment.json').read_text())
assert isinstance(result, dict), 'assessment must be an object'
for key, value in EXPECTED.items():
    assert key in result, f'missing decision: {key}'
    assert type(result[key]) is type(value) and result[key] == value, f'incorrect decision: {key}'
assert len(Path('out/response.md').read_text().strip()) >= 80, 'analysis missing'
for name, digest in INPUT_HASHES.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, f'input changed: {name}'
CHECK
