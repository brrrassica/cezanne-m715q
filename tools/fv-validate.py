#!/usr/bin/env python3
"""Strict structural validation of a firmware volume.

Usage: fv-validate.py <file.fv> [<file.fv> ...]

Checks the FV header (signature, 16-bit header checksum, block map sum ==
FvLength), walks every FFS file (8-byte alignment, bounds, header checksum,
section walk to exactly the file body size, 4-byte section alignment) and
verifies that the free space at the end is all 0xFF.

Exit status 0 if all volumes are valid, 1 otherwise.
"""
import struct
import sys

ERR = []


def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u24(b, o): return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16)
def u64(b, o): return struct.unpack_from('<Q', b, o)[0]


def validate(fv):
    errs = []
    if len(fv) < 0x38 or fv[0x28:0x2C] != b'_FVH':
        return ['no _FVH signature at 0x28']
    hl = u16(fv, 0x30)
    if hl % 2 or hl > len(fv):
        return [f'bad header length {hl:#x}']
    if sum(u16(fv, i) for i in range(0, hl, 2)) & 0xFFFF:
        errs.append('FV header checksum invalid')
    flen = u64(fv, 0x20)
    if flen != len(fv):
        errs.append(f'FvLength {flen:#x} != file length {len(fv):#x}')
    # block map
    p = 0x38
    bs = 0
    while p + 8 <= hl:
        nb, ln = struct.unpack_from('<II', fv, p)
        if nb == 0 and ln == 0:
            break
        bs += nb * ln
        p += 8
    if bs and bs != flen:
        errs.append(f'block map {bs:#x} != FvLength {flen:#x}')
    off = hl
    n = 0
    while off + 24 <= len(fv):
        hdr = fv[off:off + 24]
        if hdr == b'\xff' * 24:
            # free space must run to the end
            if any(b != 0xFF for b in fv[off:]):
                errs.append(f'free space at {off:#x} is not all 0xFF')
            break
        size = u24(hdr, 0x14)
        if size < 24 or off + size > len(fv):
            errs.append(f'file at {off:#x}: bad size {size:#x}')
            break
        if off % 8:
            errs.append(f'file at {off:#x}: unaligned')
        # Per PI spec / EDK2 GenFfs, State (0x17) and Checksum.File (0x11)
        # are excluded from the header checksum (vendor images carry
        # State=0xF8, File=0xAA; ffs-replace.recompute_checksums does the
        # same).
        chk = bytearray(hdr)
        chk[0x17] = 0
        chk[0x11] = 0
        if sum(chk) & 0xFF:
            errs.append(f'file at {off:#x}: header checksum invalid')
        # section walk: pad files (type 0xF0) have no sections
        if hdr[0x12] != 0xF0:
            p = off + 24
            end = off + size
            while p + 4 <= end:
                ssz = u24(fv, p)
                if ssz < 4 or p + ssz > end:
                    errs.append(f'file at {off:#x}: bad section size {ssz:#x} at {p:#x}')
                    break
                if p % 4:
                    errs.append(f'section at {p:#x}: unaligned')
                p += ssz
                p = (p + 3) & ~3
        n += 1
        off = (off + size + 7) & ~7
    return errs, n


def main():
    rc = 0
    for path in sys.argv[1:]:
        fv = open(path, 'rb').read()
        res = validate(fv)
        errs, n = res if isinstance(res, tuple) else (res, 0)
        print(f'{path}: {n} files, {len(errs)} error(s)')
        for e in errs[:20]:
            print('   ', e)
        if errs:
            rc = 1
    return rc


if __name__ == '__main__':
    sys.exit(main())
