#!/usr/bin/env python3
"""Replace one FFS file's contents inside an uncompressed firmware volume.

Usage: ffs-replace.py <rom-in> <rom-out> <file-guid> <donor-ffs-file> [--fv <offset>]

<donor-ffs-file> is a full FFS file (header + body) extracted from another
image, e.g. <dump>/<module>/<section>.ffs built with UEFIExtract "all" mode
or reassembled from header.bin+body.bin of each section.

The target file keeps its original total size: the donor body is padded
with 0xFF (or truncated if larger than the slot). Header and data
checksums are recomputed per EDK2 rules. The FV header is untouched.

Only works on top-level, uncompressed FVs (e.g. the M715q PEI volume at
0xD00000). Use --fv to pin the FV base; otherwise the first FV containing
the GUID is used.
"""
import struct
import sys

FVH_SIG = b'_FVH'
FFS_ATTRIB_LARGE = 0x01
FFS_ATTRIB_CHECKSUM = 0x40  # EFI_FV_FILE_ATTRIB_CHECKSUM


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]

def u24(b, o):
    return b[o] | (b[o+1] << 8) | (b[o+2] << 16)

def u64(b, o):
    return struct.unpack_from('<Q', b, o)[0]

def align8(n):
    return (n + 7) & ~7


def find_fvs(rom):
    """Return [(fv_base, fv_length)] for every _FVH signature found."""
    out, pos = [], rom.find(FVH_SIG)
    while pos != -1:
        base = pos - 0x28  # signature at offset 0x28 of the FV header
        if base >= 0:
            out.append((base, u64(rom, base + 0x20)))
        pos = rom.find(FVH_SIG, pos + 1)
    return out


def iter_ffs(rom, fv_base):
    fv_len = u64(rom, fv_base + 0x20)
    hdr_len = u16(rom, fv_base + 0x30)
    off = fv_base + hdr_len
    end = fv_base + fv_len
    while off < end - 4:
        size = u24(rom, off + 0x14)
        attrs = rom[off + 0x13]
        hdr = 24
        if attrs & FFS_ATTRIB_LARGE:
            size = u64(rom, off + 0x18)
            hdr = 32
        if size == 0:
            break
        yield off, hdr, size, rom[off:off+16]
        off = align8(off + size)


def recompute_checksums(buf, hdr_len):
    """buf = full FFS file. Recompute header and (if enabled) data checksum."""
    h = bytearray(buf[:hdr_len])
    state = h[0x17]
    h[0x17] = 0
    h[0x10] = 0
    h[0x11] = 0
    s = sum(h) & 0xff
    h[0x10] = (0x100 - s) & 0xff
    h[0x17] = state
    attrs = h[0x13]
    if attrs & FFS_ATTRIB_CHECKSUM:
        s = sum(buf[hdr_len:]) & 0xff
        h[0x11] = (0x100 - s) & 0xff
    else:
        h[0x11] = 0xAA  # standard "not used" marker
    return bytes(h) + buf[hdr_len:]


def main():
    args = sys.argv[1:]
    fv_pin = None
    if '--fv' in args:
        i = args.index('--fv')
        fv_pin = int(args[i+1], 0)
        del args[i:i+2]
    if len(args) != 4:
        print(__doc__)
        return 2
    rom_in, rom_out, guid_s, donor_path = args
    import uuid
    guid = uuid.UUID(guid_s).bytes_le
    rom = bytearray(open(rom_in, 'rb').read())
    donor = open(donor_path, 'rb').read()

    target = None
    for base, length in find_fvs(rom):
        if fv_pin is not None and base != fv_pin:
            continue
        for off, hdr, size, g in iter_ffs(rom, base):
            if g == guid:
                target = (base, off, hdr, size)
                break
        if target:
            break
    if not target:
        print(f"GUID {guid_s} not found in any uncompressed FV")
        return 1
    base, off, hdr, size = target
    old = bytes(rom[off:off+size])
    d_hdr = 24 if not (donor[0x13] & FFS_ATTRIB_LARGE) else 32
    d_body = donor[d_hdr:]
    body_len = size - hdr
    if len(d_body) > body_len:
        print(f"donor body {len(d_body):#x} > slot {body_len:#x}: would truncate; aborting")
        return 1
    new_body = d_body + b'\xff' * (body_len - len(d_body))
    new_file = old[:hdr] + new_body
    new_file = recompute_checksums(new_file, hdr)
    rom[off:off+size] = new_file
    open(rom_out, 'wb').write(rom)
    print(f"FV {base:#x}: replaced file at {off:#x} ({size:#x} bytes), "
          f"donor body {len(d_body):#x} padded to {body_len:#x}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
