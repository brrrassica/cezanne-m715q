#!/usr/bin/env python3
"""Inject the smu-power-cap DXE driver into a firmware image.

Usage: inject-driver.py <base-rom> <driver.efi> <out-rom>
           [--depex smu|true] [--name STR] [--guid UUID]

Finds the LZMA-compressed DXE volume that contains the SmuServices protocol,
appends a new FFS driver file (DXE_DEPEX + PE32 + UI), rebuilds the volume
and recompresses it into the same slot. The FV header is left untouched (the
file goes into existing free space).

--depex true builds a driver with an always-true depex, so it is dispatched
purely in file order (i.e. last, since it is appended at the end).
"""
import importlib.util
import os
import struct
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('ffsr', os.path.join(HERE, 'ffs-replace.py'))
ffsr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ffsr)

OUTER_FV = 0x607000
OUTER_LEN = 0x6F9000
SMU_GUID = uuid.UUID('669ED5B1-49A3-4C59-9D2D-0432AD6CDB61')
# Unique file GUID for the driver (arbitrary but fixed).
DRIVER_GUID = uuid.UUID('A72E5C10-2B7D-4E63-9D41-5F0C8B1A6E42')


def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u64(b, o): return struct.unpack_from('<Q', b, o)[0]


def section(typ, body):
    n = 4 + len(body)
    raw = bytes([n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF, typ]) + body
    return raw + b'\xff' * ((4 - len(raw) % 4) % 4)   # sections are 4-byte aligned


def build_ffs(efi, guid=DRIVER_GUID, name='SmuPowerCap', depex_mode='smu'):
    if depex_mode == 'true':
        depex = b'\x08'                              # always true
    else:
        depex = b'\x02' + SMU_GUID.bytes_le + b'\x08'  # PUSH guid END
    ui = name.encode('utf-16le') + b'\x00\x00'
    secs = section(0x13, depex) + section(0x10, efi) + section(0x15, ui)
    secs += b'\xff' * ((4 - len(secs) % 4) % 4)
    total = 24 + len(secs)
    hdr = bytearray(24)
    hdr[0:16] = guid.bytes_le
    hdr[0x12] = 0x07          # EFI_FV_FILETYPE_DRIVER
    hdr[0x13] = 0x00          # no data checksum
    hdr[0x14:0x17] = total.to_bytes(3, 'little')
    hdr[0x17] = 0xF8          # EFI_FILE_DATA_VALID
    hdr[0x10] = 0
    hdr[0x11] = 0xAA
    # PI spec: State and Checksum.File are excluded from the header checksum
    # (same convention as ffs-replace.recompute_checksums and vendor images).
    hdr[0x17] = 0
    hdr[0x11] = 0
    hdr[0x10] = (-sum(hdr)) & 0xFF
    hdr[0x17] = 0xF8
    hdr[0x11] = 0xAA
    return bytes(hdr) + secs


