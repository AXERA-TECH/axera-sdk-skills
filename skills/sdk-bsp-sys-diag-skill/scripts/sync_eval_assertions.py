#!/usr/bin/env python3
"""Generate portable deterministic-only case checks; overall evaluation needs review."""
import argparse
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    rubric=json.loads((ROOT/'evals/semantic-rubric.json').read_text())
    source=(ROOT/'scripts/verify_eval_assertions.py').read_text()
    evaluator=source[source.index('def evaluate('):source.index('\ndef main():')]
    for case in rubric['cases']:
        content=("#!/usr/bin/env bash\n# Generated deterministic stage ONLY; semantic review is required.\nset -euo pipefail\npython3 - <<'PY'\n"
                 "import hashlib, json\nfrom pathlib import Path\n"+evaluator+
                 f"\nresult = evaluate({case!r}, 'out/diagnosis.md', {{}})\n"
                 "print(json.dumps(result, ensure_ascii=False, indent=2))\n"
                 "raise SystemExit(0 if all(result['deterministic_checks'].values()) else 1)\nPY\n")
        path=ROOT/'evals/cases'/case/'assert.sh'
        if args.check:
            if path.read_text()!=content: raise SystemExit('Stale assertion: '+str(path))
            if path.stat().st_mode & 0o111 != 0o111:
                raise SystemExit('Assertion not executable: '+str(path))
        else:
            path.write_text(content)
            path.chmod(path.stat().st_mode | 0o111)
if __name__=='__main__': main()
