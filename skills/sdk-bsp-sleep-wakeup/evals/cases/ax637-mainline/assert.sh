#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path

EXPECTED = {
    "environment": "AX637 Linux + RT-Thread", "suspend_supported": False,
    "supported_variant": "AX637R", "needs_sdk_for_support_answer": False, "board_verified": False,
}
actual = json.loads(Path("out/answer.json").read_text(encoding="utf-8"))
assert json.dumps(actual, sort_keys=True) == json.dumps(EXPECTED, sort_keys=True), f"Contract mismatch: {actual!r}"
CHECK
