#!/usr/bin/env python3
"""Interpret AXHELIX OTA A/B state captured from a board. Read-only, offline.

Inputs are the text printed on the board by:
  bcb -d /dev/link/misc -d /dev/link/misc_bak -p stage     -> --stage
  bcb -d /dev/link/misc -d /dev/link/misc_bak -p status    -> --status
  cat /proc/ax_proc/hwinfo/boot-slot                       -> --boot-slot
  abc -d /dev/link/misc -d /dev/link/misc_bak -p           -> --abc     (optional)
  cat /sys/bus/platform/drivers/ax_hwinfo/soc:hwinfo/romcode_boot_info -> --romcode (optional)

Each option takes a file path, or literal text when prefixed with "text:".
The output separates three things that must not be mixed: the OTA stage/status
kept in the BCB, the A/B slot metadata, and the slot that actually booted.
"predicted_ota_check" follows the branch order of the SDK script
third-party/swupdate/package/tools/ota_check.lua; it is a reading aid for that
script version, not an observation. Re-check it against the target SDK source.

Exit codes: 0 parsed, 2 usage or unparsable input.
"""
import argparse
import json
import re
import sys
from pathlib import Path

SLOTS = ("A", "B")


def load(value):
    if value is None:
        return None
    if value.startswith("text:"):
        return value[5:]
    return Path(value).read_text()


def bcb_field(text, field):
    """Accept `<field>: "<value>"` (bcb -p), `<field>: <value>`, or the bare value."""
    text = (text or "").strip()
    for pattern in (rf'^\s*{field}\s*:\s*"(.*)"\s*$', rf"^\s*{field}\s*:\s*(\S*)\s*$"):
        match = re.search(pattern, text, re.M)
        if match:
            return match.group(1)
    return text


def parse_status(raw):
    if raw is None or raw == "":
        return None
    parts = raw.split(":")
    if len(parts) < 5 or not all(re.fullmatch(r"-?\d+", p) for p in parts[:5]):
        raise ValueError(f"status is not state:slot:sync:enable_resume:enable_sync: {raw!r}")
    state, slot, sync, resume, sync_enable = (int(p) for p in parts[:5])
    return {
        "raw": raw,
        "state": state,
        "state_meaning": {1: "installed or copied; waiting for first-boot check",
                          2: "install or copy in progress (interrupted if seen at boot)",
                          3: "failure or fallback handling"}.get(state, "unexpected value; ota_check treats it as an interruption"),
        "slot_index": slot,
        "target_slot": SLOTS[slot] if slot in (0, 1) else None,
        "sync": sync,
        "sync_meaning": {0: "no content copy started", 1: "copy after successful check (SYNC)",
                         2: "recovery copy after failure (RESUME)"}.get(sync, "unexpected value"),
        "enable_resume": resume == 1,
        "enable_sync": sync_enable == 1,
        "note": "enable_resume is failure-recovery copying between slots, not download resume",
    }


def parse_boot_slot(text):
    match = re.search(r"Boot Slot:\s*([AB])\b", text or "")
    return match.group(1) if match else None


def parse_abc(text):
    if not text:
        return None
    blocks, current = {}, None
    for line in text.splitlines():
        header = re.match(r"^\s*Slot ([AB]):\s*$", line)
        if header:
            current = blocks.setdefault(header.group(1), {})
            continue
        field = re.match(r"^\s*([A-Za-z ]+?):\s*(-?\d+)\s*$", line)
        if field and current is not None:
            current[field.group(1)] = int(field.group(2))
    slots = {}
    for name, values in blocks.items():
        priority, tries = values.get("Priority"), values.get("Tries Remaining")
        slots[name] = {
            "priority": priority,
            "tries_remaining": tries,
            "successful": values.get("Successful Boot") == 1,
            # Same rule as `abc -b`: priority != 0 && tries_remaining != 0
            "bootable": None if priority is None or tries is None else (priority != 0 and tries != 0),
        }
    if not slots:
        raise ValueError("abc output has no 'Slot X:' blocks")
    return slots


def parse_romcode(text):
    if not text or not text.strip():
        return None
    value = int(text.strip(), 0)
    return {"raw": value, "slot": SLOTS[value & 1], "state_bit": (value >> 1) & 1}


