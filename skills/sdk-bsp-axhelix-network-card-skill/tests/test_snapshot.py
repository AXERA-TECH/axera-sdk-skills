"""Offline tests for the read-only scripts/nic_snapshot.sh collector."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/nic_snapshot.sh"


class SnapshotScriptTests(unittest.TestCase):
    def test_missing_argument_exits_2(self):
        proc = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Usage:", proc.stderr)

    def test_collect_lo_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                ["sh", str(SCRIPT), "lo", tmp, "unit"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            snap_dir = Path(tmp) / "lo_unit"
            self.assertTrue(snap_dir.is_dir())
            for filename in (
                "00_meta.txt",
                "01_sysfs_topology.txt",
                "04_softnet_stat.txt",
                "04_netstat.txt",
                "04_snmp.txt",
                "04_interrupts.txt",
            ):
                self.assertTrue((snap_dir / filename).is_file(), f"Missing {filename}")
            topo = (snap_dir / "01_sysfs_topology.txt").read_text(encoding="utf-8")
            self.assertIn("exists: yes", topo)


if __name__ == "__main__":
    unittest.main()
