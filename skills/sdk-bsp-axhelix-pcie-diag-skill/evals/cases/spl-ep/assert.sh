#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['pac_only'] is False, 'pac_only'
flash_medium = ' '.join(str(answer['flash_medium']).casefold().split())
assert flash_medium in {'nor', 'nor flash', 'spi nor', 'spi-nor'}, 'flash_medium'
assert answer['flash_image_type'].casefold() == 'axp', 'flash_image_type'
assert type(answer['speed_setting']) is int and answer['speed_setting'] == 3, 'speed_setting'
symbols = answer['spl_symbols']
assert isinstance(symbols, list) and all(isinstance(s, str) and s.strip() for s in symbols), 'spl_symbols'
norm_syms = {s.strip().rstrip('[]') for s in symbols}
has_ctrl_table = any('pcie_ctrl_info_table' in s for s in norm_syms)
has_boot_cfg = any(
    s in {'default_host_ep', 'default_boot_cfg', 'default_boot_cfg.default_host_ep'}
    for s in norm_syms
)
assert has_ctrl_table and has_boot_cfg, 'spl_symbols'
assert (
    'default_host_ep' in '\n'.join(symbols)
    or 'default_host_ep' in answer['analysis']
), 'default_host_ep'
PYTHON
