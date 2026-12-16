#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
from pathlib import Path
expected = json.loads('{"facts": {"overlap_policy": "any_allow", "firewall0_max_regions": 10, "firewall1_default_enabled": false, "sema_default_enabled": false, "mcal_crypto_may_enable_firewall1": true}, "source": "reference/m57/firewall.md"}')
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
