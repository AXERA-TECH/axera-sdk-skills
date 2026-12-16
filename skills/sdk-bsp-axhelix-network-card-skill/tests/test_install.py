"""Exercise scripts/install.py bundle projection and boundary checks."""
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("nic_install", ROOT / "scripts/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def test_real_bundle_manifest_and_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "bundle"
            destination = installer.install(bundle)
            self.assertEqual(destination, bundle / installer.INSTALLED_ROOT)
            manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["skill"], installer.SKILL_NAME)
            actual = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
            expected = {entry["path"] for entry in manifest["files"]}
            self.assertEqual(actual, expected)
            self.assertIn("SKILL.md", actual)
            self.assertIn("scripts/nic_snapshot.sh", actual)
            self.assertNotIn("scripts/install.py", actual)
            for entry in manifest["files"]:
                rel = Path(entry["path"])
                self.assertFalse({"evals", "tests", "ci", "fixtures"} & set(rel.parts))
                target = destination / rel
                source = installer.ROOT / rel
                self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), entry["sha256"])
                self.assertEqual(target.read_bytes(), source.read_bytes())
            with self.assertRaises(ValueError):
                installer.install(bundle)

    def test_cache_and_symlink_handling(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            for item in installer.RUNTIME_PATHS:
                source = installer.ROOT / item
                dest = root / item
                dest.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    shutil.copytree(source, dest)
                else:
                    shutil.copy2(source, dest)
            cache = root / "references" / "__pycache__"
            cache.mkdir(exist_ok=True)
            (cache / "synthetic.pyc").write_bytes(b"cache")
            with patch.object(installer, "ROOT", root):
                destination = installer.install(Path(directory) / "bundle")
            self.assertFalse(list(destination.rglob("*.pyc")))
            self.assertFalse(list(destination.rglob("__pycache__")))

            (root / "references" / "bad_link.md").symlink_to(root / "SKILL.md")
            with patch.object(installer, "ROOT", root), self.assertRaises(ValueError):
                installer.install(Path(directory) / "bundle_symlink")


if __name__ == "__main__":
    unittest.main()
