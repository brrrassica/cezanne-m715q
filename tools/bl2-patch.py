#!/usr/bin/env python3
"""Patch the M715q $BL2 BIOS directory (APCB / microcode).

Usage: bl2-patch.py <rom-in> <rom-out> <donor-rom> <donor-dump> [--apcb-copy] [--apcb]

Always adds two MICROCODE_PATCH entries taken from the donor: Cezanne
(0xA500014) and Matisse (0x08701035), allocated in free space inside the
$BL2 region (0x478000-0x498000) and appended to the directory entry table.

--apcb-copy also replaces the two APCB_COPY entries with the donor's
APCB_COPY blobs (exact-size 0x4000 swap + the 0x220 variant).
--apcb additionally replaces the two APCB entries with the donor APCB.
Both APCB options are board-topology guesses: the donor is an ASRock
AB350M-HDV, so its DRAM topology may not match the M715q.

The directory checksum is fletcher32 over the bytes after the checksum
field (same as pspTool). The second BIOS directory copy at 0x5e7000 is
left untouched.
"""
import struct
import sys

BL2 = 0x478000
BL2_END = 0x498000
ADDR_BASE = 0xFF000000
ENTRY = 0x18
TYPE_APCB = 0x60
TYPE_APCB_COPY = 0x68
TYPE_MICROCODE = 0x66


def fletcher32(s):
    """Same algorithm as pspTool: Fletcher-32 over 16-bit words."""
    c0 = c1 = 0xFFFF
    for index in range(0, len(s) - 1, 2):
        w = s[index] | (s[index + 1] << 8)
        c0 += w
        c1 += c0
        if index % 360 == 0:
            c0 = (c0 & 0xFFFF) + (c0 >> 16)
            c1 = (c1 & 0xFFFF) + (c1 >> 16)
    c0 = (c0 & 0xFFFF) + (c0 >> 16)
    c1 = (c1 & 0xFFFF) + (c1 >> 16)
    c0 = (c0 & 0xFFFF) + (c0 >> 16)
    c1 = (c1 & 0xFFFF) + (c1 >> 16)
    return struct.pack('<I', ((c1 & 0xFFFF) << 16) | (c0 & 0xFFFF))


def parse_dir(rom, off):
    count = struct.unpack_from('<I', rom, off + 8)[0]
    if count > 0x400 or off + 0x10 + count * ENTRY > len(rom):
        raise ValueError('implausible directory')
    entries = [bytearray(rom[off + 0x10 + i * ENTRY: off + 0x10 + (i + 1) * ENTRY])
               for i in range(count)]
    return entries


def e_type(e): return e[0]
def e_flags(e): return struct.unpack_from('<H', e, 2)[0]
def e_inst(e): return (e_flags(e) >> 4) & 0xF
def e_sub(e): return (e_flags(e) >> 8) & 0x7
def e_size(e): return struct.unpack_from('<I', e, 4)[0]
def e_off(e): return struct.unpack_from('<I', e, 8)[0] & 0xFFFFFF


def set_entry(e, size, off):
    struct.pack_into('<I', e, 4, size)
    struct.pack_into('<I', e, 8, ADDR_BASE | off)  # rsv0 keeps address-mode bits


def new_entry(typ, inst, size, off, sub=0):
    e = bytearray(ENTRY)
    e[0] = typ
    struct.pack_into('<H', e, 2, (sub << 8) | ((inst & 0xF) << 4))
    set_entry(e, size, off)
    e[0x10:] = b"\xff" * 8
    return e