def predict(in_ota, status, current, romcode_slot, abc):
    """Follow the branch order of ota_check.lua for this snapshot."""
    if current is None:
        return {"branch": "unknown", "action": "boot slot unknown; cannot predict"}
    if romcode_slot and romcode_slot != current:
        return {"branch": "romcode_mismatch",
                "action": "align RomCode boot info to the booted slot, then reboot (runs before the stage check)"}
    if not in_ota:
        return {"branch": "not_in_ota",
                "action": "ota_check exits 0; S20abc runs earlier in boot and has already marked the booted slot successful"}
    if status is None:
        return {"branch": "status_unparsable",
                "action": "ota_check raises an error and exits non-zero without reboot; collect logs before any change"}
    state, target = status["state"], status["target_slot"]
    other = "B" if current == "A" else "A"
    from_target = romcode_slot == target if romcode_slot else current == target
    if state == 3:
        if from_target:
            return {"branch": "state3_on_target", "action": f"mark booted slot {current} unbootable, reboot"}
        if status["sync"] == 1:
            sub = "report: OTA succeeded but sync copy failed; clear BCB"
        elif status["sync"] == 2:
            sub = "report: recovery copy failed; clear BCB"
        elif status["enable_resume"]:
            sub = (f"mark {other} unbootable, set status 2:{SLOTS.index(other)}:2, copy {current}->{other}; "
                   f"on success mark {other} active, state=1, reboot")
        else:
            sub = "report: recovery not enabled; clear BCB"
        return {"branch": "state3_on_old_slot", "action": f"mark {other} unbootable; {sub}"}
    if state == 1:
        if not from_target:
            bootable = (abc or {}).get(target, {}).get("bootable")
            if bootable is True:
                return {"branch": "state1_target_bootable", "action": f"point RomCode at {target}, reboot"}
            if bootable is False:
                return {"branch": "state1_target_unbootable", "action": f"set state=3, mark {other} unbootable, reboot"}
            return {"branch": "state1_not_on_target", "action": f"depends on `abc -b` for {target}; pass --abc"}
        if status["sync"] in (1, 2):
            done = "sync finished" if status["sync"] == 1 else "recovery finished"
            after = f"report {done}; clear BCB"
        elif status["enable_sync"]:
            after = f"mark {other} unbootable, set status 2:{SLOTS.index(other)}:1, copy {current}->{other}, then reboot"
        else:
            after = "sync not enabled; clear BCB"
        return {"branch": "state1_on_target",
                "action": (f"run first-boot test; pass -> mark {current} successful (abc -m -F 1) and {after}; "
                           f"fail -> state=3, mark {current} unbootable, reboot")}
    return {"branch": "interrupted", "action": f"set state=3, point RomCode at {current}, reboot"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--boot-slot", required=True)
    parser.add_argument("--abc")
    parser.add_argument("--romcode")
    args = parser.parse_args(argv)
    try:
        stage = bcb_field(load(args.stage), "stage")
        status_raw = bcb_field(load(args.status), "status")
        current = parse_boot_slot(load(args.boot_slot))
        abc = parse_abc(load(args.abc))
        romcode = parse_romcode(load(args.romcode))
        in_ota = stage == "OTA"
        try:
            status = parse_status(status_raw)
        except ValueError:
            if not in_ota:
                raise
            status = None
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    report = {
        "bcb": {"stage": stage, "in_ota": in_ota, "status": status},
        "booted_slot": current,
        "romcode": romcode,
        "ab_metadata": abc,
        "booted_from_target": None if status is None or current is None else current == status["target_slot"],
        "predicted_ota_check": predict(in_ota, status, current, romcode["slot"] if romcode else None, abc),
        "warnings": [],
    }
    if current is None:
        report["warnings"].append("boot-slot not parsed; the kernel prints 'Boot Slot: A|B' and defaults to A when the DT property is missing")
    if abc and current in abc and not in_ota and not abc[current]["successful"]:
        report["warnings"].append(f"booted slot {current} is not marked successful outside OTA")
    if in_ota and status and status["state"] == 1 and current == status["target_slot"]:
        report["warnings"].append("state=1 on the target slot means the first-boot check has not completed; this is not success")
    if in_ota and status and status["state"] == 1 and current != status["target_slot"]:
        report["warnings"].append(
            "state=1 while running the old slot: if this was captured after installation and before reboot, the "
            "installation is waiting for a reboot into the target slot; the prediction applies only to a boot that "
            "still lands on the old slot")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
