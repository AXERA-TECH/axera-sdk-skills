#!/usr/bin/env python3
"""Read-only inspection of an SWUpdate .swu package produced by the AXHELIX SDK.

Checks: cpio newc structure, sw-description first, signature file present,
no unexpanded @@VAR@@ placeholders, every referenced artifact present and its
sha256 equal to the value in sw-description, and A/B symmetry of each software set
(the same device and offset in both A and B is an error; other unpaired devices are
warnings to review).
With --pubkey (board public.pem, SubjectPublicKeyInfo PEM) it also runs
`openssl dgst -sha256 -verify` on sw-description, matching the SDK RSA signing.
With --hwrevision (board /etc/hwrevision) it matches the revision field against
hardware-compatibility like SWUpdate hwid_match (literal, or "#RE:" regex).
With --env (ota_env.txt of the build) it warns when a target slot does not write
every A/B partition in PARTITION (plus spl when SPL_B_OFFSET is not 0) and when
VERSION differs from the package version.

It does not decompress payloads, apply rdiff deltas, check the board layout or
write anything except temporary verification inputs for openssl.

Exit codes: 0 no error found, 1 an error was found, 2 usage or unreadable input.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

TRAILER = "TRAILER!!!"
KEEP = {"sw-description", "sw-description.sig"}


# ---------------------------------------------------------------- cpio newc
def read_cpio(path):
    """Yield (name, size, sha256, data_or_None) for each member, streaming."""
    with open(path, "rb") as stream:
        while True:
            header = stream.read(110)
            if not header:
                raise ValueError("missing cpio trailer")
            if len(header) < 110 or header[:6] not in (b"070701", b"070702"):
                raise ValueError("not a cpio newc archive")
            fields = [int(header[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
            size, namesize = fields[6], fields[11]
            name = stream.read(namesize).rstrip(b"\0").decode("utf-8", "replace")
            stream.read((4 - (110 + namesize) % 4) % 4)
            if name == TRAILER:
                return
            digest = hashlib.sha256()
            keep = bytearray() if name in KEEP else None
            remaining = size
            while remaining:
                chunk = stream.read(min(remaining, 1 << 20))
                if not chunk:
                    raise ValueError(f"truncated member: {name}")
                digest.update(chunk)
                if keep is not None:
                    keep.extend(chunk)
                remaining -= len(chunk)
            stream.read((4 - size % 4) % 4)
            yield name, size, digest.hexdigest(), (bytes(keep) if keep is not None else None)


# ---------------------------------------------------------------- libconfig
TOKEN = re.compile(r'''
    (?P<ws>\s+|\#[^\n]*|//[^\n]*|/\*.*?\*/)
  | (?P<str>"(?:[^"\\]|\\.)*")
  | (?P<num>[-+]?(?:0[xX][0-9a-fA-F]+|\d+\.\d*(?:[eE][-+]?\d+)?|\d+(?:[eE][-+]?\d+)?)L{0,2})
  | (?P<name>[A-Za-z*][-A-Za-z0-9_*]*)
  | (?P<punct>[=:;,{}()\[\]])
''', re.S | re.X)


def tokenize(text):
    pos, tokens = 0, []
    while pos < len(text):
        match = TOKEN.match(text, pos)
        if not match:
            raise ValueError(f"libconfig syntax error at offset {pos}")
        pos = match.end()
        kind = match.lastgroup
        if kind != "ws":
            tokens.append((kind, match.group()))
    return tokens


ESCAPES = {"\\": "\\", '"': '"', "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def unescape(body):
    """Decode libconfig string escapes: \\\\ \\" \\f \\n \\r \\t \\xNN."""
    def replace(match: "re.Match[str]") -> str:
        code = match.group(1) or ""
        if code.startswith("x"):
            return chr(int(code[1:], 16))
        return ESCAPES.get(code, code)
    return re.sub(r"\\(x[0-9a-fA-F]{2}|.)", replace, body)


