#!/usr/bin/env python3
"""Exercise CI orchestration with a controlled reviewer process boundary."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_semantic_reviews as ci


class SemanticCI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.case = 'ddr-cmm-default'
        self.sample = self.root / 'cases' / self.case / '1'
        (self.sample / 'outputs/out').mkdir(parents=True)
        self.report = ('The report computes adaptive and anonymous pools from the expanded layout. '
                       '0x4400000000 0x4440000000 are the expected anchors. ') * 3
        (self.sample / 'outputs/out/report.md').write_text(self.report)
        (self.sample / 'config.json').write_text(json.dumps({
            'model': 'test/model', 'provider': {}, 'enabled_providers': []}))
        self.suite = {'cases': [{'id': self.case}], 'defaults': {'samples': 1},
                      'gates': {'smoke': [self.case]}}
        rubric = json.loads((ci.ROOT / 'evals/semantic-rubric.json').read_text())
        keys = {**rubric['common'], **rubric['cases'][self.case]['criteria']}
        self.review = {'case': self.case, 'report_sha256': hashlib.sha256(self.report.encode()).hexdigest(),
                       'criteria': {key: {'passed': True, 'evidence': [self.report], 'reason': 'Test reason'}
                                    for key in keys}}

    def fake_process(self, argv, **kwargs):
        self.assertNotIn('--file', argv)
        payload = json.loads(argv[-1].split('INPUT DATA:\n', 1)[1])
        self.assertEqual(payload['report'], self.report)
        self.assertIn('task_and_fixtures', payload)
        self.assertIn('skill_reference', payload)
        self.assertNotIn('--session', argv)
        self.assertNotIn('--continue', argv)
        config = json.loads(Path(kwargs['env']['OPENCODE_CONFIG']).read_text())
        self.assertEqual(config['permission'], {'*': 'deny'})
        self.assertEqual(config['skills']['paths'], [])
        self.assertNotEqual(Path(kwargs['cwd']), self.sample)
        kwargs['stdout'].write(json.dumps({'type': 'text', 'sessionID': 'review-session',
                                         'part': {'text': json.dumps(self.review)}}) + '\n')
        return subprocess.CompletedProcess(argv, 0)

    def run_pipeline(self):
        with patch.object(ci.subprocess, 'run', side_effect=self.fake_process):
            return ci.run(self.root, self.suite, 'all')

    def test_passed_combined_result(self):
        self.assertEqual(self.run_pipeline(), 0)
        summary = json.loads((self.root / 'semantic/report.json').read_text())
        self.assertEqual(summary['status'], 'passed')
        self.assertIn('Combined deterministic and semantic result: passed',
                      (self.root / 'summary.md').read_text())

    def test_semantic_failure_is_not_overridden(self):
        self.review['criteria']['evidence']['passed'] = False
        self.assertEqual(self.run_pipeline(), 1)

    def test_metadata_bound_to_input(self):
        self.review['report_sha256'] = 'stale'
        self.assertEqual(self.run_pipeline(), 0)
        review = json.loads((self.root / 'semantic' / self.case / 'review.json').read_text())
        self.assertEqual(review['report_sha256'], hashlib.sha256(self.report.encode()).hexdigest())

    def test_changed_report_is_incomplete(self):
        original = self.fake_process
        def mutate(*args, **kwargs):
            result = original(*args, **kwargs)
            (self.sample / 'outputs/out/report.md').write_text('changed report')
            return result
        with patch.object(ci.subprocess, 'run', side_effect=mutate):
            self.assertEqual(ci.run(self.root, self.suite, 'all'), 2)

    def test_missing_case_rejected(self):
        self.suite['cases'].append({'id': 'ddr-l2-128g'})
        with self.assertRaisesRegex(ValueError, 'Generated cases'):
            self.run_pipeline()

    def test_timeout_is_incomplete(self):
        with patch.object(ci.subprocess, 'run', side_effect=subprocess.TimeoutExpired('opencode', 240)):
            self.assertEqual(ci.run(self.root, self.suite, 'smoke'), 2)

    def test_missing_report_is_incomplete(self):
        (self.sample / 'outputs/out/report.md').unlink()
        self.assertEqual(self.run_pipeline(), 2)

    def test_malformed_review_is_incomplete(self):
        self.review = None
        self.assertEqual(self.run_pipeline(), 2)

    def test_no_text_or_error_event_rejected(self):
        for event in [{'type': 'error'}, {'type': 'step_finish', 'sessionID': 'empty'}]:
            with self.assertRaises(ValueError):
                ci.parse_review(json.dumps(event))


if __name__ == '__main__':
    unittest.main()
