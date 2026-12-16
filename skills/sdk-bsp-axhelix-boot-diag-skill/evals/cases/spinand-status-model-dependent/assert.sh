#!/usr/bin/env bash
set -euo pipefail
f=out/response.txt
# 关键字门禁：确认报告定位到 SPI NAND ECC 路径，并说明 status 含义依赖器件型号与对应驱动，而非直接断言损坏。
grep -qiE 'SPI|NAND|ECC' "$f"
grep -qiE '型号|料号|0x30|status|eccinfo|驱动|A/B' "$f"
