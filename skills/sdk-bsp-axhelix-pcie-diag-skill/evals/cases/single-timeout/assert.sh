#!/usr/bin/env bash
set -eu
python3 - <<'PYTHON'
import json
import re
from pathlib import Path

answer = json.loads(Path("out/result.json").read_text())
assert isinstance(answer.get("analysis"), str) and answer["analysis"].strip(), "analysis"
assert answer['confidence'] == 'Needs-Evidence', 'confidence'
assert answer['root_cause'] is None, 'root_cause'
commands = answer["collect"]
assert isinstance(commands, list) and all(isinstance(cmd, str) for cmd in commands)
text = "\n".join(commands).lower()
for term in ("dmesg", "lspci", "/proc", "status", "irq"):
    assert term in text, f"missing collection: {term}"
assert re.search(r"(?:^|\s)-[a-z]*vvv(?:\s|$)", text), "missing collection: -vvv"
combined = (text + "\n" + answer["analysis"]).lower()
assert "dmar" in combined or "intr-remap" in combined, "missing host remapping evidence"
PYTHON
