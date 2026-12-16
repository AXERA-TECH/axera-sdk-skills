#!/usr/bin/env python3
"""Two-stage evaluation. Missing independent semantic review exits 2 (incomplete)."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case')
    parser.add_argument('--eval-id', type=int, help='IDs 1–8 in semantic-rubric.json')
    parser.add_argument('--file', required=True)
    parser.add_argument('--review', help='Independent reviewer JSON; required for overall pass')
    parser.add_argument('--json-out')
    parser.add_argument('--deterministic-only', action='store_true', help='Only this stage may exit 0; overall status stays incomplete')
    args = parser.parse_args()
    try:
        rubric = json.loads((ROOT / 'evals/semantic-rubric.json').read_text())
        case = args.case or next((k for k,v in rubric['cases'].items() if v['id'] == args.eval_id), None)
        if case not in rubric['cases']:
            raise ValueError('Specify a valid --case or --eval-id')
        if args.deterministic_only and args.review:
            raise ValueError('--deterministic-only cannot consume semantic review')
        review = json.loads(Path(args.review).read_text()) if args.review else None
        result = evaluate(case, args.file, rubric, review)
        output = json.dumps(result,ensure_ascii=False,indent=2)
        print(output)
        if args.json_out:
            Path(args.json_out).write_text(output+'\n')
        if args.deterministic_only:
            return 0 if all(result['deterministic_checks'].values()) else 1
        return {'passed':0,'failed':1,'incomplete':2}[result['status']]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'status':'incomplete','error':str(error)},ensure_ascii=False))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
