"""CLI contracts using synthetic headers, not signed or trusted firmware."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/inspect_image.py'


def image(bits=2048, flags=2, payload=b'payload'):
    data = bytearray(0x400)
    struct.pack_into('<8I', data, 0, 0, 0x55424F54, 0, len(payload), 0, 32, 0, 0x1000)
    struct.pack_into('<I', data, 0x5c, flags | (bits == 3072))
    data[0xc0:0xc0 + bits // 8] = bytes(range(256)) * (bits // 2048) + bytes(range(128)) * (bits == 3072)
    struct.pack_into('<I', data, 0x240, 65537)
    data[0x3c4:0x3e4] = hashlib.sha256(data[0xc0:0xc0 + bits // 8] + data[0x240:0x244]).digest()
    return data + payload


class InspectImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'image.bin'

    def run_cli(self, data, *args):
        self.path.write_bytes(data)
        before = self.path.read_bytes()
        p = subprocess.run([sys.executable, str(SCRIPT), str(self.path), *args], capture_output=True, text=True)
        self.assertEqual(self.path.read_bytes(), before, 'inspection modified the input')
        return p, json.loads(p.stdout or p.stderr)

    def test_rsa_width_and_flags(self):
        for bits in (2048, 3072):
            for flags in (0, 2, 4, 6):
                with self.subTest(bits=bits, flags=flags):
                    p, result = self.run_cli(image(bits, flags))
                    self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
                    self.assertEqual(result['rsa_bits_from_header'], bits)
                    self.assertEqual(result['cipher_flag'], bool(flags & 4))
                    self.assertEqual(result['software_verify_requested'], bool(flags & 2))
                    self.assertTrue(result['header_public_key_hash_matches'])

    def test_embedded_offset_and_digest(self):
        data = b'prefix' + image(3072)
        p, r = self.run_cli(data, '--offset', '0x6')
        self.assertEqual(p.returncode, 0)
        self.assertEqual(r['header_offset'], 6)
        self.assertEqual(r['file_sha256'], hashlib.sha256(data).hexdigest())
        self.assertEqual(r['ce_firmware_bytes'], 32)
        self.assertEqual(r['ce_firmware_flash_offset'], 0x1000)

    def test_bad_pkh(self):
        data = image()
        data[0x3c4] ^= 1
        p, r = self.run_cli(data)
        self.assertEqual(p.returncode, 1)
        self.assertFalse(r['header_public_key_hash_matches'])

    def test_invalid_fields(self):
        for offset, value, issue in ((4, 0, 'magic'), (12, 0, 'payload'), (12, 999999, 'payload'), (0x240, 1, 'exponent')):
            with self.subTest(offset=offset, value=value):
                data = image()
                struct.pack_into('<I', data, offset, value)
                p, r = self.run_cli(data)
                self.assertEqual(p.returncode, 1)
                self.assertTrue(any(issue in x for x in r['issues']))

    def test_short_and_negative_offsets(self):
        for data, args in ((b'x' * 1023, ()), (image(), ('--offset', '-1')), (image(), ('--offset', '100000'))):
            with self.subTest(args=args):
                p, r = self.run_cli(data, *args)
                self.assertEqual(p.returncode, 2)
                self.assertIn('error', r)

    def test_missing_file(self):
        p = subprocess.run([sys.executable, str(SCRIPT), str(self.path)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn('error', json.loads(p.stderr))

    def test_payload_tamper_is_outside_inspector_scope(self):
        data = image()
        data[-1] ^= 1
        p, r = self.run_cli(data)
        self.assertEqual(p.returncode, 0)
        self.assertIn('RSA-signature', r['limits'])
        self.assertTrue(r['header_public_key_hash_matches'])


if __name__ == '__main__':
    unittest.main()
