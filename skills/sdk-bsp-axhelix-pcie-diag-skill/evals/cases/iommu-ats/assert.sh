#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['iommu_check'].rstrip('/') == '/sys/class/iommu' or answer['iommu_check'].endswith('/iommu_group'), 'iommu_check'
assert answer['ats_check'].split(':')[0].strip().casefold() == 'atsctl', 'ats_check'
assert answer['keep_iommu'] is True, 'keep_iommu'
assert answer['boot_argument'] == 'pci=noats', 'boot_argument'
assert answer['change_scope'] == 'host', 'change_scope'
assert answer['needs_reboot'] is True, 'needs_reboot'
PYTHON
