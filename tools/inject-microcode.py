#!/usr/bin/env python3
"""Inject AMD microcode patches into the Gen 1 8 MiB image.

Usage:
  inject-microcode.py <base-rom> <out-rom> <patch-body.bin> [...]

The stock M11KT53A AmdProcessorInitPeim embeds its microcode pointer
table and two family 15h patches inside its own TE image, and a small
callback hands the table pointer and entry count to the loader.  The
loader is CPU/header driven (it matches the patch signature word at
+0x18 and PatchID at +4), so new patches only need:

  * a pointer table with one extra entry for each new patch,
  * the count byte incremented,
  * the callback's table address pointed at the new table,
  * the new table and patch bodies stored in free PEI FV space.

This tool stores the new table and bodies in the PEI FV's trailing pad
file, rewrites that pad as a freeform FFS file (type 0x02, one raw
section) followed by a smaller pad, and patches the three TE fields in
place.  Nothing else in the image moves.
"""
import hashlib
import importlib.util
import os
import struct
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gb = load("gb", "gen1-build.py")
ffsr = gb.ffsr

CPU_INIT_GUID = uuid.UUID("DE3E049C-A218-4891-8658-5FC0FA84C788").bytes_le
TE_SECTION = 0x12
RAW_SECTION = 0x19
FFS_FREEFORM = 0x02
SPI_BASE = 0xFF800000  # runtime = flash offset + SPI_BASE (8 MiB window)

# Offsets inside the AmdProcessorInitPeim TE image (TE start, not file start).
OFF_TABLE = 0x2A304       # stock pointer table: [0xfff27cc4, 0xfff26f74, 0]
OFF_COUNT = 0x2B314       # count byte passed to the loader callback
OFF_IMM = 0x5111A         # imm32 of `movl $table,(%eax)` (c7 00 imm32)


def u24(b, o):
    return b[o] | b[o + 1] << 8 | b[o + 2] << 16


def sections(rom, file_off):
    size = u24(rom, file_off + 0x14)
    p = file_off + 0x18
    end = file_off + size
    while p + 4 <= end:
        sz = u24(rom, p)
        if sz < 4 or p + sz > end:
            break
        yield rom[p + 3], p, sz
        p += sz


def find_te(rom):
    base = 0x680000
    off = base + gb.u16(rom, base + 0x30)
    end = base + 0x180000
    while off + 24 <= end:
        g = rom[off:off + 16]
        sz = u24(rom, off + 0x14)
        if g == b"\xff" * 16 and sz == 0:
            break
        if g == CPU_INIT_GUID:
            for typ, p, s in sections(rom, off):
                if typ == TE_SECTION:
                    te = p + 4
                    if rom[te:te + 2] != b"VZ":
                        raise SystemExit("TE section does not start with VZ")
                    return off, te
            raise SystemExit("AmdProcessorInitPeim has no TE section")
        off = (off + sz + 7) & ~7
    raise SystemExit("AmdProcessorInitPeim not found in PEI FV")


def find_pad(rom):
    """Return (off, size) of the trailing pad file before the VTF."""
    base = 0x680000
    off = base + gb.u16(rom, base + 0x30)
    end = base + 0x180000
    last = None
    while off + 24 <= end:
        g = rom[off:off + 16]
        sz = u24(rom, off + 0x14)
        if g == b"\xff" * 16 and sz == 0:
            break
        if g == b"\xff" * 16:
            last = (off, sz)
        elif rom[off + 0x12] == 0x03:  # VTF
            break
        off = (off + sz + 7) & ~7
    if not last:
        raise SystemExit("no trailing pad file in PEI FV")
    if last[0] + last[1] > base + 0x180000:
        raise SystemExit("pad exceeds PEI FV")
    return last


