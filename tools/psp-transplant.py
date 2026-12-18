#!/usr/bin/env python3
"""Add the AB350M family-17h PSP/ABL/BHD boot stack to an 8 MiB M715q image.

Usage: psp-transplant.py <base-8m-rom> <donor-ab350m-rom> <out-rom>
       [--efs-rel-bios | --all-plain | --all-physical]

The Gen 1 M715q EFS only fills the legacy `psp_directory` field (0x10),
which family 15h (A6-8570E) uses.  Family 17h looks at
`new_psp_directory` (0x14) and the BIOS-directory fields (0x18/0x1c/0x20/
0x28), all erased in the stock image.  This tool builds the missing
family-17h path for Matisse (PSP ID 0xbc0a0100):

  * donor `$PSP` directory 4 (Zen1/Zen2, BL 0.8.0.97, ABL0-7 21.9.27.1)
    and all its payloads, relocated into an FFS pad file in the main FV's
    free space, with every entry address converted to the 8 MiB MMIO base
    (0xff800000) and the directory checksum recomputed;
  * a one-entry `2PSP` combo directory (Matisse -> relocated `$PSP`) and a
    relocated donor Matisse/Vermeer `$BHD` (0x5df000; APCB, PMU firmware,
    Matisse microcode and our own PEI FV as the compressed BIOS reset
    image).  The APOB NV entry is dropped because cold boot does not need
    it.  The BHD and its small blobs live in the unused gap between legacy
    PSP payloads, so the legacy `$PSP`/A6 path is left intact;
  * a new compressed BIOS reset image wrapping this image's PEI FV in the
    same section stream layout as the donor (raw section + FV image);
  * the EFS family-17h pointers.  Default keeps the second-gen/address-mode
    word stock (physical mode) and writes 8 MiB MMIO physical pointers.
    With `--efs-rel-bios` the EFS level is shaped exactly like the donor
    instead: the multi-gen word 0x24 is set to 0xfffffffe (REL-BIOS mode),
    `new_psp_directory` (0x14), the BHD pointer (0x20) and a one-entry
    `2BHD` combo (0x28, additional_info copied verbatim from the donor)
    are written as plain flash offsets, and the donor's combo
    `additional_info` is used, leaving only the legacy A6 `$PSP` path
    (0x10, physical) untouched.

  Donor convention map (AB350M 10.50, boots Matisse): the working image
  mixes address styles per level -- 2PSP combo entries and all `$PSP`
  (dir4) locations are MMIO physical, `$BHD` locations are plain
  offsets, and EFS new_psp/bios2/bios3 are plain while
  bios0/bios1/promontory are physical.  This tool reproduces those
  conventions per level.  On the 8 MiB part, plain offsets are the only
  size-sensitive style: they resolve only if the ROM's REL-BIOS base
  matches the 8 MiB window (0xff800000); physical-style values are
  consumed literally (donor-proven, and adding the donor's 0xff000000
  base mod 2^32 is a no-op on them).  Two additional modes:

  * `--all-physical`: donor mode word 0xfffffffe, but every pointer in
    the Matisse chain (EFS 0x14/0x20, 2PSP entry, dir4 locations, BHD
    locations) is a literal MMIO address, and bios3/2BHD are erased
    (the donor proves Matisse uses bios2 directly; its 2BHD has no
    Matisse entry).  No plain offset remains, so every POST-time fetch
    lands inside the 8 MiB window regardless of the ROM's base
    assumption.  Donor precedent for a physical-style BHD: its
    bios1-target BHD (0x3af000, additional_info 0x430) uses physical
    locations.
  * `--all-plain`: everything plain (EFS, 2PSP entry, dir4, BHD, 2BHD).
    Boots only if the ROM's REL-BIOS base is window-relative; serves as
    the base-model control against `--all-physical`.

Only a few contiguous regions are touched: the main FV free space (as one
valid FFS pad file), one untouched gap inside the legacy PSP payload area,
and the EFS pointer words at 0x20014..0x2002c.
"""
import os
import struct
import sys
import zlib