class Parser:
    def __init__(self, text):
        self.tokens, self.i = tokenize(text), 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else (None, None)

    def take(self, value=None):
        token = self.peek()
        if token[0] is None or (value is not None and token[1] != value):
            raise ValueError(f"libconfig: expected {value!r}, got {token[1]!r}")
        self.i += 1
        return token

    def settings(self, end):
        group = {}
        while self.peek()[1] != end:
            kind, name = self.take()
            if kind != "name":
                raise ValueError(f"libconfig: setting name expected, got {name!r}")
            if self.peek()[1] not in ("=", ":"):
                raise ValueError(f"libconfig: '=' or ':' expected after {name}")
            self.i += 1
            group[name] = self.value()
            if self.peek()[1] in (";", ","):
                self.i += 1
        return group

    def value(self):
        kind, text = self.peek()
        if text == "{":
            self.take("{")
            group = self.settings("}")
            self.take("}")
            return group
        if text in ("(", "["):
            close = ")" if text == "(" else "]"
            self.take(text)
            items = []
            while self.peek()[1] != close:
                items.append(self.value())
                if self.peek()[1] == ",":
                    self.i += 1
            self.take(close)
            return items
        if kind == "str":
            parts = []
            while self.peek()[0] == "str":
                parts.append(unescape(self.take()[1][1:-1]))
            return "".join(parts)
        if kind == "num":
            self.i += 1
            raw = text.rstrip("L")
            return int(raw, 0) if re.fullmatch(r"[-+]?(0[xX][0-9a-fA-F]+|\d+)", raw) else float(raw)
        if kind == "name" and text.lower() in ("true", "false"):
            self.i += 1
            return text.lower() == "true"
        raise ValueError(f"libconfig: unexpected token {text!r}")


def parse_libconfig(text):
    parser = Parser(text)
    result = parser.settings(None)
    if parser.peek()[0] is not None:
        raise ValueError("libconfig: trailing tokens")
    return result


# ---------------------------------------------------------------- checks
SECTIONS = ("images", "files", "scripts")


def find_slots(node, path=()):
    """Yield (path, group) for groups that directly hold images/files/scripts."""
    if isinstance(node, dict):
        if any(isinstance(node.get(key), list) for key in SECTIONS):
            yield path, node
        for key, value in node.items():
            if key not in SECTIONS:
                yield from find_slots(value, path + (key,))


def entry_key(entry):
    return (entry.get("filename"), entry.get("type"))


def symmetry(set_name, a, b):
    """Return (errors, notes) for one A/B pair of a software set."""
    errors, notes = [], []
    for section in SECTIONS:
        left = [e for e in a.get(section, []) if isinstance(e, dict)]
        right = [e for e in b.get(section, []) if isinstance(e, dict)]
        if [entry_key(e) for e in left] != [entry_key(e) for e in right]:
            notes.append({"set": set_name, "section": section, "kind": "filename_or_type_differs",
                          "A": [entry_key(e) for e in left], "B": [entry_key(e) for e in right]})
            continue
        for x, y in zip(left, right):
            dx, dy = x.get("device"), y.get("device")
            if dx and dy and dx == dy and x.get("offset") == y.get("offset"):
                # Both target slots write the same place: one of them overwrites the running slot.
                errors.append(f"{set_name}.{section}: {x.get('filename')} writes {dx} in both A and B")
            elif dx and dy and dy != dx + "_b":
                notes.append({"set": set_name, "section": section, "kind": "device_not_paired",
                              "filename": x.get("filename"), "A": dx, "B": dy})
            for entry, other, slot in ((x, y, "A"), (y, x, "B")):
                base = (entry.get("properties") or {}).get("rdiffbase")
                if "rdiff" in str(entry.get("type", "")):
                    base = base[0] if isinstance(base, list) and base else base
                    if base != other.get("device"):
                        notes.append({"set": set_name, "slot": slot, "kind": "rdiffbase_not_other_slot",
                                      "filename": entry.get("filename"), "rdiffbase": base,
                                      "expected": other.get("device")})
    return errors, notes


HWID_REGEXP_PREFIX = "#RE:"


def read_hwrevision(text):
    """Return (board, revision) like SWUpdate get_hw_revision: the first two whitespace fields."""
    fields = text.split()
    if len(fields) < 2:
        raise ValueError("hwrevision needs '<board> <revision>'")
    return fields[0], fields[1]


