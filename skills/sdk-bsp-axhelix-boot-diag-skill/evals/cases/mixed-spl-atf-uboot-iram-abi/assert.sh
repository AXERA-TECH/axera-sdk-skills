#!/usr/bin/env bash
set -euo pipefail
f=out/response.txt
# 关键字门禁：确认报告定位到 ATF BL31 与 SPL 间 IRAM 共享结构 ABI 不兼容。
grep -qiE 'IRAM|iram_misc_info|ax_ar_iram_info|ABI' "$f"
grep -qiE 'ATF|BL31|SPL|版本|结构' "$f"