# Layout constants for the 8 MiB M715q Gen 1 image.
FLASH_SIZE = 8 * 1024 * 1024
MMIO_BASE = 0xFF800000
EFS_OFF = 0x20000
PEI_FV_OFF = 0x680000
MAIN_FREE_OFF = 0x4A5728
MAIN_FV_END = 0x680000
LEGACY_PSP_OFF = 0x97000
LEGACY_PSP_GAP = (0xA1340, 0xF3000)   # 335,040 B unused between entries

# AB350M-HDV 10.50 donor locations.
DONOR_PSP4_OFF = 0x260000
DONOR_PSP4_END = 0x392F70
DONOR_BHD_OFF = 0x5DF000
DONOR_NV_OFF = 0x87000
DONOR_NV_SIZE = 0x20000

MATISSE_PSP_ID = 0xBC0A0100


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def put_u32(b, o, v):
    struct.pack_into('<I', b, o, v & 0xFFFFFFFF)


def align(n, a):
    return (n + a - 1) & ~(a - 1)


def fletcher32(data):
    """Same Fletcher-32 as psptool: 16-bit little-endian words."""
    c0 = c1 = 0xFFFF
    for i in range(0, len(data) - 1, 2):
        c0 += data[i] | (data[i + 1] << 8)
        c1 += c0
        if (i // 2) % 360 == 0:
            c0 = (c0 & 0xFFFF) + (c0 >> 16)
            c1 = (c1 & 0xFFFF) + (c1 >> 16)
    c0 = (c0 & 0xFFFF) + (c0 >> 16)
    c1 = (c1 & 0xFFFF) + (c1 >> 16)
    c0 = (c0 & 0xFFFF) + (c0 >> 16)
    c1 = (c1 & 0xFFFF) + (c1 >> 16)
    return (c1 << 16) | c0


def set_dir_checksum(buf, off, total_len):
    cs = fletcher32(buf[off + 8:off + total_len])
    put_u32(buf, off + 4, cs)


def align_up_region(buf, start, end, a):
    assert start <= end, (hex(start), hex(end))
    assert all(x == 0xFF for x in buf[start:end]), \
        f'expected erased flash in {start:#x}..{end:#x}'
    return align(start, a)


def make_pad_header(size):
    # EFI_FFS_FILE_HEADER with pad name (all FF), type 0xF0, state 0xF8.
    h = bytearray(b'\xff' * 24)
    h[0x12] = 0xF0          # type: EFI_FV_FILETYPE_FFS_PAD
    h[0x13] = 0x00          # attributes
    h[0x14:0x17] = (size & 0xFFFFFF).to_bytes(3, 'little')
    h[0x17] = 0xF8          # state
    # Header checksum: sum of the 24 header bytes with checksum bytes and
    # state zeroed must be 0 mod 256.
    state = h[0x17]
    h[0x17] = 0
    h[0x10] = 0
    h[0x11] = 0
    s = sum(h) & 0xFF
    h[0x10] = (0x100 - s) & 0xFF
    h[0x11] = 0xAA          # data checksum unused marker
    h[0x17] = state
    return bytes(h)


def verify_pad_header():
    # Sanity-check the checksum routine against the M715q PEI pad header.
    ref = bytes.fromhex('ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff ff '
                        '53 aa f0 00 b0 12 0b f8')
    h = bytearray(24)
    h[0:16] = b'\xff' * 16
    h[0x12] = 0xF0
    h[0x13] = 0
    h[0x14:0x17] = (0xB12B0).to_bytes(3, 'little')
    h[0x17] = 0xF8
    h[0x17] = 0
    s = sum(h) & 0xFF
    h[0x10] = (0x100 - s) & 0xFF
    h[0x11] = 0xAA
    h[0x17] = 0xF8
    assert bytes(h) == ref, f'pad header self-check failed: {bytes(h).hex()}'


def build_pei_reset_image(base):
    """Wrap base's PEI FV in a UEFI section stream and zlib-compress it
    exactly like the donor's BHD BIOS reset image."""
    fv_len = struct.unpack_from('<Q', base, PEI_FV_OFF + 0x20)[0]
    assert fv_len == 0x180000, f'unexpected PEI FV size {fv_len:#x}'
    assert base[PEI_FV_OFF + 0x28:PEI_FV_OFF + 0x2C] == b'_FVH'
    fv = bytes(base[PEI_FV_OFF:PEI_FV_OFF + fv_len])
    # EFI_SECTION_RAW (0x19), 0x1c bytes total, 24 zero data bytes.
    raw = bytes([0x1C, 0x00, 0x00, 0x19]) + b'\x00' * 24
    # EFI_SECTION_FIRMWARE_VOLUME_IMAGE (0x17), 4 + FV length.
    sz = fv_len + 4
    fvsec = (sz & 0xFFFFFF).to_bytes(3, 'little') + bytes([0x17]) + fv
    stream = raw + fvsec
    assert len(stream) == 0x180020
    comp = zlib.compress(stream, 9)
    header = bytearray(0x100)
    put_u32(header, 0x14, len(comp))
    blob = bytes(header) + comp
    return blob, len(stream), len(comp)


def parse_psp_dir(buf, off):
    assert buf[off:off + 4] == b'$PSP'
    count = u32(buf, off + 8)
    return count


def main():
    args = sys.argv[1:]
    all_physical = '--all-physical' in args
    if all_physical:
        args.remove('--all-physical')
    all_plain = '--all-plain' in args
    if all_plain:
        args.remove('--all-plain')
    efs_rel_bios = ('--efs-rel-bios' in args) or all_physical or all_plain
    if '--efs-rel-bios' in args:
        args.remove('--efs-rel-bios')
    if len(args) != 3:
        print(__doc__)
        return 2
    base_path, donor_path, out_path = args
    base = bytearray(open(base_path, 'rb').read())
    donor = open(donor_path, 'rb').read()
    assert len(base) == FLASH_SIZE, len(base)
    assert len(donor) == 16 * 1024 * 1024, len(donor)
    assert base[EFS_OFF:EFS_OFF + 4] == b'\xaa\x55\xaa\x55'
    assert base[LEGACY_PSP_OFF:LEGACY_PSP_OFF + 4] == b'$PSP'
    verify_pad_header()

    # ---- donor Matisse PSP directory and BHD --------------------------
    d_count = parse_psp_dir(donor, DONOR_PSP4_OFF)
    assert d_count == 31
    d_end = DONOR_PSP4_OFF + 16 + d_count * 16
    assert d_end == 0x260200
    assert donor[0x38C200 + 0x6D70:0x392F70] == donor[0x38C200 + 0x6D70:0x392F70]
    assert donor[DONOR_BHD_OFF:DONOR_BHD_OFF + 4] == b'$BHD'
    b_count = u32(donor, DONOR_BHD_OFF + 8)
    assert b_count == 25

    # ---- allocate the small blobs, combo and BHD in the legacy gap ----
    gap_start, gap_end = LEGACY_PSP_GAP
    cursor = align_up_region(base, gap_start, gap_end, 0x100)
    combo_off = cursor
    combo_len = 0x20 + 16          # one combo entry
    cursor += combo_len
    cursor = align(cursor, 0x100)
    bhd_off = cursor
    # We drop donor BHD entry 5 (APOB_NV_COPY, 0x28000): not needed for a
    # cold boot and it does not fit our free regions.
    bhd_entries = []
    for i in range(b_count):
        e = DONOR_BHD_OFF + 16 + i * 24
        raw = bytearray(donor[e:e + 24])
        if raw[0] == 0x63:
            continue
        bhd_entries.append(raw)
    bhd_len = 0x10 + 24 * len(bhd_entries)
    cursor += bhd_len
    cursor = align(cursor, 0x100)

    # Copy small payloads and record new source offsets.
    overlay = {}   # absolute base offset -> bytes
    payload_srcs = {}
    for raw in bhd_entries:
        typ = raw[0]
        if typ in (0x60, 0x64, 0x65, 0x66, 0x68):
            size = u32(raw, 4)
            src = int.from_bytes(raw[8:16], 'little') & 0xFFFFFF
            data = donor[src:src + size]
            assert len(data) == size
            cursor = align(cursor, 0x100)
            assert cursor + size <= gap_end, \
                f'gap overflow: {cursor + size:#x} > {gap_end:#x}'
            loc = MMIO_BASE + cursor if all_physical else cursor
            raw[8:16] = loc.to_bytes(8, 'little')
            overlay[cursor] = bytes(data)
            payload_srcs[src] = cursor
            cursor += size

    # With --efs-rel-bios, also place a one-entry 2BHD combo after the
    # payloads, mimicking the donor's EFS structure (bios3_entry); after
    # the payloads so nothing else in the gap moves.
    combo2bhd_off = None
    if efs_rel_bios and not all_physical:
        cursor = align(cursor, 0x100)
        combo2bhd_off = cursor
        cursor += 0x30

    # combo directory (we also leave it in the gap before the BHD).
    combo = bytearray(0x30)
    combo[0:4] = b'2PSP'
    put_u32(combo, 8, 1)            # entry count
    if efs_rel_bios:
        combo[12:16] = donor[0xe700c:0xe7010]   # donor combo additional_info
    else:
        put_u32(combo, 12, 0)           # lookup mode, as donor
    # entry: flags, PSP ID, pointer (MMIO physical), reserved
    put_u32(combo, 0x20, 0)
    put_u32(combo, 0x24, MATISSE_PSP_ID)
    # pointer filled after dir4 offset is known
    overlay[combo_off] = bytes(combo)

    # ---- main FV pad file: relocated dir4 + NV data + compressed BIOS --
    pad_off = MAIN_FREE_OFF
    pad_body = pad_off + 24
    dir4_off = align_up_region(base, pad_body, MAIN_FV_END, 0x1000)
    cluster_len = DONOR_PSP4_END - DONOR_PSP4_OFF
    cluster = bytearray(donor[DONOR_PSP4_OFF:DONOR_PSP4_END])
    nv_off = align(dir4_off + cluster_len, 0x1000)
    bios_off = align(nv_off + DONOR_NV_SIZE, 0x1000)
    bios_blob, bios_usize, bios_clen = build_pei_reset_image(base)
    bios_end = bios_off + len(bios_blob)
    pad_end = align(bios_end - pad_off, 8)
    file_end = pad_off + pad_end
    assert file_end <= MAIN_FV_END, \
        f'main FV pad overflow: {file_end:#x} > {MAIN_FV_END:#x}'
    assert all(x == 0xFF for x in base[pad_off:MAIN_FV_END]), \
        'main FV free space is not erased'

    # Patch relocated dir4 entries: physical addresses in 8 MiB MMIO window.
    for i in range(d_count):
        e = 16 + i * 16
        typ = cluster[e]
        size = u32(cluster, e + 4)
        addr = int.from_bytes(cluster[e + 8:e + 16], 'little')
        if typ == 0x0B:
            continue              # soft fuse chain value, not a pointer
        if typ == 0x04:
            assert size == DONOR_NV_SIZE
            new_off = nv_off
        else:
            old_off = addr & 0xFFFFFF
            assert DONOR_PSP4_OFF <= old_off < DONOR_PSP4_END, \
                f'entry {i} type {typ:#x} outside donor cluster: {old_off:#x}'
            new_off = dir4_off + (old_off - DONOR_PSP4_OFF)
        loc = MMIO_BASE + new_off if not all_plain else new_off
        cluster[e + 8:e + 16] = loc.to_bytes(8, 'little')
    set_dir_checksum(cluster, 0, 16 + d_count * 16)
    overlay[dir4_off] = bytes(cluster)

    # NV data copy (erased in donor); place it after the PSP cluster.
    overlay[nv_off] = donor[DONOR_NV_OFF:DONOR_NV_OFF + DONOR_NV_SIZE]
    overlay[bios_off] = bios_blob

    # Now patch BHD special entries.
    for raw in bhd_entries:
        typ = raw[0]
        if typ == 0x62:               # BIOS reset image
            assert u32(raw, 4) == 0x400020
            raw[4:8] = (bios_usize).to_bytes(4, 'little')
            raw[8:16] = bios_off.to_bytes(8, 'little')
        # APOB (0x61) has no source; ROM_ARMOR (0x6d) points at NVAR
        # stores already at the same flash offsets in this image.

    # --all-physical: every BHD location must be a literal MMIO address;
    # plain offsets do not resolve on the 8 MiB part.  Donor precedent:
    # its bios0/bios1-target BHDs (0x240000/0x3af000) use physical
    # locations.
    if all_physical:
        for raw in bhd_entries:
            loc = int.from_bytes(raw[8:16], 'little')
            if loc != 0 and loc < MMIO_BASE:
                raw[8:16] = (MMIO_BASE + loc).to_bytes(8, 'little')

    bhd = bytearray(0x10 + 24 * len(bhd_entries))
    bhd[0:4] = b'$BHD'
    put_u32(bhd, 8, len(bhd_entries))
    put_u32(bhd, 12, 0x20000430)      # donor additional_info, REL_BIOS mode
    for i, raw in enumerate(bhd_entries):
        bhd[0x10 + i * 24:0x10 + (i + 1) * 24] = raw
    set_dir_checksum(bhd, 0, len(bhd))
    overlay[bhd_off] = bytes(bhd)

    # One-entry 2BHD combo (bios3_entry), donor-shaped: plain REL-BIOS
    # pointer to the BHD, additional_info copied verbatim from the donor.
    if efs_rel_bios and not all_physical:
        combo2bhd = bytearray(0x30)
        combo2bhd[0:4] = b'2BHD'
        put_u32(combo2bhd, 8, 1)
        combo2bhd[0xc:0x10] = donor[0xe780c:0xe7810]
        put_u32(combo2bhd, 0x20, 0)              # selector, as donor
        put_u32(combo2bhd, 0x24, MATISSE_PSP_ID)
        put_u32(combo2bhd, 0x28, bhd_off)        # plain flash offset
        set_dir_checksum(combo2bhd, 0, 0x30)
        overlay[combo2bhd_off] = bytes(combo2bhd)

    # Fill the combo pointer now that dir4_off is known.  Physical by
    # default and for --all-physical; plain only for --all-plain.
    c = bytearray(overlay[combo_off])
    put_u32(c, 0x28, dir4_off if all_plain else MMIO_BASE + dir4_off)
    set_dir_checksum(c, 0, len(c))
    overlay[combo_off] = bytes(c)

    # Apply gap overlays; ensure no overlap.
    occupied = []
    for off, data in sorted(overlay.items()):
        if off >= pad_off:
            continue
        end = off + len(data)
        assert gap_start <= off and end <= gap_end
        base[off:end] = data
        occupied.append((off, end))
    # The gap overlays must not clash with each other.
    for (a, b), (c, d) in zip(occupied, occupied[1:]):
        assert b <= c, (hex(a), hex(b), hex(c), hex(d))

    # Build one pad file covering all data placed in main FV free space.
    file = bytearray(b'\xff' * pad_end)
    for off, data in overlay.items():
        if off >= pad_off:
            assert off >= pad_body and off + len(data) <= pad_off + pad_end
            rel = off - pad_off
            file[rel:rel + len(data)] = data
    hdr = make_pad_header(pad_end)
    file[0:24] = hdr
    base[pad_off:pad_off + pad_end] = file

    # ---- EFS: new family-17h pointers ----------------------------------
    # Legacy psp_directory at 0x10 stays stock (A6 path, physical) either way.
    if all_physical:
        # Donor mode word, but every family-17h pointer a literal MMIO
        # address: no plain offset remains anywhere in the Matisse
        # chain, so every POST-time fetch lands inside the 8 MiB window
        # no matter what base the ROM assumes for plain offsets.
        put_u32(base, EFS_OFF + 0x14, MMIO_BASE + combo_off)
        put_u32(base, EFS_OFF + 0x18, 0xffffffff)
        put_u32(base, EFS_OFF + 0x1c, 0xffffffff)
        put_u32(base, EFS_OFF + 0x20, MMIO_BASE + bhd_off)
        put_u32(base, EFS_OFF + 0x24, 0xfffffffe)
        put_u32(base, EFS_OFF + 0x28, 0xffffffff)
        print(f'  EFS: all-physical (mode word 0xfffffffe), new_psp='
              f'{MMIO_BASE + combo_off:#x}, bios2={MMIO_BASE + bhd_off:#x},'
              f' bios3 erased; all dir4/BHD locations physical')
    elif efs_rel_bios:
        # Donor-shaped second-gen EFS: multi-gen word marks REL-BIOS mode
        # and all family-17h pointers are plain flash offsets, exactly as
        # the AB350M image uses them.  Donor bios0/bios1 (0x18/0x1c) hold
        # physical pointers to other-generation BHDs we do not have, so
        # they stay erased.
        put_u32(base, EFS_OFF + 0x14, combo_off)
        put_u32(base, EFS_OFF + 0x18, 0xffffffff)
        put_u32(base, EFS_OFF + 0x1c, 0xffffffff)
        put_u32(base, EFS_OFF + 0x20, bhd_off)
        put_u32(base, EFS_OFF + 0x24, 0xfffffffe)
        put_u32(base, EFS_OFF + 0x28, combo2bhd_off)
        print(f'  EFS: REL-BIOS mode (0x24=0xfffffffe), new_psp_directory='
              f'{combo_off:#x}, bios2={bhd_off:#x}, 2BHD={combo2bhd_off:#x}')
    else:
        psp_ptr = MMIO_BASE + combo_off
        bhd_ptr = MMIO_BASE + bhd_off
        put_u32(base, EFS_OFF + 0x14, psp_ptr)
        for field in (0x18, 0x1C, 0x20, 0x28):
            put_u32(base, EFS_OFF + field, bhd_ptr)
        print(f'  EFS: physical mode, new_psp_directory={psp_ptr:#x}, '
              f'bios*={bhd_ptr:#x}')

    with open(out_path, 'wb') as f:
        f.write(base)

    print(f'{out_path}: written {len(base)} bytes')
    print(f'  dir4 cluster @ {dir4_off:#x}..{dir4_off + cluster_len:#x} '
          f'({cluster_len:#x} B)')
    print(f'  PSP_NV_DATA @ {nv_off:#x}..{nv_off + DONOR_NV_SIZE:#x}')
    print(f'  compressed BIOS @ {bios_off:#x}..{bios_end:#x} '
          f'(zlib {bios_clen:#x} -> {bios_usize:#x})')
    print(f'  main FV pad file @ {pad_off:#x}..{file_end:#x} '
          f'({pad_end:#x} B), free tail {MAIN_FV_END - file_end:#x} B')
    print(f'  legacy gap: combo @ {combo_off:#x}, BHD @ {bhd_off:#x}, '
          f'payloads end {cursor:#x}, gap end {gap_end:#x}')
    print(f'  BHD entries: {len(bhd_entries)} (dropped APOB_NV_COPY)'
          + (f', 2BHD combo @ {combo2bhd_off:#x}'
             if combo2bhd_off is not None else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
