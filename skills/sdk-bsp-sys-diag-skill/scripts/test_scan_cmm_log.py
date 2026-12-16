#!/usr/bin/env python3
"""Deterministic regressions for false positives, missing signals and anchors."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name('scan_cmm_log.sh')

class ScanTests(unittest.TestCase):
    def scan(self, text, shell=('sh',)):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'log with spaces.log'
            p.write_text(text)
            return subprocess.check_output([*shell, str(SCRIPT), str(p)], text=True)

    def test_nomem_and_concurrent_invalid_free(self):
        out = self.scan('0x800B0018\n0x800b0118\nPool init(Pool name=x) failed!\nax_cmm_free failed!Block not found,phyaddr = 0x123456789ABC\n')
        self.assertIn('[3] 分配失败', out)
        self.assertIn('[1] 释放查找', out)
        self.assertIn('0x123456789ABC', out)

    def test_audio_headers_zero_and_nonzero_are_not_venc_errors(self):
        for text in ('AENC BufFull\n', 'ADEC BufFull:0\n', 'AENC BufFull:9\n'):
            out = self.scan(text)
            self.assertIn('[0] VENC缓冲满错误码', out)
            self.assertIn('[1] 缓冲统计', out)

    def test_codes_are_complete_tokens(self):
        out = self.scan('0x80110180\n0x800702180\n0x80070221f\n')
        self.assertIn('[0] 分配失败', out)
        self.assertIn('[0] VENC缓冲满错误码', out)
        self.assertIn('[1] VIN通用失败', out)
        self.assertIn('[1] VENC缓冲满错误码', self.scan('ret=0X80070221,\n'))

    def test_empty_unknown_and_pool_pressure(self):
        for text in ('', 'normal output\n'):
            self.assertIn('[0] 分配失败', self.scan(text))
        self.assertIn('[1] Pool压力', self.scan('FreeCnt: 0\nu32BlkId 0x12345678\n'))

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            ret = subprocess.run(['sh', str(SCRIPT), str(pathlib.Path(d)/'missing')], capture_output=True)
            self.assertEqual(ret.returncode, 2)

    @unittest.skipUnless(shutil.which('busybox'), 'busybox unavailable')
    def test_busybox(self):
        self.assertIn('[1] 分配失败', self.scan('0x800b0018\n', ('busybox', 'sh')))

if __name__ == '__main__':
    unittest.main()
