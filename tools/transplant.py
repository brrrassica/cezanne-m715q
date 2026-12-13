#!/usr/bin/env python3
"""Rebuild the M715q AGESA volumes from the ASRock donor.

Usage: transplant.py <base-rom> <out-rom> <donor-dump-root> <lenovo-dump-root>

What it does:
  1. PEI FV (0xD00000, uncompressed): replace every AGESA module that also
     exists in the donor (matched by name AND GUID), insert donor-only
     Zen2/Zen3 modules (default Czn/Mts/Zen3) of PEI type. The trailing pad
     file is shrunk from the front while its last 4 KiB (PSP/fTPM NV) stays
     at the same absolute address.
  2. DXE FV (nested LZMA volume inside the main BIOS FV): same replace/insert
     policy for DXE/SMM modules, then the whole FV is rewritten and the LZMA
     section is recompressed. The enclosing FFS file grows into the main FV's
     free space (~3.8 MiB), shifting the files that follow it.

Only the BIOS region is touched; everything before 0x607000 (including the
PSP directory and $BL2) is copied byte-for-byte.
"""
import importlib.util
import os
import re
import struct
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ffsr = _load('ffsr', 'ffs-replace.py')
ffsa = _load('ffsa', 'ffs-assemble.py')
import lzma  # noqa: E402

PEI_FV = 0xD00000
OUTER_FV = 0x607000
LZMA_FILE_OFF = 0x640D38
INSERT_RE = re.compile(r'(Czn|Mts|Zen3)')
# obsolete-family Lenovo-only modules removed to make room (Carrizo CZ,
# Bristol/Raven-era Xv, Zen1 PSP V1, UNB, ...). Never removes a module the
# donor also has.
REMOVE_RE = re.compile(r'(?:Cz(?!n)|Xv|V1|Unb|MemS3|NbioBaseC|CcxX)')


def parse_size(s):
    s = s.strip()
    m = re.match(r'^([0-9A-Fa-f]+)h$', s)
    return int(m.group(1), 16) if m else int(s)


def name_map(root):
    """GUID string -> module name from a UEFIExtract tree."""
    out = {}
    pat = re.compile(r'^\d+ (.+)$')
    for dp, dn, fns in os.walk(root):
        for d in dn:
            m = pat.match(d)
            if not m:
                continue
            info = os.path.join(dp, d, 'info.txt')
            if not os.path.exists(info):
                continue
            txt = open(info, errors='ignore').read()
            g = re.search(r'File GUID: (\S+)', txt)
            if g and 'Type: File' in txt:
                out.setdefault(g.group(1).lower(), m.group(1))
    return out


def donor_index(root):
    """name -> (guid str, subtype)."""
    out = {}
    for dp, dn, fns in os.walk(root):
        for d in dn:
            m = re.match(r'^\d+ ((?:Amd|Cbs|Aod|Bct|AmiAgesa|AmiCbs|AmiCpm)[A-Za-z0-9_]*)$', d)
            if not m:
                continue
            p = os.path.join(dp, d)
            info = os.path.join(p, 'info.txt')
            if not os.path.exists(info):
                continue
            txt = open(info, errors='ignore').read()
            if 'Type: File' not in txt:
                continue
            g = re.search(r'File GUID: (\S+)', txt)
            s = re.search(r'Subtype: (.*)', txt)
            if g:
                out.setdefault(m.group(1), (g.group(1).lower(),
                                            (s.group(1) if s else '').strip()))
    return out


def fv_base(buf):
    pos = buf.find(b'_FVH')
    if pos < 0:
        raise ValueError('no _FVH')
    return pos - 0x28


def entries(fv):
    base = fv_base(fv)
    return base, list(ffsr.iter_ffs(fv, base))


def is_pad(guid_bytes):
    return guid_bytes == b'\xff' * 16


