#!/usr/bin/env bash
set -euo pipefail
python3 - <<'PY'
import json
from pathlib import Path
expected = json.loads('{"facts": {"aes_modes": ["ECB", "CBC", "CTR", "ICM"], "digests": ["SHA1", "SHA224", "SHA256", "SHA384", "SHA512"], "rsa_sign_padding": ["PKCS1_V1_5", "PSS"], "rsa_encrypt_padding": ["NO_PADDING", "PKCS1_V1_5"], "enum_proves_support": false, "optee_expands_ax_cipher": false, "full_msp_source_available": false}, "source": "reference/ax637/cipher-algorithms.md"}')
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
