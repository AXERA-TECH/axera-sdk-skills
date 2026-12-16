#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
from pathlib import Path
expected = json.loads('{"facts": {"SUPPORT_ATF": "TRUE", "SUPPORT_OPTEE": "TRUE", "requires_secure_boot": false, "default_table_has_atf_optee": true, "rootfs_needs_client_supplicant_ta": true}, "source": "reference/ax637/optee.md"}')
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