def hw_compatible(revision, allowed):
    """SWUpdate hwid_match: literal equality, or unanchored regex after '#RE:'."""
    for item in allowed:
        item = str(item)
        if item.startswith(HWID_REGEXP_PREFIX):
            try:
                if re.search(item[len(HWID_REGEXP_PREFIX):], revision):
                    return item
            except re.error:
                continue
        elif item == revision:
            return item
    return None


def read_env(text):
    """Parse KEY="value" lines of ota_env.txt."""
    env = {}
    for line in text.splitlines():
        match = re.match(r'^\s*([A-Z_][A-Z0-9_]*)\s*=\s*"?([^"]*)"?\s*$', line)
        if match:
            env[match.group(1)] = match.group(2)
    return env


def slot_partitions(env):
    """Base names that have a <name>_b partner in PARTITION, plus spl for Alt Boot."""
    names = re.findall(r"\(([^)]+)\)", env.get("PARTITION", ""))
    bases = [n for n in names if n + "_b" in names]
    if env.get("SPL_B_OFFSET", "0") not in ("", "0") and "spl" not in bases:
        bases.insert(0, "spl")
    return bases


def check_coverage(report, software, env):
    bases = slot_partitions(env)
    report["env_slot_partitions"] = bases
    if not bases:
        report["warnings"].append("ota_env.txt has no A/B partition pairs in PARTITION")
    for slot_path, group in find_slots(software):
        if not slot_path or slot_path[-1] not in ("A", "B"):
            continue
        suffix = "" if slot_path[-1] == "A" else "_b"
        written = {e.get("device") for section in ("images", "files")
                   for e in group.get(section, []) if isinstance(e, dict)}
        missing = [b for b in bases if f"/dev/link/ota_{b}{suffix}" not in written]
        if missing:
            report["warnings"].append({"kind": "slot_partition_not_written", "slot": ".".join(slot_path),
                                       "missing": missing})
    env_version = env.get("VERSION", "").split("_")[0]
    if env_version and report.get("version") != env_version:
        report["warnings"].append({"kind": "version_differs_from_env", "package": report.get("version"),
                                   "env": env_version})


def inspect(path, pubkey=None, hwrevision=None, env=None):
    report = {"path": path, "members": [], "errors": [], "warnings": [], "signature": None}
    members, kept = {}, {}
    for name, size, digest, data in read_cpio(path):
        report["members"].append({"name": name, "size": size, "sha256": digest})
        members[name] = digest
        if data is not None:
            kept[name] = data
    names = [m["name"] for m in report["members"]]
    if not names or names[0] != "sw-description":
        report["errors"].append("sw-description is not the first member")
    if "sw-description" not in kept:
        return report
    if "sw-description.sig" not in kept:
        report["errors"].append("sw-description.sig missing: package is not signed")
    elif len(names) < 2 or names[1] != "sw-description.sig":
        report["warnings"].append("sw-description.sig is not the second member")
    text = kept["sw-description"].decode("utf-8", "replace")
    for placeholder in sorted(set(re.findall(r"@@\w+@@", text))):
        report["errors"].append(f"unexpanded placeholder {placeholder}")
    try:
        conf = parse_libconfig(text)
    except ValueError as error:
        report["errors"].append(str(error))
        return report
    software = conf.get("software", {})
    report["version"] = software.get("version")
    report["reboot"] = software.get("reboot")
    report["hardware_compatibility"] = software.get("hardware-compatibility")
    allowed = report["hardware_compatibility"]
    if not isinstance(allowed, list) or not allowed:
        # The SDK defconfig enables HW_COMPATIBILITY; SWUpdate then rejects the package.
        report["errors"].append("hardware-compatibility missing or empty")
    elif hwrevision is not None:
        board, revision = hwrevision
        matched = hw_compatible(revision, allowed)
        report["hwrevision"] = {"board": board, "revision": revision, "matched": matched}
        if matched is None:
            report["errors"].append(f"board revision {revision!r} not in hardware-compatibility {allowed}")
    slots = {}
    for slot_path, group in find_slots(software):
        label = ".".join(slot_path)
        slots[label] = {}
        for section in SECTIONS:
            entries = [e for e in group.get(section, []) if isinstance(e, dict)]
            slots[label][section] = [{k: e.get(k) for k in ("filename", "type", "device", "path", "offset", "compressed")
                                      if k in e} for e in entries]
            for entry in entries:
                filename = entry.get("filename")
                if not filename:
                    continue
                if filename not in members:
                    report["errors"].append(f"{label}.{section}: artifact {filename} not in package")
                elif entry.get("sha256") and entry["sha256"] != members[filename]:
                    report["errors"].append(f"{label}.{section}: sha256 mismatch for {filename}")
                elif not entry.get("sha256"):
                    report["warnings"].append(f"{label}.{section}: {filename} has no sha256")
    report["slots"] = slots
    pairs = {}
    for slot_path, group in find_slots(software):
        if slot_path and slot_path[-1] in ("A", "B"):
            pairs.setdefault(".".join(slot_path[:-1]), {})[slot_path[-1]] = group
    for set_name, pair in pairs.items():
        if set(pair) == {"A", "B"}:
            errors, notes = symmetry(set_name, pair["A"], pair["B"])
            report["errors"].extend(errors)
            report["warnings"].extend(notes)
        else:
            report["warnings"].append({"set": set_name, "kind": "only_one_slot", "slots": sorted(pair)})
    if env is not None:
        check_coverage(report, software, env)
    if pubkey and "sw-description.sig" in kept:
        report["signature"] = verify(kept["sw-description"], kept["sw-description.sig"], pubkey)
        if report["signature"]["key_loaded"] is False:
            report["errors"].append("public key could not be loaded (need BEGIN PUBLIC KEY)")
        elif report["signature"]["verified"] is False:
            report["errors"].append("signature verification failed with the given public key")
    return report


