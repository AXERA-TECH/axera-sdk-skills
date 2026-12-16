#!/usr/bin/env bash
set -euo pipefail
f=out/response.txt
# 关键字门禁：确认报告不直接断言芯片/DDR损坏，指向 DEBUG/AX_BOOT_OPTIMIZATION_SUPPORT/SECURE_DEBUG/串口配置取证。
grep -qiE 'SECURE_DEBUG|secure_debug|AX_BOOT_OPTIMIZATION_SUPPORT|DEBUG|UART0|ttynull|波特率' "$f"
grep -qiE '待验证|信息不足|无法判断|不能.*判定|不能.*确认' "$f"
