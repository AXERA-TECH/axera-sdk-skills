#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
from pathlib import Path
expected = json.loads('{"facts": {"default_write_enable": 0, "huk_obeys_write_enable": false, "sample_aeskey_is_production_ready": false, "rtk_before_fek": true, "linux_pubkey_input": "PEM", "uboot_pubkey_input": "N||E", "uboot_key_command_default_enabled": false, "key_write_enables_secure_boot": false}, "source": "reference/ax637/efuse-keys.md"}')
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
