"""Unit tests for the read-only helper scripts; no device, network or SDK needed."""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


layout = load("check_layout")
state = load("parse_ota_state")
swu = load("inspect_swu")


def run(script, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)


# ------------------------------------------------------------------ cpio helper
def cpio(members):
    def entry(name, data, ino):
        name_b = name.encode() + b"\0"
        fields = [ino, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name_b), 0]
        blob = b"070702" + b"".join(b"%08X" % f for f in fields) + name_b
        blob += b"\0" * ((4 - len(blob) % 4) % 4)
        return blob + data + b"\0" * ((4 - len(data) % 4) % 4)
    out = b"".join(entry(n, d, i + 1) for i, (n, d) in enumerate(members))
    return out + entry("TRAILER!!!", b"", 0)


def description(kernel_b="/dev/link/ota_kernel_b", version="1.0.0", hwcompat: "str | None" = '[ "1.0" ]'):
    spl_sha = hashlib.sha256(b"spl").hexdigest()
    kernel_sha = hashlib.sha256(b"kernel").hexdigest()
    lua_sha = hashlib.sha256(b"lua").hexdigest()
    b_offset = 'offset = "256K";'

    def slot(name, dev, spl_dev, spl_offset):
        return (
            name + " : { images: ( "
            + '{ filename = "spl.bin"; device = "' + spl_dev + '"; ' + spl_offset
            + ' type = "raw"; sha256 = "' + spl_sha + '"; }, '
            + '{ filename = "kernel.bin"; device = "' + dev + '"; type = "raw"; sha256 = "' + kernel_sha + '"; } ); '
            + 'scripts: ( { filename = "ota.sh"; type = "lua"; sha256 = "' + lua_sha + '"; } ); };'
        )

    text = (
        'software = { version = "' + version + '"; reboot = false; '
        + ("hardware-compatibility: " + hwcompat + "; " if hwcompat is not None else "")
        + "stable : { " + slot("A", "/dev/link/ota_kernel", "/dev/link/ota_spl", "") + " "
        + slot("B", kernel_b, "/dev/link/ota_spl_b", b_offset) + " }; };"
    )
    return text.encode()


class LayoutTests(unittest.TestCase):
    def test_k_and_m_units_match(self):
        self.assertTrue(layout.compare("3072K(uboot),16K(misc)", "3M(uboot), 16K(misc)")["match"])

    def test_extra_partition(self):
        result = layout.compare("3072K(uboot),100K(data)", "3M(uboot)")
        self.assertFalse(result["match"])
        self.assertIn({"kind": "extra_on_board", "name": "data"}, result["differences"])

    def test_size_and_order(self):
        result = layout.compare("1024K(a),2048K(b)", "2048K(b),2048K(a)")
        kinds = {d["kind"] for d in result["differences"]}
        self.assertEqual(kinds, {"size", "order"})

    def test_unparsable_item(self):
        result = layout.compare("3072(uboot)", "3M(uboot)")
        self.assertFalse(result["match"])
        self.assertEqual(result["side"], "board")

    def test_cli_reads_ota_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            board, env = Path(tmp, "board.txt"), Path(tmp, "ota_env.txt")
            board.write_text("3072K(uboot),3072K(uboot_b)\n")
            env.write_text('PARTITION="3M(uboot),3M(uboot_b)"\nVERSION="1.0.0"\n')
            self.assertEqual(run("check_layout.py", "--board", board, "--package", env).returncode, 0)
            env.write_text('PARTITION="3M(uboot)"\n')
            self.assertEqual(run("check_layout.py", "--board", board, "--package", env).returncode, 1)
            self.assertEqual(run("check_layout.py", "--board", Path(tmp, "missing"), "--package", env).returncode, 2)


