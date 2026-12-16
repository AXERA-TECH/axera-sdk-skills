#!/usr/bin/env python3
"""Compare a board partition layout with the PARTITION an OTA package expects.

Read-only. Mirrors partition_check() in the SDK package script build/tools/ota/ota.sh:
remove whitespace, convert each "<n>K(<name>)"/"<n>M(<name>)" item to KiB and compare
the normalized strings exactly (names, sizes and order). It does not read a device;
pass the text printed by /usr/lib/swupdate/get_part.sh and the PARTITION value from
ota_env.txt (or the package config).

Exit codes: 0 layouts match, 1 layouts differ or an item cannot be normalized,
2 usage or input error.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ITEM = re.compile(r"^(\d+)([KkMm])\(([^)]+)\)$")


def normalize(spec):
    """Return a list of (size_kib, name); raise ValueError on an unparsable item."""
    spec = re.sub(r"\s+", "", spec)
    items = []
    for item in (part for part in spec.split(",") if part):
        match = ITEM.match(item)
        if not match:
            raise ValueError(item)
        size = int(match.group(1)) * (1024 if match.group(2) in "Mm" else 1)
        items.append((size, match.group(3)))
    return items


def read_value(text):
    """Accept a raw spec, a PARTITION="..." line, or a whole ota_env.txt."""
    for line in text.splitlines():
        match = re.match(r'^\s*PARTITION\s*=\s*"?([^"]*)"?\s*;?\s*$', line)
        if match:
            return match.group(1)
    return text.strip()


def compare(board_spec, package_spec):
    result = {"match": False, "board": None, "package": None, "differences": []}
    for side, spec in (("board", board_spec), ("package", package_spec)):
        try:
            normalize(spec)
        except ValueError as error:
            result["error"] = f"unparsable item: {error}"
            result["side"] = side
            return result
    board, package = normalize(board_spec), normalize(package_spec)
    result["board"] = ",".join(f"{s}K({n})" for s, n in board)
    result["package"] = ",".join(f"{s}K({n})" for s, n in package)
    result["match"] = board == package
    if result["match"]:
        return result
    board_names = [n for _, n in board]
    package_names = [n for _, n in package]
    for name in package_names:
        if name not in board_names:
            result["differences"].append({"kind": "missing_on_board", "name": name})
    for name in board_names:
        if name not in package_names:
            result["differences"].append({"kind": "extra_on_board", "name": name})
    board_sizes = dict((n, s) for s, n in board)
    for size, name in package:
        if name in board_sizes and board_sizes[name] != size:
            result["differences"].append({"kind": "size", "name": name,
                                          "board_kib": board_sizes[name], "package_kib": size})
    common = [n for n in package_names if n in board_names]
    if common != [n for n in board_names if n in package_names]:
        result["differences"].append({"kind": "order"})
    if not result["differences"]:
        result["differences"].append({"kind": "duplicate_or_other"})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--board", required=True, help="file with get_part.sh output, or '-' for stdin")
    parser.add_argument("--package", required=True, help="file with PARTITION (ota_env.txt or raw spec)")
    args = parser.parse_args(argv)
    try:
        board_text = sys.stdin.read() if args.board == "-" else Path(args.board).read_text()
        package_text = Path(args.package).read_text()
    except OSError as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    result = compare(board_text.strip(), read_value(package_text))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["match"] else 1


if __name__ == "__main__":
    sys.exit(main())
