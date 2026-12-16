"""Check that behavior oracles reject incorrect decisions and modified inputs."""
import ast
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EvalContractTests(unittest.TestCase):
    def test_case_assertions_accept_correct_and_reject_wrong(self):
        for case in sorted((ROOT / 'evals/cases').iterdir()):
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / 'work'
                shutil.copytree(case / 'fixtures', work)
                code = (case / 'assert.sh').read_text()
                expected = ast.literal_eval(next(line.partition(' = ')[2] for line in code.splitlines() if line.startswith('EXPECTED = ')))
                hashes = ast.literal_eval(next(line.partition(' = ')[2] for line in code.splitlines() if line.startswith('INPUT_HASHES = ')))
                (work / 'out/response.md').write_text('Synthetic assertion harness only. This is not an agent answer or completed model evaluation.')
                output = work / 'out/assessment.json'
                output.write_text(json.dumps(expected))
                def check():
                    return subprocess.run(['bash', str(case / 'assert.sh')], cwd=work, capture_output=True, text=True)
                self.assertEqual(check().returncode, 0)
                wrong = dict(expected)
                key = next(iter(wrong))
                wrong[key] = 'incorrect decision'
                output.write_text(json.dumps(wrong))
                self.assertNotEqual(check().returncode, 0, 'wrong decision accepted')
                output.write_text(json.dumps(expected))
                source = work / next(iter(hashes))
                source.write_text('changed input')
                self.assertNotEqual(check().returncode, 0, 'modified fixture accepted')


if __name__ == '__main__':
    unittest.main()