def raw_ffs(guid, payload):
    """Freeform FFS file (type 0x02) containing one raw section."""
    sec = bytearray(4)
    sec[0:3] = (len(payload) + 4).to_bytes(3, "little")
    sec[3] = RAW_SECTION
    body = bytes(sec) + payload
    total = 24 + len(body)
    hdr = bytearray(24)
    hdr[0:16] = guid
    hdr[0x12] = FFS_FREEFORM
    hdr[0x13] = 0x00  # no data checksum field; hdr[0x11] = 0xAA
    hdr[0x14:0x17] = total.to_bytes(3, "little")
    hdr[0x17] = 0xF8
    hdr[0x11] = 0xAA
    hdr[0x10] = (0xA2 - sum(hdr)) & 0xFF
    return bytes(hdr) + body


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    base_path, out_path, blobs = sys.argv[1], sys.argv[2], sys.argv[3:]
    rom = bytearray(open(base_path, "rb").read())
    if len(rom) != 8 * 1024 * 1024:
        raise SystemExit(f"expected 8 MiB image, got {len(rom):#x}")
    ffs_off, te = find_te(rom)
    pad_off, pad_size = find_pad(rom)

    if rom[te + OFF_COUNT] != 2:
        raise SystemExit(f"unexpected count byte {rom[te + OFF_COUNT]} "
                         "(expected stock 2)")
    table = struct.unpack_from("<3I", rom, te + OFF_TABLE)
    if table[2] != 0 or table[0] != 0xFFF27CC4 or table[1] != 0xFFF26F74:
        raise SystemExit(f"unexpected stock table {[hex(x) for x in table]}")
    if struct.unpack_from("<I", rom, te + OFF_IMM)[0] != 0xFFEF4890:
        raise SystemExit("unexpected stock table immediate")

    blobs = [open(p, "rb").read() for p in blobs]
    for p, b in zip(sys.argv[3:], blobs):
        if len(b) < 0x20 or len(b) % 4:
            raise SystemExit(f"{p}: not a plausible 4-byte-aligned patch")
        sig = struct.unpack_from("<H", b, 0x18)[0]
        print(f"patch {p}: {len(b)} B, signature {sig:#06x}, "
              f"sha256 {hashlib.sha256(b).hexdigest()}")
        if sig == 0:
            raise SystemExit(f"{p}: signature word is zero")

    # New payload: pointer table first, then patch bodies (8-byte aligned
    # start for each blob is nice to have; the loader only needs 4).
    n = 2 + len(blobs)
    table_size = 4 * (n + 1)  # entries + trailing zero
    payload_off = pad_off + 24 + 4
    table_off = payload_off
    blob_offs = []
    cursor = table_off + table_size
    cursor = (cursor + 7) & ~7
    for b in blobs:
        blob_offs.append(cursor)
        cursor = (cursor + len(b) + 7) & ~7
    payload = bytearray(cursor - payload_off)
    entries = [table[0], table[1]]
    for off, b in zip(blob_offs, blobs):
        entries.append((off + SPI_BASE) & 0xFFFFFFFF)
        payload[off - payload_off:off - payload_off + len(b)] = b
    entries.append(0)
    struct.pack_into(f"<{len(entries)}I", payload, 0, *entries)

    # Deterministic GUID derived from the payload hash.
    guid = hashlib.sha256(bytes(payload)).digest()[:16]
    ffs = raw_ffs(guid, bytes(payload))
    ffs_padded = len(ffs) + ((8 - len(ffs) % 8) % 8)
    remain = pad_size - ffs_padded
    if remain < 24:
        raise SystemExit(f"PEI pad too small: need {ffs_padded}, have {pad_size}")
    new_pad = gb.pad_file(remain)
    if len(new_pad) != remain:
        raise SystemExit("internal pad size error")
    rom[pad_off:pad_off + ffs_padded] = ffs + b"\xff" * (ffs_padded - len(ffs))
    rom[pad_off + ffs_padded:pad_off + pad_size] = new_pad

    # Patch the TE image in place.
    struct.pack_into("<I", rom, te + OFF_IMM, (table_off + SPI_BASE) & 0xFFFFFFFF)
    rom[te + OFF_COUNT] = n

    errs = gb.check_volume(bytes(rom), 0x680000, 0x180000)
    if errs:
        raise SystemExit("PEI volume invalid:\n  " + "\n  ".join(errs))
    # Verify the new table and blobs survive intact.
    got = struct.unpack_from(f"<{len(entries)}I", rom, table_off)
    if list(got) != entries:
        raise SystemExit("table verification failed")
    for off, b in zip(blob_offs, blobs):
        if bytes(rom[off:off + len(b)]) != b:
            raise SystemExit("microcode blob verification failed")

    open(out_path, "wb").write(rom)
    print(f"new table @ {table_off:#x} (runtime {entries[0]:#x} first, "
          f"{n} entries), count {n}, imm {table_off + SPI_BASE:#x}")
    print(f"wrote {out_path}: {len(rom):,} B, "
          f"sha256 {hashlib.sha256(rom).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
