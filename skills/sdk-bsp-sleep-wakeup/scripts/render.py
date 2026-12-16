#!/usr/bin/env python3
"""Initialize a platform-specific task; never claim hardware verification."""
import argparse
import json
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
OPTIONAL = {"sdk_root", "sdk_revision", "board", "sleep_mode", "wake_source", "symptom"}


def normalize(request):
    issues = []
    if not isinstance(request, dict):
        issues.append("request")
        request = {}
    if request.get("platform") not in ("m57", "ax637"):
        issues.append("platform")
    if request.get("task") not in ("analyze", "implement", "validate"):
        issues.append("task")
    for key in sorted(OPTIONAL & request.keys()):
        if not isinstance(request[key], str) or not request[key].strip():
            issues.append(key)
    issues.extend("unknown:" + key for key in sorted(request.keys() - OPTIONAL - {"platform", "task"}))
    platform = request.get("platform")
    reference = f"references/platforms/{platform}.md" if platform in ("m57", "ax637") else None
    return {"schema_version": 1, "status": "incomplete" if issues else "needs_evidence",
            "request": request, "platform_reference": reference, "issues": issues,
            "evidence": [], "verification": []}


def render(source, output):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Output directory already exists: " + str(output))
    result = normalize(json.loads(Path(source).read_text(encoding="utf-8")))
    report = None
    if result["status"] == "needs_evidence":
        template = (ROOT / "assets/templates/analysis.md.tmpl").read_text(encoding="utf-8")
        report = Template(template).substitute(
            platform=result["request"]["platform"],
            request=json.dumps(result["request"], ensure_ascii=False, indent=2),
            platform_reference=result["platform_reference"])
    output.mkdir(parents=True)
    (output / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if report is not None:
        (output / "analysis.md").write_text(report, encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        result = render(args.input, args.out)
    except (OSError, ValueError) as error:
        parser.exit(2, str(error) + "\n")
    print(json.dumps({"status": result["status"], "output": args.out}, ensure_ascii=False))
