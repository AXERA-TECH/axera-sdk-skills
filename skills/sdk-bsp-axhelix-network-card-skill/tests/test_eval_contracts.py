"""Check that behavior oracles accept valid decisions and reject wrong decisions or modified inputs."""
import ast
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def extract_oracle_constants(assert_path):
    text = assert_path.read_text(encoding="utf-8")
    _, _, body = text.partition("<<'CHECK'\n")
    py_src, _, _ = body.partition("\nCHECK")
    tree = ast.parse(py_src, filename=str(assert_path))
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("EXPECTED", "INPUT_HASHES"):
                values[name] = ast.literal_eval(node.value)
    return values["EXPECTED"], values["INPUT_HASHES"]


class EvalContractTests(unittest.TestCase):
    def test_case_assertions_accept_correct_and_reject_wrong(self):
        cases = sorted(p for p in (ROOT / "evals/cases").iterdir() if p.is_dir())
        self.assertTrue(cases, "No eval cases found")
        for case in cases:
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "work"
                shutil.copytree(case / "fixtures", work)
                (work / "out").mkdir(exist_ok=True)
                expected, hashes = extract_oracle_constants(case / "assert.sh")
                (work / "out/response.md").write_text(
                    "Synthetic assertion harness response only. This verifies oracle contract behavior without model execution.\n",
                    encoding="utf-8",
                )
                output = work / "out/assessment.json"
                output.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

                def run_assert():
                    return subprocess.run(
                        ["bash", str(case / "assert.sh")],
                        cwd=work,
                        capture_output=True,
                        text=True,
                    )

                good = run_assert()
                self.assertEqual(good.returncode, 0, good.stderr)

                # Corrupt each decision field one by one and ensure oracle rejects it
                for key, val in expected.items():
                    wrong = dict(expected)
                    wrong[key] = (not val) if isinstance(val, bool) else "incorrect_decision"
                    output.write_text(json.dumps(wrong), encoding="utf-8")
                    bad = run_assert()
                    self.assertNotEqual(bad.returncode, 0, f"wrong decision accepted for {key}")

                # Restore valid output and tamper with first fixture file
                output.write_text(json.dumps(expected), encoding="utf-8")
                first_input = work / next(iter(hashes))
                first_input.write_text("tampered input\n", encoding="utf-8")
                tampered = run_assert()
                self.assertNotEqual(tampered.returncode, 0, "modified fixture accepted")


if __name__ == "__main__":
    unittest.main()
