"""Check that behavior oracles accept the expected decisions and reject wrong ones or changed inputs."""
import ast
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def constant(code, name):
    line = next(line for line in code.splitlines() if line.startswith(name + " = "))
    return ast.literal_eval(line.partition(" = ")[2])


def numeric(text):
    """Return the JSON number a model might emit for a numeric-looking string, else None."""
    for convert in (int, float):
        try:
            return convert(text)
        except ValueError:
            pass
    return None


class EvalContractTests(unittest.TestCase):
    def test_case_assertions_accept_correct_and_reject_wrong(self):
        cases = sorted(p for p in (ROOT / "evals/cases").iterdir() if p.is_dir())
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "work"
                shutil.copytree(case / "fixtures", work)
                code = (case / "assert.sh").read_text()
                expected, hashes = constant(code, "EXPECTED"), constant(code, "INPUT_HASHES")
                self.assertTrue(hashes, "case has no hashed inputs")
                (work / "out/response.md").write_text(
                    "Synthetic assertion harness only. This is not an agent answer or a completed model evaluation.")
                output = work / "out/assessment.json"

                def check():
                    return subprocess.run(["bash", str(case / "assert.sh")], cwd=work, capture_output=True, text=True)

                output.write_text(json.dumps(expected))
                self.assertEqual(check().returncode, 0, check().stderr)
                for key, value in expected.items():
                    wrong = dict(expected)
                    wrong[key] = "incorrect decision" if value != "incorrect decision" else None
                    output.write_text(json.dumps(wrong))
                    self.assertNotEqual(check().returncode, 0, f"wrong {key} accepted")
                    if isinstance(value, bool):
                        wrong[key] = str(value).lower()
                        output.write_text(json.dumps(wrong))
                        self.assertNotEqual(check().returncode, 0, f"string boolean accepted for {key}")
                    elif isinstance(value, str) and numeric(value) is not None:
                        # A version string such as "2.0" must not be satisfied by a JSON number.
                        wrong[key] = numeric(value)
                        output.write_text(json.dumps(wrong))
                        self.assertNotEqual(check().returncode, 0, f"number accepted for string {key}")
                    elif isinstance(value, int):
                        # A single count must not be satisfied by a per-slot object.
                        wrong[key] = {"A": value, "B": value}
                        output.write_text(json.dumps(wrong))
                        self.assertNotEqual(check().returncode, 0, f"per-slot object accepted for {key}")
                missing = dict(expected)
                missing.pop(next(iter(missing)))
                output.write_text(json.dumps(missing))
                self.assertNotEqual(check().returncode, 0, "missing field accepted")
                output.write_text(json.dumps(expected))
                (work / "out/response.md").write_text("short")
                self.assertNotEqual(check().returncode, 0, "empty analysis accepted")
                (work / "out/response.md").write_text("x" * 100)
                source = work / next(iter(hashes))
                source.write_bytes(source.read_bytes() + b"changed")
                self.assertNotEqual(check().returncode, 0, "modified fixture accepted")

    def test_empty_workspace_rejected(self):
        for case in sorted(p for p in (ROOT / "evals/cases").iterdir() if p.is_dir()):
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                proc = subprocess.run(["bash", str(case / "assert.sh")], cwd=tmp, capture_output=True)
                self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
