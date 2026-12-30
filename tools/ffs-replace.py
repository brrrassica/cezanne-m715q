#!/usr/bin/env python3
"""Replace one FFS file's contents inside a firmware volume.

Usage: ffs-replace.py <rom-in> <rom-out> <file-guid> <donor-ffs-file> [--fv <offset>]

<donor-ffs-file> is a full FFS file (header + body) extracted from another
image, e.g. <dump>/<module>/<section>.ffs built with UEFIExtract "all" mode
or reassembled from header.bin+body.bin of each section.

The target file keeps its original total size: the donor body is padded
with 0xFF (or truncated if larger than the slot). Header and data
checksums are recomputed per EDK2 rules. The FV header is untouched.

Works on top-level uncompressed FVs (e.g. the M715q PEI volume at
0xD00000) and, as a fallback, inside LZMA-compressed GUID-defined sections
(e.g. the M715q DXE volume). Use --fv to pin the FV base; otherwise the
first FV containing the GUID is used.

For compressed volumes the whole LZMA payload is decompressed, patched and
recompressed, then padded with 0xFF back to the original section size. The
enclosing section/FFS sizes are therefore unchanged (the EDK2 LZMA decoder
stops after the declared uncompressed size, ignoring trailing padding).
"""
import lzma
import struct
import sys
import uuid

FVH_SIG = b'_FVH'
LZMA_GUID = uuid.UUID('EE4E5898-3914-4259-9D6E-DC7BD79403CF').bytes_le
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
    end = min(fv_base + fv_len, len(rom))
    while off + 24 <= end:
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


def replace_ffs(buf, guid, donor, fv_pin=None):
    """Replace the FFS file `guid` in `buf`.

    Returns (new_buf, message) on success, (None, message) on a size-overflow
    failure, or None if the GUID was not found. Callers must test the tuple
    (e.g. `if res is not None:`) and then `res[0]`, not plain truthiness.
    """
    for base, length in find_fvs(buf):
        if fv_pin is not None and base != fv_pin:
            continue
        for off, hdr, size, g in iter_ffs(buf, base):
            if g != guid:
                continue
            old = bytes(buf[off:off+size])
            d_hdr = 24 if not (donor[0x13] & FFS_ATTRIB_LARGE) else 32
            d_body = donor[d_hdr:]
            body_len = size - hdr
            if len(d_body) > body_len:
                return None, (f"donor body {len(d_body):#x} > slot "
                              f"{body_len:#x}: would truncate; aborting")
            new_body = d_body + b'\xff' * (body_len - len(d_body))
            new_file = recompute_checksums(old[:hdr] + new_body, hdr)
            out = bytearray(buf)
            out[off:off+size] = new_file
            return out, (f"FV {base:#x}: replaced file at {off:#x} "
                         f"({size:#x} bytes), donor body {len(d_body):#x} "
                         f"padded to {body_len:#x}")
    return None


def _lzma_decompress(body):
    """UEFI LZMA: 5-byte props (props + dict) + 8-byte size, raw LZMA1."""
    prop = body[0]
    dict_size = int.from_bytes(body[1:5], 'little')
    usize = int.from_bytes(body[5:13], 'little')
    lc = prop % 9
    rest = prop // 9
    lp, pb = rest % 5, rest // 5
    filt = [{'id': lzma.FILTER_LZMA1, 'dict_size': dict_size,
             'lc': lc, 'lp': lp, 'pb': pb}]
    d = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=filt)
    data = d.decompress(body[13:])
    if not d.eof and not d.needs_input:
        data += d.decompress(b'')
    data = data[:usize]
    if len(data) != usize:
        raise ValueError(f"LZMA short decode {len(data):#x} != {usize:#x}")
    return data, filt


def _lzma_compress(data, filt, slot=None):
    """Recompress `data`. With `slot`, pad with 0xFF to exactly `slot` bytes;
    with slot=None, return the unpadded header+stream (shrunk section)."""
    filt = [dict(f, preset=9 | lzma.PRESET_EXTREME) for f in filt]
    comp = lzma.compress(data, format=lzma.FORMAT_RAW, filters=filt)
    props = (filt[0]['pb'] * 5 + filt[0]['lp']) * 9 + filt[0]['lc']
    header = (bytes([props]) + filt[0]['dict_size'].to_bytes(4, 'little')
              + len(data).to_bytes(8, 'little'))
    if slot is None:
        return header + comp
    if len(header) + len(comp) > slot:
        return None
    return header + comp + b'\xff' * (slot - len(header) - len(comp))


def replace_in_lzma(rom, guid, donor):
    """Patch `guid` inside the first LZMA-compressed FV that contains it."""
    pos = rom.find(LZMA_GUID)
    while pos != -1:
        base = pos - 4
        size = u24(rom, base)
        if rom[base + 3] == 0x02 and size > 0x18:
            body = bytes(rom[base + 0x18:base + size])
            try:
                data, filt = _lzma_decompress(body)
            except (ValueError, lzma.LZMAError):
                pos = rom.find(LZMA_GUID, pos + 1)
                continue
            res = replace_ffs(bytearray(data), guid, donor)
            if res is not None:
                new_data, msg = res
                if new_data is None:
                    return None, msg
                new_body = _lzma_compress(bytes(new_data), filt, len(body))
                if new_body is None:
                    return None, "recompressed LZMA payload does not fit slot"
                out = bytearray(rom)
                out[base + 0x18:base + size] = new_body
                return out, (f"LZMA section {base:#x} ({size:#x} bytes): {msg}; "
                             f"recompressed payload fits")
        pos = rom.find(LZMA_GUID, pos + 1)
    return None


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

    res = replace_ffs(rom, guid, donor, fv_pin)
    if res is not None and res[0] is not None:
        out, msg = res
    else:
        # Uncompressed pass failed with a message (size overflow) or didn't
        # find the GUID; fall back to the LZMA copy but keep a failure
        # message from the first pass if LZMA finds nothing either.
        uncmp_msg = res[1] if res is not None else None
        out, msg = replace_in_lzma(rom, guid, donor)
        if out is None and msg is None:
            msg = uncmp_msg
    if out is None:
        if msg:
            print(msg)
        else:
            print(f"GUID {guid_s} not found in any FV (uncompressed or LZMA)")
        return 1
    open(rom_out, 'wb').write(out)
    print(msg)
    return 0


if __name__ == '__main__':
    sys.exit(main())