def main():
    argv = [a for a in sys.argv[1:]]
    opts = {'depex': 'smu', 'name': 'SmuPowerCap', 'guid': None}
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ('--depex', '--name', '--guid') and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 2
        else:
            pos.append(a)
            i += 1
    if len(pos) != 3:
        print(__doc__)
        return 2
    guid = uuid.UUID(opts['guid']) if opts['guid'] else DRIVER_GUID
    rom = bytearray(open(pos[0], 'rb').read())
    efi = open(pos[1], 'rb').read()
    out = pos[2]

    cands = []
    sp = rom.find(ffsr.LZMA_GUID)
    while sp != -1:
        base = sp - 4
        size = ffsr.u24(rom, base)
        if rom[base + 3] == 0x02 and size > 0x18:
            body = bytes(rom[base + 0x18:base + size])
            try:
                data, filt = ffsr._lzma_decompress(body)
            except Exception:
                data = None
            if data:
                if opts['depex'] == 'smu':
                    if SMU_GUID.bytes_le in data:
                        cands.append((len(data), base, size, data, filt))
                elif b'_FVH' in data:
                    cands.append((len(data), base, size, data, filt))
        sp = rom.find(ffsr.LZMA_GUID, sp + 1)
    if not cands:
        which = 'with SmuServices' if opts['depex'] == 'smu' else 'holding an FV'
        print(f'LZMA DXE volume {which} not found', file=sys.stderr)
        return 1
    _, base, size, data, filt = max(cands, key=lambda c: c[0])

    fv_base = data.find(b'_FVH') - 0x28
    fv_len = u64(data, fv_base + 0x20)
    fv = bytearray(data[fv_base:fv_base + fv_len])
    tail = data[fv_base + fv_len:]

    # Space: a --dxe-blank image has its deleted modules replaced by pad
    # files and almost no free space. Split one pad file into
    # pad + our driver + pad, so nothing else moves and the dispatcher still
    # sees a contiguous run of valid FFS files (it stops on raw 0xFF).
    ffs = build_ffs(efi, guid=guid, name=opts['name'], depex_mode=opts['depex'])
    need = (len(ffs) + 7) & ~7
    # Pad the driver file itself to the 8-byte boundary so the trailing pad
    # file's header lands at ins + 24 + need (8-aligned, as the PI FV walk
    # starts the next file at (prev + size + 7) & ~7) and the full psz region
    # is overwritten with no stale bytes left in the slot. The extra 0xFF
    # bytes sit in the alignment gap after the declared file size, which
    # parsers skip.
    ffs += b'\xff' * (need - len(ffs))

    def pad_file(n):
        if n < 24:
            raise ValueError(f'bad pad size {n:#x}')
        h = bytearray(24)
        h[0:16] = b'\xff' * 16
        h[0x12] = 0xF0
        h[0x13] = 0x00
        h[0x14:0x17] = n.to_bytes(3, 'little')
        h[0x17] = 0xF8
        h[0x11] = 0xAA
        h[0x10] = (0xA2 - sum(h)) & 0xFF
        return bytes(h) + b'\xff' * (n - 24)

    pads = []
    first = True
    for off, hdr, sz, g in ffsr.iter_ffs(fv, 0):
        if sz < 24 or off + sz > fv_len:
            break
        if bytes(g) == b'\xff' * 16 and sz >= need + 48:
            if not first:
                pads.append((off, sz))
        first = False
    if not pads:
        print(f'no pad file has room for {need:#x} bytes', file=sys.stderr)
        return 1
    ins, psz = max(pads, key=lambda e: e[1])
    p1 = 24
    p2 = psz - p1 - need
    fv[ins:ins + psz] = pad_file(p1) + ffs + pad_file(p2)

    payload = data[:fv_base] + bytes(fv) + tail

    # Recompress the whole payload, then grow the LZMA section into the
    # outer FV's free space (same approach as transplant.py).
    import lzma
    comp = lzma.compress(payload, format=lzma.FORMAT_RAW,
                         filters=[dict(filt[0], preset=9 | lzma.PRESET_EXTREME)])
    props = (filt[0]['pb'] * 5 + filt[0]['lp']) * 9 + filt[0]['lc']
    lz_header = (bytes([props]) + filt[0]['dict_size'].to_bytes(4, 'little')
                 + len(payload).to_bytes(8, 'little'))
    new_body = lz_header + comp + b'\xff' * 64
    new_sec_size = 0x18 + len(new_body)
    sec_hdr = bytearray(rom[base:base + 0x18])
    sec_hdr[0:3] = new_sec_size.to_bytes(3, 'little')
    new_sec = bytes(sec_hdr) + new_body

    file_off = base - 0x18
    # Locate the outer FV that contains the LZMA file (do not hard-code it:
    # Gen 1 and Gen 2 put it at different offsets).
    enclosing = [(b, l) for b, l in ffsr.find_fvs(rom)
                 if b <= file_off < b + l]
    if not enclosing:
        print(f'no FV encloses LZMA file at {file_off:#x}', file=sys.stderr)
        return 1
    outer_off, _ = max(enclosing, key=lambda e: e[0])
    ofv_len = u64(rom, outer_off + 0x20)
    # Patch the LZMA file in place instead of rebuilding the enclosing FV:
    # file lists in this image can contain trailing/garbage entries, and a
    # full rebuild is unnecessary because the DXE file is followed by free
    # space. Shrinking is harmless; growing is allowed as long as the next
    # FFS file starts after the new end.
    old_total = 0x18 + size
    new_total = 0x18 + new_sec_size
    next_off = None
    for off, hdr, sz, g in ffsr.iter_ffs(rom, outer_off):
        if sz < 24 or off + sz > outer_off + ofv_len:
            break
        if off > file_off:
            next_off = off
            break
    limit = next_off if next_off is not None else outer_off + ofv_len
    if file_off + new_total > limit:
        print(f'no room in outer FV: new end {file_off + new_total:#x} '
              f'> {limit:#x}', file=sys.stderr)
        return 1
    old_file = bytearray(rom[file_off:file_off + 0x18])
    old_file[0x14:0x17] = new_total.to_bytes(3, 'little')
    new_file = ffsr.recompute_checksums(bytes(old_file), 0x18)
    rom[file_off:file_off + 0x18] = new_file
    rom[file_off + 0x18:file_off + new_total] = new_sec
    tail_end = max(file_off + old_total, file_off + new_total)
    rom[file_off + new_total:tail_end] = b'\xff' * (tail_end - (file_off + new_total))
    open(out, 'wb').write(rom)
    print(f'injected driver {guid} at FV offset {ins:#x} '
          f'({need:#x} bytes); LZMA section {base:#x} {size:#x} -> {new_sec_size:#x}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
