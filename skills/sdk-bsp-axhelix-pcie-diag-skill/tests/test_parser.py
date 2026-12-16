"""Exercise the public parser CLI against synthetic proc snapshots (no board)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PARSER = Path(__file__).resolve().parents[1] / "scripts" / "parse_pcie_diag.py"


class GenerationTest(unittest.TestCase):
    def findings(self, lifecycle_generation):
        with tempfile.TemporaryDirectory() as directory:
            device = Path(directory) / "card0" / "dev0"
            device.mkdir(parents=True)
            (device / "status").write_text("state=READY\ndevice_generation=2\n")
            (device / "lifecycle").write_text(f"generation={lifecycle_generation}\n")
            result = subprocess.check_output(
                [sys.executable, str(PARSER), "--proc-host", directory, "--format", "json"],
                text=True,
            )
            return [item["id"] for item in json.loads(result)["findings"]]

    def test_mismatch_identifies_device(self):
        self.assertIn("GATE2-GEN-MISMATCH-card0/dev0", self.findings(3))

    def test_stable_generation_is_not_a_mismatch(self):
        self.assertNotIn("GATE2-GEN-MISMATCH-card0/dev0", self.findings(2))
