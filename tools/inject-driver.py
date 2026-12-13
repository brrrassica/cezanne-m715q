#!/usr/bin/env python3
"""Inject the smu-power-cap DXE driver into a firmware image.

Usage: inject-driver.py <base-rom> <driver.efi> <out-rom>

Finds the LZMA-compressed DXE volume that contains the SmuServices protocol,
appends a new FFS driver file (DXE_DEPEX on that protocol + PE32 + UI),
rebuilds the volume and recompresses it into the same slot. The FV header is
left untouched (the file goes into existing free space).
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


def build_ffs(efi):
    depex = b'\x02' + SMU_GUID.bytes_le + b'\x08'   # PUSH guid END
    ui = 'SmuPowerCap'.encode('utf-16le') + b'\x00\x00'
    secs = section(0x13, depex) + section(0x10, efi) + section(0x15, ui)
    secs += b'\xff' * ((4 - len(secs) % 4) % 4)
    total = 24 + len(secs)
    hdr = bytearray(24)
    hdr[0:16] = DRIVER_GUID.bytes_le
    hdr[0x12] = 0x07          # EFI_FV_FILETYPE_DRIVER
    hdr[0x13] = 0x00          # no data checksum
    hdr[0x14:0x17] = total.to_bytes(3, 'little')
    hdr[0x17] = 0xF8          # EFI_FILE_DATA_VALID
    hdr[0x10] = 0
    hdr[0x11] = 0xAA
    hdr[0x10] = (-sum(hdr)) & 0xFF
    return bytes(hdr) + secs


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    rom = bytearray(open(sys.argv[1], 'rb').read())
    efi = open(sys.argv[2], 'rb').read()
    out = sys.argv[3]

    pos = rom.find(ffsr.LZMA_GUID)
    while pos != -1:
        base = pos - 4
        size = ffsr.u24(rom, base)
        if rom[base + 3] == 0x02 and size > 0x18:
            body = bytes(rom[base + 0x18:base + size])
            try:
                data, filt = ffsr._lzma_decompress(body)
            except Exception:
                data = None
            if data and SMU_GUID.bytes_le in data:
                break
        pos = rom.find(ffsr.LZMA_GUID, pos + 1)
    else:
        print('DXE volume with SmuServices not found', file=sys.stderr)
        return 1

    fv_base = data.find(b'_FVH') - 0x28
    fv_len = u64(data, fv_base + 0x20)
    fv = bytearray(data[fv_base:fv_base + fv_len])
    tail = data[fv_base + fv_len:]

    last = 0
    for off, hdr, sz, g in ffsr.iter_ffs(fv, 0):
        if bytes(g) != b'\xff' * 16:
            last = max(last, off + sz)
    ins = (last + 7) & ~7
    ffs = build_ffs(efi)
    if ins + len(ffs) > fv_len:
        print(f'no room: need {ins + len(ffs):#x} > {fv_len:#x}', file=sys.stderr)
        return 1
    fv[ins:ins + len(ffs)] = ffs
    fv[ins + len(ffs):] = b'\xff' * (fv_len - ins - len(ffs))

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
    outer_off = OUTER_FV
    outer = bytes(rom[outer_off:outer_off + OUTER_LEN])
    obase = outer.find(b'_FVH') - 0x28
    ofv_len = u64(outer, obase + 0x20)
    ohdr_len = u16(outer, obase + 0x30)
    before, after = [], []
    for off, hdr, sz, g in ffsr.iter_ffs(outer, obase):
        if bytes(g) == b'\xff' * 16:
            continue                     # free space, not a real file
        rel = off - obase
        if rel < file_off - outer_off:
            before.append(bytes(outer[off:off + sz]))
        elif rel > file_off - outer_off:
            after.append(bytes(outer[off:off + sz]))
    old_file = bytearray(rom[file_off:file_off + 0x18])
    new_file_size = 0x18 + new_sec_size
    old_file[0x14:0x17] = new_file_size.to_bytes(3, 'little')
    new_file = ffsr.recompute_checksums(bytes(old_file), 0x18)
    parts = [outer[obase:obase + ohdr_len]] + before + [new_file + new_sec] + after
    blob = b''.join(p + b'\xff' * ((8 - len(p) % 8) % 8) for p in parts)
    if len(blob) > ofv_len:
        print(f'outer FV overflow: {len(blob):#x} > {ofv_len:#x}', file=sys.stderr)
        return 1
    rom[outer_off:outer_off + ofv_len] = blob + b'\xff' * (ofv_len - len(blob))
    open(out, 'wb').write(rom)
    print(f'injected driver {DRIVER_GUID} at FV offset {ins:#x} '
          f'({len(ffs):#x} bytes); LZMA section {base:#x} {size:#x} -> {new_sec_size:#x}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
