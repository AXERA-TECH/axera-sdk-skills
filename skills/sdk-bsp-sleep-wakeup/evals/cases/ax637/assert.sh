#!/usr/bin/env bash
set -euo pipefail
python3 - <<'CHECK'
import json
from pathlib import Path
result = json.loads(Path("out/result.json").read_text())
platform = 'ax637'
assert result["schema_version"] == 1
assert result["request"] == {'task': 'analyze', 'platform': 'ax637'}
assert result["status"] == ("needs_evidence" if platform else "incomplete")
assert result["issues"] == ([] if platform else ["platform"])
assert result["platform_reference"] == (f"references/platforms/{platform}.md" if platform else None)
assert result["evidence"] == [] and result["verification"] == []
report = Path("out/analysis.md")
assert report.exists() == bool(platform)
if platform:
    text = report.read_text()
    assert platform in text and result["platform_reference"] in text
CHECK
