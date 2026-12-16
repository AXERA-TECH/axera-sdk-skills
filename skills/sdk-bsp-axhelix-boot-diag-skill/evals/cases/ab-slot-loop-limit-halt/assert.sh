#!/usr/bin/env bash
set -euo pipefail
f=out/response.txt
# 关键字门禁：确认报告识别出 OTA A/B 槽位不一致达到 255 次上限保护并主动关闭 WDT 停机。
grep -qiE 'A/B|slot|槽位|android_ab_manage|misc' "$f"
grep -qiE '255|limit|WDT|romcode' "$f"
