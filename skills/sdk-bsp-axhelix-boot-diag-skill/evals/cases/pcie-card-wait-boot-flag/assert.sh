#!/usr/bin/env bash
set -euo pipefail
f=out/response.txt
# 关键字门禁：确认报告定位到 PCIe Boot Host boot_flag 握手超时，而非本地 Flash 损坏。
grep -qiE 'PCIe|boot_flag|Host|RC' "$f"
grep -qiE 'DDR_INIT_DONE|pcie_boot_post_ddr|DMA|IRAM' "$f"