def donor_files(rom, dump_root):
    """Return {(type, instance): bytes} from the donor $BL2 and dump tree."""
    dirs = []
    pos = rom.find(b'$BL2')
    while pos != -1:
        try:
            items = []
            for e in parse_dir(rom, pos):
                t, i, sz = e_type(e), e_inst(e), e_size(e)
                if t in (TYPE_APCB, TYPE_APCB_COPY, TYPE_MICROCODE) and sz:
                    items.append(((t, i), bytes(rom[e_off(e):e_off(e) + sz])))
            dirs.append(items)
        except (struct.error, ValueError):
            pass
        pos = rom.find(b'$BL2', pos + 1)
    # prefer the directory carrying the Cezanne microcode, then the rest
    def has_cez(items):
        return any(k[0] == TYPE_MICROCODE and len(v) >= 8
                   and struct.unpack_from('<I', v, 4)[0] == 0x0A500014
                   for k, v in items)
    dirs.sort(key=lambda items: not has_cez(items))
    out = {}
    for items in dirs:
        for k, v in items:
            out.setdefault(k, v)
    # microcode FFS bodies (patch id at +4) fill in what $BL2 lacks
    for dp, dn, fns in __import__('os').walk(dump_root):
        if 'AMD microcode' not in dp:
            continue
        for fn in fns:
            if fn != 'body.bin':
                continue
            b = open(__import__('os').path.join(dp, fn), 'rb').read()
            if len(b) >= 0x24:
                patch = struct.unpack_from('<I', b, 4)[0]
                out.setdefault(('patch', patch), b)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    flags = {a for a in sys.argv[1:] if a.startswith('--')}
    if len(args) != 4:
        print(__doc__)
        return 2
    rom_in, rom_out, donor_rom, donor_dump = args
    rom = bytearray(open(rom_in, 'rb').read())
    donor = open(donor_rom, 'rb').read()
    files = donor_files(donor, donor_dump)

    entries = parse_dir(rom, BL2)
    # pick the Matisse/Cezanne patches
    want = [('Cezanne', 0x0A500014), ('Matisse', 0x08701035)]
    patches = []
    for name, pid in want:
        b = files.get(('patch', pid))
        if b is None:
            for (t, i), v in files.items():
                if t == TYPE_MICROCODE and len(v) >= 8 and struct.unpack_from('<I', v, 4)[0] == pid:
                    b = v
                    break
        if b is None:
            print(f'error: donor patch {pid:#x} ({name}) not found')
            return 1
        patches.append((name, pid, b))

    # ---- apply APCB policy ----
    installed = []  # (entry index, blob)

    def queue_type(typ):
        # donor blobs in instance order, paired with the target entries in order
        blobs = [v for _, v in sorted(((i, v) for (t, i), v in files.items()
                                       if t == typ), key=lambda x: x[0])]
        idx = [k for k, e in enumerate(entries) if e_type(e) == typ]
        for k, blob in zip(idx, blobs):
            entries[k] = bytearray(entries[k])
            entries[k][0x10:] = b"\xff" * 8
            installed.append((k, blob))

    if '--apcb-copy' in flags:
        queue_type(TYPE_APCB_COPY)
    if '--apcb' in flags:
        queue_type(TYPE_APCB)

    # ---- allocate payload space in the $BL2 region ----
    # Entries queued for replacement are treated as free: their old ranges
    # may be reused by any new payload (all payloads are written last).
    queued = {k for k, _ in installed}
    occupied = [(BL2, BL2 + 0x400 + 0x340)]  # header+entries, public key
    for k, e in enumerate(entries):
        if k in queued or not e_size(e):
            continue
        s, t = e_off(e), e_off(e) + e_size(e)
        if t <= BL2 or s >= BL2_END:
            continue  # entry points outside the $BL2 region (e.g. the BIOS image)
        occupied.append((max(s, BL2), min(t, BL2_END)))

    def alloc(size):
        ranges = sorted(occupied)
        cur = BL2
        for s, e in ranges:
            if s - cur >= size:
                occupied.append((cur, cur + size))
                return cur
            cur = max(cur, e)
        if BL2_END - cur >= size:
            occupied.append((cur, cur + size))
            return cur
        raise RuntimeError('no space in $BL2 region')

    for k, blob in installed:
        set_entry(entries[k], len(blob), alloc(len(blob)))

    # ---- microcode: new entry if there is room, else reuse a Zen1 slot ----
    next_inst = max([e_inst(e) for e in entries if e_type(e) == TYPE_MICROCODE] + [3]) + 1
    for name, pid, blob in patches:
        try:
            off = alloc(len(blob))
        except RuntimeError:
            cand = [k for k, e in enumerate(entries)
                    if e_type(e) == TYPE_MICROCODE and e_size(e) >= len(blob)
                    and k not in {i for i, _ in installed}]
            if not cand:
                print(f'error: no room for {name} microcode')
                return 1
            k = cand[0]
            set_entry(entries[k], len(blob), e_off(entries[k]))
            installed.append((k, blob))
            print(f'note: {name} microcode reuses slot of entry {k}')
            continue
        entries.append(new_entry(TYPE_MICROCODE, next_inst, len(blob), off))
        installed.append((len(entries) - 1, blob))
        next_inst += 1

    # ---- rewrite directory + payloads ----
    count = len(entries)
    table = bytearray(struct.pack('<4sIII', b'$BL2', 0, count, 0))
    table[0x0C:0x10] = rom[BL2 + 0x0C:BL2 + 0x10]
    for e in entries:
        table += e
    table[4:8] = fletcher32(table[8:])
    rom[BL2:BL2 + len(table)] = table

    for k, blob in installed:
        rom[e_off(entries[k]):e_off(entries[k]) + len(blob)] = blob

    open(rom_out, 'wb').write(rom)
    print(f'wrote {rom_out}: {count} entries ({len(installed)} payloads added/replaced)')
    for k, blob in installed:
        e = entries[k]
        print(f'  type {e_type(e):#04x} inst {e_inst(e)} size {len(blob):#x} '
              f'@ {e_off(e):#x}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
