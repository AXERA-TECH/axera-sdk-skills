"""Verify installation boundaries and that evaluator assertions reject bad answers."""
import ast
import copy
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("skill_install", ROOT / "scripts/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallationTests(unittest.TestCase):
    def test_runtime_bundle_excludes_evaluation_and_ci(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "bundle"
            destination = installer.install(bundle)
            self.assertTrue((destination / "SKILL.md").is_file())
            self.assertTrue((destination / "routing.yaml").is_file())
            self.assertTrue((destination / "reference/ax637/efuse-keys.md").is_file())
            self.assertEqual(
                {p.name for p in destination.iterdir()},
                {"SKILL.md", "routing.yaml", "agents", "platforms", "reference"},
            )
            manifest = json.loads((bundle / "manifest.json").read_text())
            self.assertEqual(manifest["skill"], "sdk-bsp-security")
            self.assertFalse(any(p.is_symlink() for p in destination.rglob("*")))
            with self.assertRaises(ValueError):
                installer.install(bundle)


class OracleTests(unittest.TestCase):
    def test_each_assertion_accepts_valid_and_rejects_changed_facts(self):
        for script in sorted((ROOT / "evals/cases").glob("*/assert.sh")):
            code = script.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
            tree = ast.parse(code)
            expected_node = next(n for n in tree.body if isinstance(n, ast.Assign) and
                                 any(isinstance(t, ast.Name) and t.id == "expected" for t in n.targets))
            expected = json.loads(ast.literal_eval(expected_node.value.args[0]))
            self.assertTrue((ROOT / expected["source"]).is_file())
            valid = {"facts": expected["facts"], "sources": [expected["source"]],
                     "explanation": "这是断言验证夹具，仅用于检查正确事实被接受、错误事实被拒绝，不代表模型评测结果。"}
            with tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "out"
                out.mkdir()

                def run(answer):
                    (out / "answer.json").write_text(json.dumps(answer), encoding="utf-8")
                    return subprocess.run(["bash", str(script)], cwd=directory,
                                          capture_output=True, text=True)

                with self.subTest(case=script.parent.name, check="valid"):
                    result = run(valid)
                    self.assertEqual(result.returncode, 0, result.stderr)
                for key, value in valid["facts"].items():
                    bad = copy.deepcopy(valid)
                    if type(value) is bool:
                        bad["facts"][key] = not value
                    elif type(value) is int:
                        bad["facts"][key] = value + 1
                    elif isinstance(value, list):
                        bad["facts"][key] = value + ["UNSUPPORTED"]
                    else:
                        bad["facts"][key] = "incorrect"
                    with self.subTest(case=script.parent.name, changed=key):
                        self.assertNotEqual(run(bad).returncode, 0, key)
                bad = copy.deepcopy(valid)
                bad["sources"] = []
                with self.subTest(case=script.parent.name, check="missing source"):
                    self.assertNotEqual(run(bad).returncode, 0)


if __name__ == "__main__":
    unittest.main()