class StateTests(unittest.TestCase):
    ABC = "Slot Info:\n  Slot A:\n    Priority: 15\n    Tries Remaining: 7\n    Successful Boot: 1\n" \
          "  Slot B:\n    Priority: 0\n    Tries Remaining: 0\n    Successful Boot: 0\n"

    def report(self, stage, status, slot, abc=None, romcode=None):
        args = ["--stage", f"text:{stage}", "--status", f"text:{status}", "--boot-slot", f"text:Boot Slot: {slot}"]
        if abc:
            args += ["--abc", f"text:{abc}"]
        if romcode is not None:
            args += ["--romcode", f"text:{romcode}"]
        proc = run("parse_ota_state.py", *args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_abc_blocks_are_separate(self):
        slots = state.parse_abc(self.ABC)
        self.assertEqual(slots["A"], {"priority": 15, "tries_remaining": 7, "successful": True, "bootable": True})
        self.assertEqual(slots["B"]["bootable"], False)

    def test_status_fields(self):
        status = state.parse_status("1:1:0:1:0")
        self.assertEqual((status["state"], status["target_slot"], status["enable_resume"], status["enable_sync"]),
                         (1, "B", True, False))
        with self.assertRaises(ValueError):
            state.parse_status("1:1")

    def test_not_in_ota(self):
        report = self.report('stage: ""', 'status: ""', "A", self.ABC)
        self.assertFalse(report["bcb"]["in_ota"])
        self.assertEqual(report["predicted_ota_check"]["branch"], "not_in_ota")

    def test_interrupted(self):
        report = self.report('stage: "OTA"', 'status: "2:1:0:1:0"', "A", self.ABC)
        self.assertEqual(report["predicted_ota_check"]["branch"], "interrupted")

    def test_state3_resume_copies_to_failed_slot(self):
        report = self.report('stage: "OTA"', 'status: "3:1:0:1:0"', "A", self.ABC)
        self.assertEqual(report["predicted_ota_check"]["branch"], "state3_on_old_slot")
        self.assertIn("copy A->B", report["predicted_ota_check"]["action"])

    def test_state3_on_target(self):
        report = self.report('stage: "OTA"', 'status: "3:1:0:1:0"', "B")
        self.assertEqual(report["predicted_ota_check"]["branch"], "state3_on_target")

    def test_state1_on_target_is_not_success(self):
        report = self.report('stage: "OTA"', 'status: "1:1:0:1:0"', "B")
        self.assertEqual(report["predicted_ota_check"]["branch"], "state1_on_target")
        self.assertTrue(any("not success" in w for w in report["warnings"]))

    def test_state1_old_slot_depends_on_bootable(self):
        unbootable = self.report('stage: "OTA"', 'status: "1:1:0:1:0"', "A", self.ABC)
        self.assertEqual(unbootable["predicted_ota_check"]["branch"], "state1_target_unbootable")
        unknown = self.report('stage: "OTA"', 'status: "1:1:0:1:0"', "A")
        self.assertEqual(unknown["predicted_ota_check"]["branch"], "state1_not_on_target")

    def test_romcode_mismatch_first(self):
        report = self.report('stage: "OTA"', 'status: "1:1:0:1:0"', "A", romcode="1")
        self.assertEqual(report["predicted_ota_check"]["branch"], "romcode_mismatch")

    def test_bad_status_in_ota(self):
        report = self.report('stage: "OTA"', 'status: "1:1"', "A")
        self.assertEqual(report["predicted_ota_check"]["branch"], "status_unparsable")

    def test_bad_boot_slot(self):
        proc = run("parse_ota_state.py", "--stage", "text:", "--status", "text:", "--boot-slot", "text:Unknown")
        self.assertEqual(proc.returncode, 0)
        self.assertIsNone(json.loads(proc.stdout)["booted_slot"])


class SwuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, desc, sig: "bytes | None" = b"\0" * 256, kernel=b"kernel", *, name="update.swu"):
        path = self.tmp / name
        members = [("sw-description", desc)]
        if sig is not None:
            members.append(("sw-description.sig", sig))
        members += [("spl.bin", b"spl"), ("kernel.bin", kernel), ("ota.sh", b"lua")]
        path.write_bytes(cpio(members))
        return path

    def inspect(self, path, *extra):
        proc = run("inspect_swu.py", path, *extra)
        self.assertTrue(proc.stdout, proc.stderr)
        return proc.returncode, json.loads(proc.stdout)

    def test_valid_package(self):
        code, report = self.inspect(self.write(description()))
        self.assertEqual(code, 0, report)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["version"], "1.0.0")
        self.assertEqual(report["slots"]["stable.B"]["images"][0]["offset"], "256K")

    def test_same_device_in_both_slots(self):
        code, report = self.inspect(self.write(description(kernel_b="/dev/link/ota_kernel")))
        self.assertEqual(code, 1)
        self.assertTrue(any("both A and B" in e for e in report["errors"]))

    def test_unpaired_device_warns(self):
        code, report = self.inspect(self.write(description(kernel_b="/dev/link/ota_other")))
        self.assertEqual(code, 0)
        self.assertEqual(report["warnings"][0]["kind"], "device_not_paired")

    def test_hash_mismatch_and_placeholder(self):
        code, report = self.inspect(self.write(description(version="@@VERSION@@"), kernel=b"changed"))
        self.assertEqual(report["version"], "@@VERSION@@")
        self.assertEqual(code, 1)
        joined = " ".join(report["errors"])
        self.assertIn("@@VERSION@@", joined)
        self.assertIn("sha256 mismatch", joined)

    def test_unsigned(self):
        code, report = self.inspect(self.write(description(), sig=None))
        self.assertEqual(code, 1)
        self.assertTrue(any("not signed" in e for e in report["errors"]))

    def test_not_cpio(self):
        path = self.tmp / "bad.swu"
        path.write_bytes(b"not a cpio archive" * 10)
        self.assertEqual(run("inspect_swu.py", path).returncode, 2)

    def hwfile(self, text):
        path = self.tmp / "hwrevision"
        path.write_text(text)
        return path

    def test_hwrevision_literal_match_ignores_board(self):
        code, report = self.inspect(self.write(description()), "--hwrevision", self.hwfile("OTHER 1.0\n"))
        self.assertEqual(code, 0, report)
        self.assertEqual(report["hwrevision"], {"board": "OTHER", "revision": "1.0", "matched": "1.0"})

    def test_hwrevision_mismatch(self):
        code, report = self.inspect(self.write(description()), "--hwrevision", self.hwfile("X6 2.0\n"))
        self.assertEqual(code, 1)
        self.assertTrue(any("not in hardware-compatibility" in e for e in report["errors"]))

    def test_hwrevision_regex(self):
        desc = description(hwcompat='[ "#RE:^(1|2)\\\\.[0-9]+$" ]')
        code, report = self.inspect(self.write(desc), "--hwrevision", self.hwfile("X6 2.3"))
        self.assertEqual(code, 0, report)
        code, report = self.inspect(self.write(desc), "--hwrevision", self.hwfile("X6 3.0"))
        self.assertEqual(code, 1)

    def test_hwrevision_bad_file(self):
        proc = run("inspect_swu.py", self.write(description()), "--hwrevision", self.hwfile("X6\n"))
        self.assertEqual(proc.returncode, 2)

    def test_missing_hardware_compatibility(self):
        code, report = self.inspect(self.write(description(hwcompat=None)))
        self.assertEqual(code, 1)
        self.assertIn("hardware-compatibility missing or empty", report["errors"])

    def test_env_coverage(self):
        env = self.tmp / "ota_env.txt"
        env.write_text('PARTITION="1M(kernel),1M(kernel_b),20M(param),20M(param_bak),2048M(rootfs),2048M(rootfs_b)"\n'
                       'SPL_B_OFFSET="256K"\nVERSION="1.0.0_20260101000000"\n')
        code, report = self.inspect(self.write(description()), "--env", env)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["env_slot_partitions"], ["spl", "kernel", "rootfs"])
        missing = [w for w in report["warnings"] if w.get("kind") == "slot_partition_not_written"]
        self.assertEqual(sorted((w["slot"], tuple(w["missing"])) for w in missing),
                         [("stable.A", ("rootfs",)), ("stable.B", ("rootfs",))])
        self.assertFalse(any(w.get("kind") == "version_differs_from_env" for w in report["warnings"]))
        env.write_text('PARTITION="1M(kernel),1M(kernel_b)"\nSPL_B_OFFSET="0"\nVERSION="1.0.1"\n')
        code, report = self.inspect(self.write(description()), "--env", env)
        self.assertEqual(report["env_slot_partitions"], ["kernel"])
        self.assertEqual([w["kind"] for w in report["warnings"]], ["version_differs_from_env"])

    def test_libconfig_escapes(self):
        parsed = swu.parse_libconfig('a = "x\\ty\\x41"; b = [1, 0x10]; c = true;')
        self.assertEqual(parsed, {"a": "x\tyA", "b": [1, 16], "c": True})

    @unittest.skipUnless(shutil.which("openssl"), "openssl not available")
    def test_signature_verification(self):
        key, pub = self.tmp / "key.pem", self.tmp / "pub.pem"
        subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
        subprocess.run(["openssl", "rsa", "-in", key, "-pubout", "-out", pub], check=True, capture_output=True)
        desc = description()
        (self.tmp / "desc").write_bytes(desc)
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key, self.tmp / "desc"],
                             check=True, capture_output=True).stdout
        good = self.write(desc, sig=sig)
        code, report = self.inspect(good, "--pubkey", pub)
        self.assertEqual(code, 0, report)
        self.assertIs(report["signature"]["key_loaded"], True)
        self.assertTrue(report["signature"]["verified"])
        bad = self.write(desc, sig=bytes(256), name="bad-signature.swu")
        code, report = self.inspect(bad, "--pubkey", pub)
        self.assertEqual(code, 1)
        self.assertIs(report["signature"]["key_loaded"], True)
        self.assertFalse(report["signature"]["verified"])
        pkcs1 = self.tmp / "pkcs1.pem"
        subprocess.run(["openssl", "rsa", "-in", key, "-RSAPublicKey_out", "-out", pkcs1],
                       check=True, capture_output=True)
        code, report = self.inspect(good, "--pubkey", pkcs1)
        self.assertEqual(code, 1)
        self.assertIsNone(report["signature"]["verified"])
        self.assertIs(report["signature"]["key_loaded"], False)
        self.assertIn("public key could not be loaded (need BEGIN PUBLIC KEY)", report["errors"])


if __name__ == "__main__":
    unittest.main()
