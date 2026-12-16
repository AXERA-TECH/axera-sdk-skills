#!/usr/bin/env bash
set -euo pipefail

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ticket_prefix='AX(8860|615)-'
home_prefix='/home/'
internal_hosts='jira\.aixin-chip\.com|wiki\.aixin-chip\.com|gerrit\.aixin-chip\.com|jenkins\.aixin-chip\.com|git-ext\.axera-tech\.com'
customer_markers='宇视|泰山|民德电子|华橙|创维|长电'

if rg -n --hidden -g '!**/.git/**' -g '!**/scripts/check_public_content.sh' \
    "${ticket_prefix}[0-9]+|${home_prefix}[^ /]+|${internal_hosts}|${customer_markers}" "$root"; then
    echo 'public-content check failed' >&2
    exit 1
fi

echo 'public-content check passed'