def verify(description, signature, pubkey):
    openssl = shutil.which("openssl")
    if not openssl:
        return {"verified": None, "key_loaded": None, "detail": "openssl not found"}
    try:
        with open(pubkey, "rb") as handle:
            pem = handle.read().strip()
    except OSError as error:
        return {"verified": None, "key_loaded": False, "detail": [str(error)]}

    # Some OpenSSL versions accept PKCS#1 here too. Require the board's SPKI envelope.
    if not re.fullmatch(rb"-----BEGIN PUBLIC KEY-----\r?\n[A-Za-z0-9+/=\s]+\n-----END PUBLIC KEY-----", pem):
        return {"verified": None, "key_loaded": False,
                "detail": ["expected a SubjectPublicKeyInfo PEM (BEGIN PUBLIC KEY) from the board"]}
    probe = subprocess.run([openssl, "pkey", "-pubin", "-inform", "PEM", "-pubout"],
                           input=pem, capture_output=True)
    if probe.returncode != 0:
        return {"verified": None, "key_loaded": False, "detail": ["invalid SubjectPublicKeyInfo public key"]}
    with tempfile.TemporaryDirectory() as work:
        parsed_key = os.path.join(work, "public.pem")
        with open(parsed_key, "wb") as handle:
            handle.write(probe.stdout)
        desc, sig = os.path.join(work, "sw-description"), os.path.join(work, "sw-description.sig")
        with open(desc, "wb") as handle:
            handle.write(description)
        with open(sig, "wb") as handle:
            handle.write(signature)
        proc = subprocess.run([openssl, "dgst", "-sha256", "-verify", parsed_key, "-signature", sig, desc],
                              capture_output=True, text=True)
    detail = (proc.stdout + proc.stderr).strip().splitlines()
    return {"verified": proc.returncode == 0, "key_loaded": True, "detail": detail[:3]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("swu")
    parser.add_argument("--pubkey", help="board public.pem (BEGIN PUBLIC KEY) to verify sw-description.sig")
    parser.add_argument("--hwrevision", help="file with the board /etc/hwrevision content ('<board> <revision>')")
    parser.add_argument("--env", help="ota_env.txt of the build that produced the package")
    parser.add_argument("--members", action="store_true", help="include every cpio member in the output")
    args = parser.parse_args(argv)
    try:
        hwrevision = read_hwrevision(open(args.hwrevision).read()) if args.hwrevision else None
        env = read_env(open(args.env).read()) if args.env else None
        report = inspect(args.swu, args.pubkey, hwrevision, env)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    if not args.members:
        report["member_count"] = len(report.pop("members"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
