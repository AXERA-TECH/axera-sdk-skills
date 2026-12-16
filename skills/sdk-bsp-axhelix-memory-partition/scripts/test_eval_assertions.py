#!/usr/bin/env python3
"""Test review integrity and fail-closed aggregation, not natural-language grading."""
import copy
import hashlib
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from verify_eval_assertions import evaluate, ROOT

class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.report=Path(self.tmp.name)/'report.md'
        self.text='报告原句：0x4400000000 与 0x4440000000 测试评审完整性，不代表真实审计。'*10
        self.report.write_text(self.text)
        self.rubric=json.loads((ROOT/'evals/semantic-rubric.json').read_text())
        self.case='ddr-cmm-default'
        keys=set(self.rubric['common'])|set(self.rubric['cases'][self.case]['criteria'])
        self.review={'case':self.case,'report_sha256':hashlib.sha256(self.report.read_bytes()).hexdigest(),
                     'reviewer':'independent-test','independent':True,
                     'criteria':{k:{'passed':True,'evidence':['报告原句'],'reason':'结构测试的评审说明'} for k in keys}}

    def check(self,review=None):
        return evaluate(self.case,self.report,self.rubric,review)

    def test_missing_review_is_incomplete(self):
        self.assertEqual(self.check()['status'],'incomplete')
        p=subprocess.run([sys.executable,str(ROOT/'scripts/verify_eval_assertions.py'),'--case',self.case,'--file',str(self.report)],capture_output=True)
        self.assertEqual(p.returncode,2)

    def test_complete_and_failed_review(self):
        self.assertEqual(self.check(self.review)['status'],'passed')
        self.review['criteria']['collection']['passed']=False
        self.assertEqual(self.check(self.review)['status'],'failed')

    def test_advisory_does_not_hide_required_failure(self):
        self.rubric['cases'][self.case]['criteria']['style'] = {'level':'advisory','description':'Optional detail'}
        self.review['criteria']['style'] = {'passed':False,'evidence':['报告原句'],'reason':'可选内容省略'}
        result=self.check(self.review)
        self.assertEqual(result['status'],'passed')
        self.assertEqual(result['advisories'],['style'])
        self.review['criteria']['evidence']['passed']=False
        self.assertEqual(self.check(self.review)['status'],'failed')

    def test_hash_identity_and_coverage(self):
        for field,value in [('report_sha256','stale'),('case','other'),('independent',False),('reviewer','')]:
            review=copy.deepcopy(self.review);review[field]=value
            with self.assertRaises(ValueError): self.check(review)
        review=copy.deepcopy(self.review);review['criteria'].pop('collection')
        with self.assertRaises(ValueError): self.check(review)

    def test_evidence_and_reason_required(self):
        for field,value in [('evidence',['invented quote']),('evidence',[]),('reason',''),('passed','true')]:
            review=copy.deepcopy(self.review);review['criteria']['evidence'][field]=value
            with self.assertRaises(ValueError): self.check(review)

    def test_deterministic_failure_cannot_be_overridden(self):
        self.report.write_text('short')
        self.review['report_sha256']=hashlib.sha256(self.report.read_bytes()).hexdigest()
        for item in self.review['criteria'].values(): item['evidence']=['short']
        self.assertEqual(self.check(self.review)['status'],'failed')

class AssertionGenerationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        shutil.copytree(ROOT/'scripts', self.root/'scripts')
        shutil.copytree(ROOT/'evals', self.root/'evals')
        self.script=self.root/'scripts/sync_eval_assertions.py'
        self.assertion=self.root/'evals/cases/ddr-cmm-default/assert.sh'

    def run_generator(self, *args):
        return subprocess.run([sys.executable, str(self.script), *args], capture_output=True, text=True)

    def test_check_rejects_nonexecutable_without_mutating(self):
        self.assertEqual(self.run_generator().returncode, 0)
        self.assertion.chmod(0o644)
        before=self.assertion.read_bytes()
        result=self.run_generator('--check')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not executable', result.stderr)
        self.assertEqual(self.assertion.read_bytes(), before)
        self.assertEqual(self.assertion.stat().st_mode & 0o777, 0o644)

    def test_generation_sets_and_repairs_execute_bits(self):
        self.assertion.unlink()
        self.assertEqual(self.run_generator().returncode, 0)
        self.assertEqual(self.assertion.stat().st_mode & 0o111, 0o111)
        self.assertion.chmod(0o644)
        self.assertEqual(self.run_generator().returncode, 0)
        self.assertEqual(self.assertion.stat().st_mode & 0o111, 0o111)
        self.assertEqual(self.run_generator('--check').returncode, 0)
        out=self.root/'out'
        out.mkdir()
        (out/'report.md').write_text('0x4400000000 0x4440000000 本测试只验证生成脚本可直接执行。'*5)
        result=subprocess.run([str(self.assertion)], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

if __name__=='__main__': unittest.main()
