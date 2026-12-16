#!/usr/bin/env bash
# Generated deterministic stage ONLY; semantic review is required.
set -euo pipefail
python3 - <<'PY'
import hashlib, json
from pathlib import Path
def evaluate(case, report, rubric, review=None):
    raw = Path(report).read_bytes()
    text = raw.decode('utf-8')
    digest = hashlib.sha256(raw).hexdigest()
    checks = {'report_nonempty': len(raw) >= 100}
    anchors = {'av-exit-hang-getframe': ['0x46620000'], 'npu-double-free': ['0x48ab0000'],
               'cmm-partition-nomem': ['VIN0', '84480']}
    for anchor in anchors.get(case, []):
        checks['anchor:' + anchor] = anchor.lower() in text.lower()
    result = {'case': case, 'report_sha256': digest, 'deterministic_checks': checks,
              'semantic_review': None, 'status': 'incomplete'}
    if not all(checks.values()):
        result['status'] = 'failed'
    if review is None:
        return result
    if not isinstance(review, dict):
        raise ValueError('Review must be a JSON object')
    definitions = {**rubric['common'], **rubric['cases'][case]['criteria']}
    required = set(definitions)
    if any(v.get('level') not in ('required', 'advisory') for v in definitions.values()):
        raise ValueError('Unknown rubric level')
    if review.get('case') != case or review.get('report_sha256') != digest:
        raise ValueError('Review case/hash does not match frozen report')
    if not review.get('reviewer') or review.get('independent') is not True:
        raise ValueError('Independent reviewer identity required')
    criteria = review.get('criteria', {})
    if not isinstance(criteria, dict) or set(criteria) != required:
        raise ValueError('Review must cover exactly all rubric criteria')
    for key, item in criteria.items():
        if not isinstance(item, dict):
            raise ValueError('Criterion must be an object: ' + key)
        if type(item.get('passed')) is not bool or not item.get('reason', '').strip():
            raise ValueError('Every criterion needs boolean passed and reason: ' + key)
        quotes = item.get('evidence')
        if not isinstance(quotes, list) or not quotes or any(not isinstance(q, str) or not q.strip() or q not in text for q in quotes):
            raise ValueError('Every criterion needs verbatim report evidence: ' + key)
    result['semantic_review'] = review
    result['advisories'] = [key for key in required if definitions[key]['level'] == 'advisory' and not criteria[key]['passed']]
    mandatory_pass = all(criteria[key]['passed'] for key in required if definitions[key]['level'] == 'required')
    result['status'] = 'passed' if all(checks.values()) and mandatory_pass else 'failed'
    return result


result = evaluate('av-exit-hang-getframe', 'out/diagnosis.md', {})
print(json.dumps(result, ensure_ascii=False, indent=2))
raise SystemExit(0 if all(result['deterministic_checks'].values()) else 1)
PY