def build_dxe(fv, names, dinfo, donor_root, log):
    base, ents = entries(fv)
    fv_len = ffsr.u64(fv, base + 0x20)
    hdr_len = ffsr.u16(fv, base + 0x30)
    header = bytes(fv[base:base + hdr_len])
    real = []
    for off, hdr, size, g in ents:
        if is_pad(g):
            continue
        real.append((off, hdr, size))
    last = max(off + size for off, hdr, size in real)
    out = [header]
    used = len(header)
    replaced = inserted = 0
    for off, hdr, size in real:
        g = str(uuid.UUID(bytes_le=bytes(fv[off:off + 16]))).lower()
        name = names.get(g)
        data = bytes(fv[off:off + size])
        if name and name not in dinfo and REMOVE_RE.search(name):
            log.append(f'  remove  {name:30s} {size:#8x}')
            continue
        if name and name in dinfo and dinfo[name][0] == g:
            ffs, dg, sub, typ = ffsa.assemble_module(donor_root, name)
            log.append(f'  replace {name:30s} {size:#8x} -> {len(ffs):#8x}')
            data = ffs
            replaced += 1
        out.append(data)
        used += len(data) + ((8 - len(data) % 8) % 8)
    # insert donor-only modules before the free space
    ins = []
    for name, (g, sub) in sorted(dinfo.items()):
        if not INSERT_RE.search(name):
            continue
        if sub not in ('DXE driver', 'SMM module', 'SMM driver'):
            continue
        ffs, dg, s, typ = ffsa.assemble_module(donor_root, name)
        ins.append((name, ffs))
    for name, ffs in ins:
        log.append(f'  insert  {name:30s} {len(ffs):#8x}')
        out.append(ffs)
        used += len(ffs) + ((8 - len(ffs) % 8) % 8)
        inserted += 1
    if used > fv_len:
        raise ValueError(f'DXE FV overflow: {used:#x} > {fv_len:#x}')
    body = b''.join(d + b'\xff' * ((8 - len(d) % 8) % 8) for d in out)
    new_fv = bytes(fv[:base]) + body + b'\xff' * (fv_len - len(body))
    assert len(new_fv) == len(fv)
    return new_fv, replaced, inserted


