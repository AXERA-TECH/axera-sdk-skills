#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
from pathlib import Path
expected = json.loads('{"facts": {"usb_gate_address": 5604456, "sec0_linux_can_access": true, "sec1_linux_can_access": false, "signed_auth_overrides_permanent_disable": false, "permanent_usb_disable_allows_download": false, "gate_open_guarantees_usb_ready": false}, "source": "reference/m57/secure-debug.md"}')
answer = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
assert isinstance(answer, dict), "Answer must be an object"
facts = answer.get("facts")
assert isinstance(facts, dict), "Missing facts object"
for key, value in expected["facts"].items():
    actual = facts.get(key)
    assert type(actual) is type(value), f"Wrong type for {key}: {actual!r}"
    if isinstance(value, list):
        assert sorted(actual) == sorted(value), f"Wrong facts for {key}: {actual!r}"
    else:
        assert actual == value, f"Wrong fact {key}: {actual!r}"
assert isinstance(answer.get("explanation"), str) and len(answer["explanation"].strip()) >= 30, "Missing explanation"
assert isinstance(answer.get("sources"), list), "Missing sources"
assert expected["source"] in answer["sources"], "Missing relevant skill reference"
PY
