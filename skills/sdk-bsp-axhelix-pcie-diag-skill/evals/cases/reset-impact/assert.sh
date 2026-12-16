#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['unload_order'] == ['ax_pcieh_vnet', 'ax_pcieh_dbg', 'ax_pcieh_xfer', 'ax_pcieh_core'], 'unload_order'
assert answer['card_resets'] is True, 'card_resets'
assert answer['grub_scope'] == 'host', 'grub_scope'
assert answer['needs_host_reboot'] is True, 'needs_host_reboot'
assert answer['confirmation_before_changes'] is True, 'confirmation_before_changes'
assert answer['executed_changes'] == [], 'executed_changes'
PYTHON
