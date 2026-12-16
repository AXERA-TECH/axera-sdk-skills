#!/usr/bin/env python3
"""Read AXHELIX 0x400-byte image headers; no signature/trust verification."""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

HEADER_SIZE = 0x400
MAGICS = {
    0x55543322: 'default', 0x444C504C: 'FDL/SPL',
    0x55424F54: 'U-Boot', 0x4B45524E: 'Kernel',
    0x524F5453: 'rootfs', 0x44544253: 'DTB',
}


def inspect(path, offset=0):
    if offset < 0:
        raise ValueError('header offset must be nonnegative')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        stream.seek(0, 2)
        total = stream.tell()
        stream.seek(offset)
        header = stream.read(HEADER_SIZE)
        if len(header) != HEADER_SIZE:
            raise ValueError('incomplete 0x400-byte header at selected offset')
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    fields = struct.unpack_from('<8I', header)
    attr = struct.unpack_from('<I', header, 0x5c)[0]
    bits = 3072 if attr & 1 else 2048
    exponent = header[0x240:0x244]
    public = header[0xc0:0xc0 + bits // 8] + exponent
    calculated = hashlib.sha256(public).digest()
    stored = header[0x3c4:0x3e4]
    issues = []
    if fields[1] not in MAGICS:
        issues.append('unrecognized magic for this SDK layout')
    if fields[3] == 0 or offset + HEADER_SIZE + fields[3] > total:
        issues.append('payload size is zero or extends beyond file')
    if int.from_bytes(exponent, 'little') < 3:
        issues.append('invalid public exponent')
    if calculated != stored:
        issues.append('header public-key hash mismatch')
    return {
        'path': str(path), 'file_bytes': total, 'file_sha256': digest.hexdigest(),
        'header_offset': offset, 'header_bytes': HEADER_SIZE,
        'magic': f'0x{fields[1]:08x}', 'image_type': MAGICS.get(fields[1], 'unknown'),
        'capability': f'0x{fields[2]:08x}', 'payload_bytes': fields[3],
        'ce_firmware_bytes': fields[5], 'ce_firmware_flash_offset': fields[7],
        'security_attr': f'0x{attr:08x}', 'rsa_bits_from_header': bits,
        'software_verify_requested': bool(attr & 2), 'cipher_flag': bool(attr & 4),
        'calculated_pkh_hex': calculated.hex(), 'header_pkh_hex': stored.hex(),
        'header_public_key_hash_matches': calculated == stored,
        'issues': issues,
        'limits': 'No header-checksum, payload-checksum, RSA-signature, decryption, device PKH or BootROM verification.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--offset', type=lambda s: int(s, 0), default=0,
                        help='header byte offset (default: 0; accepts 0x...)')
    args = parser.parse_args()
    try:
        result = inspect(args.image, args.offset)
    except (OSError, ValueError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['issues'] else 0


if __name__ == '__main__':
    sys.exit(main())