def build_pei(fv, names, dinfo, donor_root, log):
    base, ents = entries(fv)
    fv_len = ffsr.u64(fv, base + 0x20)
    hdr_len = ffsr.u16(fv, base + 0x30)
    header = bytes(fv[base:base + hdr_len])
    # locate the big trailing pad and the file after it
    pad_idx = None
    for i, (off, hdr, size, g) in enumerate(ents):
        if is_pad(g) and size > 0x100000:
            pad_idx = i
            break
    if pad_idx is None:
        raise ValueError('PEI: big pad file not found')
    pad_off, pad_hdr, pad_size, _ = ents[pad_idx]
    after = bytes(fv[pad_off + pad_size:])
    pad_body = bytes(fv[pad_off + pad_hdr:pad_off + pad_size])
    old_prefix_len = pad_off - base

    parts = [header]
    replaced = inserted = 0
    for i, (off, hdr, size, g) in enumerate(ents):
        if i == pad_idx:
            break
        gs = str(uuid.UUID(bytes_le=bytes(g))).lower()
        name = names.get(gs)
        data = bytes(fv[off:off + size])
        if name and name not in dinfo and REMOVE_RE.search(name):
            log.append(f'  remove  {name:30s} {size:#8x}')
            continue
        if name and name in dinfo and dinfo[name][0] == gs:
            ffs, dg, sub, typ = ffsa.assemble_module(donor_root, name)
            log.append(f'  replace {name:30s} {size:#8x} -> {len(ffs):#8x}')
            data = ffs
            replaced += 1
        parts.append(data)
        parts.append(b'\xff' * ((8 - len(data) % 8) % 8))
    for name, (g, sub) in sorted(dinfo.items()):
        if not INSERT_RE.search(name) or sub != 'PEI module':
            continue
        ffs, dg, s, typ = ffsa.assemble_module(donor_root, name)
        log.append(f'  insert  {name:30s} {len(ffs):#8x}')
        parts.append(ffs)
        parts.append(b'\xff' * ((8 - len(ffs) % 8) % 8))
        inserted += 1
    prefix = b''.join(parts)
    delta = len(prefix) - old_prefix_len
    new_pad_size = pad_size - delta
    if new_pad_size < 0x1000 + pad_hdr:
        raise ValueError(f'PEI: pad too small after insert ({new_pad_size:#x})')
    keep = 4096
    new_pad_body = b'\xff' * (new_pad_size - pad_hdr - keep) + pad_body[-keep:]
    pad_h = bytearray(fv[pad_off:pad_off + pad_hdr])
    pad_h[0x14:0x17] = new_pad_size.to_bytes(3, 'little')
    pad_h[0x10] = 0
    pad_h[0x11] = 0xAA
    pad_h[0x10] = (-sum(pad_h)) & 0xFF
    new_fv = (bytes(fv[:base]) + prefix + bytes(pad_h) + new_pad_body + after)
    assert len(new_fv) == len(fv), (len(new_fv), len(fv))
    return new_fv, replaced, inserted


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    base_rom, out_rom, donor_root, lenovo_root = sys.argv[1:]
    rom = bytearray(open(base_rom, 'rb').read())
    names = name_map(lenovo_root)
    dinfo = donor_index(donor_root)
    log = []

    # ---- PEI FV (in place, uncompressed) ----
    pei = bytes(rom[PEI_FV:PEI_FV + 0x300000])
    pei_len = ffsr.u64(pei, fv_base(pei) + 0x20)
    new_pei, r1, i1 = build_pei(pei[:pei_len], names, dinfo, donor_root, log)
    rom[PEI_FV:PEI_FV + pei_len] = new_pei

    # ---- nested DXE FV inside the main BIOS FV ----
    sec_base = LZMA_FILE_OFF + 0x18
    sec_size = ffsr.u24(rom, sec_base)
    sec_hdr = bytes(rom[sec_base:sec_base + 0x18])
    body = bytes(rom[sec_base + 0x18:sec_base + sec_size])
    data, filt = ffsr._lzma_decompress(body)
    new_fv, r2, i2 = build_dxe(bytearray(data), names, dinfo, donor_root, log)

    comp = lzma.compress(bytes(new_fv), format=lzma.FORMAT_RAW,
                         filters=[dict(filt[0], preset=9 | lzma.PRESET_EXTREME)])
    props = (filt[0]['pb'] * 5 + filt[0]['lp']) * 9 + filt[0]['lc']
    lz_header = (bytes([props]) + filt[0]['dict_size'].to_bytes(4, 'little')
                 + len(new_fv).to_bytes(8, 'little'))
    # UEFITool's LZMA decoder wants a little input past the last symbol even
    # when the declared output size is already satisfied; v2 worked because
    # the old (larger) section slot was 0xFF-padded. Keep 64 pad bytes.
    new_body = lz_header + comp + b'\xff' * 64
    new_sec_size = 0x18 + len(new_body)
    new_sec = bytearray(sec_hdr)
    new_sec[0:3] = new_sec_size.to_bytes(3, 'little')
    new_sec += new_body

    # rebuild the outer FV: header, files before, grown file, shifted files, FF
    outer = bytes(rom[OUTER_FV:OUTER_FV + 0x6F9000])
    base = fv_base(outer)
    fv_len = ffsr.u64(outer, base + 0x20)
    hdr_len = ffsr.u16(outer, base + 0x30)
    header = outer[base:base + hdr_len]
    before, after = [], []
    for off, hdr, size, g in ffsr.iter_ffs(outer, base):
        r = bytes(outer[off:off + size])
        rel = off - base
        if rel < LZMA_FILE_OFF - OUTER_FV:
            before.append(r)
        elif rel == LZMA_FILE_OFF - OUTER_FV:
            pass
        else:
            after.append(r)
    old_file_size = ffsr.u24(rom, LZMA_FILE_OFF + 0x14)
    new_file = bytearray(rom[LZMA_FILE_OFF:LZMA_FILE_OFF + 0x18])
    new_file_size = 0x18 + new_sec_size
    new_file[0x14:0x17] = new_file_size.to_bytes(3, 'little')
    new_file[:0x18] = ffsr.recompute_checksums(bytes(new_file), 0x18)
    parts = [header] + before + [bytes(new_file) + bytes(new_sec)] + after
    blob = b''.join(p + b'\xff' * ((8 - len(p) % 8) % 8) for p in parts)
    if len(blob) > fv_len:
        raise ValueError(f'outer FV overflow: {len(blob):#x} > {fv_len:#x}')
    new_outer = blob + b'\xff' * (fv_len - len(blob))
    rom[OUTER_FV:OUTER_FV + fv_len] = new_outer

    open(out_rom, 'wb').write(rom)
    print('\n'.join(log))
    print(f'PEI: {r1} replaced, {i1} inserted')
    print(f'DXE: {r2} replaced, {i2} inserted')
    print(f'LZMA section {sec_size:#x} -> {new_sec_size:#x} '
          f'(file {old_file_size:#x} -> {new_file_size:#x})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
