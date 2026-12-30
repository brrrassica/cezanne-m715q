#!/usr/bin/env python3
"""Assemble a donor module from a UEFIExtract tree into a full FFS file.

Usage: ffs-assemble.py <donor-dump-root> <module-name> <out.ffs>

Each section (header.bin + body.bin) is concatenated in order and padded to
4 bytes, as required by the FFS section alignment rules. A fresh FFS file
header is built: GUID from the module's info.txt, file type inferred from
the info.txt subtype, size, state 0xF8, and EDK2 header checksum.

The result is a drop-in donor file for tools/ffs-replace.py.
"""
import os
import re
import sys
import uuid

TYPE_BY_SUBTYPE = {
    'SEC': 0x01, 'PEI_CORE': 0x02, 'PEIM': 0x06, 'PEI module': 0x06,
    'DXE_CORE': 0x03, 'DXE driver': 0x07, 'SMM': 0x0A, 'SMM driver': 0x0A,
    'SMM module': 0x0A, 'APPLICATION': 0x09, 'FREEFORM': 0x02,
}


def find_module(root, name):
    pat = re.compile(rf'^\d+ {re.escape(name)}$')
    for dp, dn, fns in os.walk(root):
        for d in dn:
            if pat.match(d):
                p = os.path.join(dp, d)
                if os.path.exists(os.path.join(p, 'info.txt')):
                    return p
    return None


def read_info(mod):
    info = open(os.path.join(mod, 'info.txt'), errors='ignore').read()
    g = re.search(r'File GUID: (\S+)', info)
    s = re.search(r'Subtype: (.*)', info)
    if not s:
        s = re.search(r'Type: (.*)', info)
    return (uuid.UUID(g.group(1)) if g else None,
            (s.group(1) if s else '').strip())


def assemble_module(root, name, ftype=None):
    """Return (ffs_bytes, guid, subtype, ftype) for donor module `name`."""
    mod = find_module(root, name)
    if not mod:
        raise FileNotFoundError(f"module {name!r} not found under {root}")
    return assemble_dir(mod, ftype)


def assemble_dir(mod, ftype=None):
    """Like assemble_module, but `mod` is the module's dump directory.
    Needed when a donor has several modules with the same name (family
    variants distinguished by GUID)."""
    name = os.path.basename(mod)
    guid, subtype = read_info(mod)
    if guid is None:
        raise ValueError(f"no File GUID for {name}")
    if ftype is None:
        ftype = TYPE_BY_SUBTYPE.get(subtype)
        if ftype is None:
            ftype = 0x07 if 'DXE' in subtype else 0x06
    parts = []
    for d in sorted(os.listdir(mod),
                    key=lambda x: int(x.split()[0]) if x.split()[0].isdigit() else 999):
        p = os.path.join(mod, d)
        if not os.path.isdir(p):
            continue
        h = open(os.path.join(p, 'header.bin'), 'rb').read() \
            if os.path.exists(os.path.join(p, 'header.bin')) else b''
        b = open(os.path.join(p, 'body.bin'), 'rb').read() \
            if os.path.exists(os.path.join(p, 'body.bin')) else b''
        sec = h + b
        parts.append(sec + b'\xff' * ((4 - len(sec) % 4) % 4))
    body = b''.join(parts)
    total = 24 + len(body)
    if total > 0xFFFFFF:
        raise ValueError(f"{name}: too large for a small FFS file ({total:#x})")
    hdr = bytearray(24)
    hdr[0:16] = guid.bytes_le
    hdr[0x12] = ftype
    hdr[0x13] = 0x00
    hdr[0x14:0x17] = total.to_bytes(3, 'little')
    hdr[0x17] = 0xF8
    hdr[0x11] = 0xAA  # data checksum not used (attribute bit clear)
    hdr[0x10] = 0
    # PI spec: State and Checksum.File are excluded from the header checksum
    # (same convention as ffs-replace.recompute_checksums and vendor images).
    hdr[0x17] = 0
    hdr[0x11] = 0
    hdr[0x10] = (-sum(hdr)) & 0xFF
    hdr[0x17] = 0xF8
    hdr[0x11] = 0xAA
    return bytes(hdr) + body, guid, subtype, ftype


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    root, name, out_path = sys.argv[1:]
    ffs, guid, subtype, ftype = assemble_module(root, name)
    with open(out_path, 'wb') as f:
        f.write(ffs)
    print(f"{name}: GUID {guid} type {ftype:#x} FFS size {len(ffs):#x} "
          f"({subtype}) -> {out_path}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
