#!/usr/bin/env python3
"""Build experimental 8 MiB images for the M715q Gen 1.

Usage:
  gen1-build.py <base-8m> <out> --drop REGEX [--drop REGEX]...
                [--v9-insert <donor-tree>] [--tree <base-tree>] [-v]

Steps:
  1. PEI FV (uncompressed, 0x680000): drop matching modules.
     With --v9-insert, remove AGESA V1 PEI modules, insert the donor's
     Matisse/Cezanne PEI closure, and shrink the trailing AP-data pad so
     the Volume Top File stays at its absolute address.
     --v9-keep-v1 keeps the V1 AGESA PEIMs alongside the insert (both
     stacks in one PEI FV; the discriminator build for a mixed-AGESA
     no-POST).
     --v9-inert [REGEX] rewrites the matching inserts' PEI depex to an
     unsatisfiable same-size expression (no argument: every insert). The
     matching modules keep native-looking headers and sections but are
     never dispatched - the control that separates insert mechanics from
     V9 dispatch behaviour.
     Without it, dropped files become same-size FFS pad files (no layout
     change at all).
  2. Nested DXE FV (LZMA inside the main FV): drop matching modules,
     repack, recompress into the existing section slot.
  3. Everything else is copied byte-for-byte.

--tree supplies module names for the base image (a UEFIExtract tree);
without it only GUIDs are known and nothing can be matched by name.
Exit status is non-zero if a requested drop matched nothing, the PEI
volume overflows, or the recompressed DXE payload does not fit.
"""
import hashlib
import importlib.util
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ffsr = load("ffsr", "ffs-replace.py")
ffsa = load("ffsa", "ffs-assemble.py")

# FV locations in the 8 MiB M11KT53A image. The FV headers all carry the
# generic FFS2 filesystem GUID, so they are identified by offset, which is
# checked against _FVH and the expected length.
PEI_FV_BASE = 0x680000
PEI_FV_LEN = 0x180000
MAIN_FV_BASE = 0x187000
V1_AGESA_PEI = re.compile(r"^(AmdProcessorInitPeim|AmdInitPostPeim)$")


def sub_depex(ffs, nm, subs, log_lines):
    """Replace PPI GUIDs pushed in a module's PEI DEPEX section payload
    (same payload size). subs: [(old_bytes16, new_bytes16, label)]."""
    p = 0x18
    while p + 4 <= len(ffs):
        sz = ffsr.u24(ffs, p)
        t = ffs[p + 3]
        if sz < 4 or p + sz > len(ffs):
            break
        if t == 0x1B:  # EFI_SECTION_PEI_DEPEX
            payload = bytearray(ffs[p + 4:p + sz])
            changed = []
            i = 0
            while i < len(payload):
                op = payload[i]
                if op == 0x02 and i + 17 <= len(payload):
                    g = bytes(payload[i + 1:i + 17])
                    for old, new, label in subs:
                        if g == old:
                            payload[i + 1:i + 17] = new
                            changed.append(label)
                    i += 17
                else:
                    i += 1
            if changed:
                ffs = ffs[:p + 4] + bytes(payload) + ffs[p + sz:]
                log_lines.append(f"PEI depex-sub {nm}: {', '.join(changed)}")
            return ffs
        p = (p + sz + 3) & ~3
    raise SystemExit(f"{nm}: no PEI DEPEX section found")


def inert_depex(ffs, nm, log_lines):
    """Rewrite a module's PEI DEPEX section payload to an unsatisfiable
    expression of the same byte length: PUSH <never-installed GUID> ANDed
    with itself, then END. Native depex payloads here are 18+18k B
    (PUSH+AND pairs), so the section, the file, and the whole FV layout
    stay byte-identical in size. The module keeps native-looking headers
    and sections but is never dispatched."""
    p = 0x18
    while p + 4 <= len(ffs):
        sz = ffsr.u24(ffs, p)
        t = ffs[p + 3]
        if sz < 4 or p + sz > len(ffs):
            break
        if t == 0x1B:  # EFI_SECTION_PEI_DEPEX
            L = sz - 4
            k = (L - 18) // 18
            if k < 0 or 18 + 18 * k != L:
                raise SystemExit(f"{nm}: depex payload {L} B is not 18+18k")
            push = b"\x02" + b"\xff" * 16
            payload = push + (push + b"\x03") * k + b"\x08"
            ffs = ffs[:p + 4] + payload + ffs[p + sz:]
            log_lines.append(f"PEI inert depex {nm} ({L} B, "
                             f"{k + 1} push, unsatisfiable)")
            return ffs
        p = (p + sz + 3) & ~3
    raise SystemExit(f"{nm}: no PEI DEPEX section found")
# Matisse/Cezanne PEI closure: AGESA families the port needs, excluding
# other CPU generations. This is a name filter, a lower bound on the set.
V9_PEI_KEEP = re.compile(r"(Am4|Czn|Mts|Zen3|Mem|Nbio|Smu|Fabric)")
# Family tags as they actually appear in donor module names (CamelCase or
# acronym): Rn/Rv/Zp/Ssp/RN/RV/ZP/SSP/VMR.
V9_PEI_DROP = re.compile(r"(Rn|Rv|Zp|Ssp|RN|RV|ZP|SSP|Vmr|VMR|Summit|Raven|Renoir)")
MANIFEST = None  # --v9-manifest FILE: explicit donor module GUIDs/names to insert or replace

VERBOSE = False


def log(msg):
    if VERBOSE:
        print(msg)


def u16(b, o):
    return ffsr.u16(b, o)


def u64(b, o):
    return ffsr.u64(b, o)


def align8(n):
    return (n + 7) & ~7


def check_fv(rom, base, length):
    if bytes(rom[base + 0x28:base + 0x2c]) != b"_FVH":
        raise SystemExit(f"no _FVH at {base:#x}")
    got = u64(rom, base + 0x20)
    if got != length:
        raise SystemExit(f"FV at {base:#x}: length {got:#x} != {length:#x}")
    return base, length


def name_map(tree):
    """GUID string (upper) -> module name from a UEFIExtract tree."""
    out = {}
    pat = re.compile(r"^\d+ (.+)$")
    for dp, dn, _ in os.walk(tree):
        for d in dn:
            m = pat.match(d)
            if not m:
                continue
            info = os.path.join(dp, d, "info.txt")
            if not os.path.exists(info):
                continue
            txt = open(info, errors="ignore").read()
            g = re.search(r"File GUID: (\S+)", txt)
            if g and "Type: File" in txt:
                out.setdefault(g.group(1).upper(), m.group(1))
    return out


def check_volume(fv, base, length):
    """Structural check that tolerates FFS pad files (unlike fv-validate)."""
    errs = []
    if bytes(fv[base + 0x28:base + 0x2c]) != b"_FVH":
        return ["no _FVH"]
    hdr_len = u16(fv, base + 0x30)
    off, end = base + hdr_len, base + length
    n = 0
    while off + 24 <= end:
        hdr = fv[off:off + 24]
        if hdr == b"\xff" * 24:
            if any(b != 0xFF for b in fv[off:end]):
                errs.append(f"free space at {off:#x} is not all FF")
            break
        size = ffsr.u24(fv, off + 0x14)
        if size < 24 or off + size > end:
            errs.append(f"bad size {size:#x} at {off:#x}")
            break
        if off % 8:
            errs.append(f"unaligned file at {off:#x}")
        # AMI's FFS headers sum to 0xA2 (checksum seeded with 0xAA), not to
        # the EDK2 0x00. Accept both conventions.
        if sum(hdr) & 0xFF not in (0x00, 0xA2):
            errs.append(f"header checksum invalid at {off:#x}")
        n += 1
        off = align8(off + size)
    return errs


def pad_file(size):
    """An FFS pad file of exactly `size` bytes."""
    if size < 24:
        raise ValueError(f"pad file too small: {size:#x}")
    hdr = bytearray(24)
    hdr[0:16] = b"\xff" * 16
    hdr[0x12] = 0xF0
    hdr[0x13] = 0x00
    hdr[0x14:0x17] = size.to_bytes(3, "little")
    hdr[0x17] = 0xF8
    hdr[0x11] = 0xAA
    # Match AMI's convention (every stock FFS header sums to 0xA2).
    hdr[0x10] = (0xA2 - sum(hdr)) & 0xFF
    return bytes(hdr) + b"\xff" * (size - 24)


def is_pad(guid_bytes):
    return bytes(guid_bytes) == b"\xff" * 16


def ffs_name(g, names):
    return names.get(str(uuid.UUID(bytes_le=bytes(g))).upper(), "")


def entry_list(buf, base):
    out = []
    for off, hdr, size, g in ffsr.iter_ffs(buf, base):
        if is_pad(g) and size >= (1 << 24):
            continue  # trailing free space
        out.append({"off": off, "hdr": hdr, "size": size, "guid": bytes(g)})
    return out


def repack_entries(header, entries, extra):
    """Lay files out after `header`, 8-byte aligned. Returns bytes."""
    out = bytearray(header)
    for e in entries:
        blob = bytes(e["data"])
        out += blob + b"\xff" * (align8(len(blob)) - len(blob))
    for blob in extra:
        out += blob + b"\xff" * (align8(len(blob)) - len(blob))
    return bytes(out)


def build_pei(rom, base, length, drops, names, donor, log_lines):
    hdr_len = u16(rom, base + 0x30)
    # The FV extended header (name GUID) sits at ExtHeaderOffset, which AMI
    # places inside the first pad file. Preserve it verbatim, or UEFITool
    # rejects the volume.
    all_ents = entry_list(rom, base)
    prefix_end = hdr_len
    ext_off = u16(rom, base + 0x34)
    if ext_off:
        # Preserve the whole file that contains the extended header.
        for e in all_ents:
            if e["off"] <= base + ext_off < e["off"] + e["size"]:
                prefix_end = max(prefix_end, e["off"] + e["size"] - base)
    prefix = bytes(rom[base:base + prefix_end])
    prefix += b"\xff" * (align8(len(prefix)) - len(prefix))
    header = prefix
    first_file = base + len(prefix)
    ents = [e for e in all_ents if e["off"] >= first_file]
    top = None
    for e in ents:
        if e["off"] + e["size"] == base + length:
            top = e
    if top is None:
        raise SystemExit("PEI FV: no Volume Top File at the end")
    body_ents = [e for e in ents if e is not top]

    # Name-based removal.
    keep = []
    for e in body_ents:
        nm = ffs_name(e["guid"], names)
        if is_pad(e["guid"]):
            continue  # pads are rebuilt from scratch
        if any(r.search(nm) for r in drops) \
                or (donor and not KEEP_V1_AGESA and V1_AGESA_PEI.search(nm)
                    and not (KEEP_CPU_INIT and nm == "AmdProcessorInitPeim")):
            log_lines.append(f"PEI drop {nm or str(uuid.UUID(bytes_le=e['guid']))} "
                             f"({e['size']} B)")
            continue
        e["data"] = bytes(rom[e["off"]:e["off"] + e["size"]])
        e["name"] = nm
        keep.append(e)

    if donor is None:
        # Deletion-only mode: leave every offset untouched by replacing
        # each dropped file with a same-size pad. No PEI module moves.
        out = bytearray(rom)
        kept = {e["off"] for e in keep}
        n = 0
        for e in body_ents:
            if e["off"] in kept or is_pad(e["guid"]):
                continue
            out[e["off"]:e["off"] + e["size"]] = pad_file(e["size"])
            n += 1
        errs = check_volume(bytes(out), base, length)
        if errs:
            raise SystemExit("PEI: rebuilt volume invalid:\n  " + "\n  ".join(errs))
        log_lines.append(f"PEI: {n} files replaced by pads in place")
        return out

    inserted = []
    if donor:
        existing_guids = {e["guid"] for e in keep}
        existing_names = {e["name"]: e for e in keep if e["name"]}
        # Index every PEI module in the donor tree by GUID and by name.
        donor_mods = []
        for dp, dn, _ in os.walk(donor):
            for d in dn:
                if not re.match(r"^\d+ ", d):
                    continue
                info = os.path.join(dp, d, "info.txt")
                if not os.path.exists(info):
                    continue
                txt = open(info, errors="ignore").read()
                if "Type: File" not in txt or "Subtype: PEI" not in txt:
                    continue
                nm = re.sub(r"^\d+ ", "", d)
                g = re.search(r"File GUID: (\S+)", txt)
                if g:
                    donor_mods.append((nm, g.group(1).upper(),
                                       os.path.join(dp, d)))
        if MANIFEST is not None:
            specs = []
            for line in open(MANIFEST):
                line = line.split("#", 1)[0].strip()
                if line:
                    specs.append(line.upper())
            cand = []
            seen = set()
            for spec in specs:
                hits = [(nm, g, path) for nm, g, path in donor_mods
                        if g == spec or nm.upper() == spec]
                if not hits:
                    raise SystemExit(f"--v9-manifest: no donor module matches {spec}")
                if len(hits) > 1 and not spec.count("-"):
                    raise SystemExit(f"--v9-manifest: ambiguous name {spec}: {hits}")
                nm, g, path = hits[0]
                if g in seen:
                    continue
                seen.add(g)
                cand.append((nm, g, path))
        else:
            cand = []
            seen = set()
            for nm, g, path in sorted(donor_mods):
                if not V9_PEI_KEEP.search(nm) or V9_PEI_DROP.search(nm):
                    continue
                if g in seen:
                    continue
                seen.add(g)
                cand.append((nm, g, path))
        for nm, want_g, mod_path in cand:
            try:
                ffs, guid, subtype, ftype = ffsa.assemble_dir(mod_path, 0x06)
            except (FileNotFoundError, ValueError) as exc:
                log_lines.append(f"PEI skip {nm}: {exc}")
                continue
            if str(guid).upper() != want_g:
                raise SystemExit(f"donor GUID mismatch for {nm}: {guid} != {want_g}")
            # ffsa builds an EDK2 checksum (header sums to 0); AMI headers
            # sum to 0xA2.
            ffs = bytearray(ffs)
            ffs[0x10] = (ffs[0x10] + 0xA2) & 0xFF
            ffs = bytes(ffs)
            if guid.bytes_le in existing_guids:
                if MANIFEST is None:
                    log_lines.append(f"PEI skip {nm}: GUID already present")
                    continue
                # Explicit manifest entry: replace the base module in place
                # by GUID (names can be ambiguous between family variants).
                old = next((e for e in keep if e["guid"] == guid.bytes_le), None)
                if old is not None:
                    keep.remove(old)
                    log_lines.append(f"PEI replace {nm}: removed old "
                                     f"{old['size']} B, inserting {len(ffs)} B")
                else:
                    # An earlier manifest entry already inserted this GUID.
                    continue
            else:
                log_lines.append(f"PEI insert {nm}: {len(ffs)} B")
            if INERT_V9 is True or (INERT_V9
                                    and INERT_V9.search(nm)):
                ffs = inert_depex(ffs, nm, log_lines)
            elif DEPEX_SUBS:
                ffs = sub_depex(ffs, nm, DEPEX_SUBS, log_lines)
            inserted.append(ffs)
            existing_guids.add(guid.bytes_le)
        ins_guids = [bytes(f[0:16]) for f in inserted]
        if len(set(ins_guids)) != len(ins_guids):
            raise SystemExit("PEI: duplicate GUID in the inserted set")

    top_off = top["off"]
    old_pad = sum(e["size"] for e in body_ents if is_pad(e["guid"]))
    used = len(header) + sum(align8(len(e["data"])) for e in keep) \
        + sum(align8(len(x)) for x in inserted)
    pad_size = top_off - base - used
    if pad_size < 0:
        raise SystemExit(f"PEI volume overflow by {-pad_size} B: "
                         f"would have to delete the AP pad")
    extra = list(inserted)
    if pad_size:
        if pad_size < 24:
            raise SystemExit(f"PEI: leftover {pad_size} B cannot hold a pad header")
        extra.append(pad_file(pad_size))
    log_lines.append(f"PEI pad/free region: {pad_size:,} B (was {old_pad:,} B)")
    new = repack_entries(header, keep, extra)
    assert len(new) == top_off - base
    out = bytearray(rom)
    out[base:top_off] = new
    errs = check_volume(bytes(out), base, length)
    if errs:
        raise SystemExit("PEI: rebuilt volume invalid:\n  " + "\n  ".join(errs))
    return out


APRIORI_GUIDS = {
    # DXE APRIORI file in the LZMA DXE volume; its raw section lists, in
    # dispatch order, the files the dispatcher must start in a fixed order.
    uuid.UUID("fc510ee7-ffdc-11d4-bd41-0080c73c8881").bytes_le,
}


def fix_apriori(blob, dropped, log_lines):
    """Remove dangling GUIDs from a DXE APRIORI file; fix sizes/checksums."""
    hdr = bytearray(blob[:24])
    body = blob[24:]
    out = bytearray()
    p = 0
    changed = 0
    while p + 4 <= len(body):
        ssz = ffsr.u24(body, p)
        if ssz < 4 or p + ssz > len(body):
            return blob, 0
        sec = bytearray(body[p:p + ssz])
        if sec[3] == 0x19:  # EFI_SECTION_RAW
            payload = bytes(sec[4:])
            if len(payload) % 16 == 0:
                keep = [payload[i:i + 16] for i in range(0, len(payload), 16)
                        if payload[i:i + 16] not in dropped]
                if len(keep) != len(payload) // 16:
                    changed += len(payload) // 16 - len(keep)
                    payload = b"".join(keep)
                    sec = bytearray(4) + bytearray(payload)
                    sec[0:3] = len(sec).to_bytes(3, "little")
                    sec[3] = 0x19
        out += sec
        p += ssz
    if not changed:
        return blob, 0
    # Keep the file's original length so no other file in the volume moves
    # because of the shortened apriori list; the extra bytes are section
    # padding (0xFF), which the dispatcher stops on.
    if len(out) < len(body):
        out += b"\xff" * (len(body) - len(out))
    hdr[0x14:0x17] = (24 + len(out)).to_bytes(3, "little")
    hdr[0x10] = 0
    hdr[0x10] = (0xA2 - sum(hdr)) & 0xFF
    log_lines.append(f"DXE apriori: removed {changed} dangling GUID entr"
                     f"{'y' if changed == 1 else 'ies'}")
    return bytes(hdr) + bytes(out), changed


KEEP_APRIORI = False
BLANK_DXE = False  # replace DXE drops with same-size pad files (no layout shift)
SHRINK_DXE = False  # unused; --shrink-dxe refuses at the CLI (tests 9-11)
ICE_VAR_OFFSET = 0x2C   # Setup varstore (GUID EC87D643..., id 1) offset from IFR
ICE_FULL_SPEED = 2      # ICE Performance Modes: 0 Acoustic, 1 Thermal, 2 Full Speed
APPLY_DEFAULTS = True   # --no-defaults disables the default-settings patch


def patch_ice_nvar(rom, start, end, log_lines, depth=0):
    """Walk AMI NVAR entries in [start, end) and set the ICE Performance
    Modes byte in every 'Setup' variable to Full Speed. StdDefaults' body
    is itself an NVAR entry list, so recurse into it. When a top-level
    Setup changes, rewrite the store's LastCheckSum to the AMI byte sum
    (the value the BIOS itself writes after Setup changes; a stale one
    triggers Error 162 "Setup data integrity check failure")."""
    pos = start
    patched = 0
    changed_setup = None
    while pos + 12 <= end and bytes(rom[pos:pos + 4]) == b"NVAR":
        size = u16(rom, pos + 4)
        if size < 12 or pos + size > end:
            break
        nend = bytes(rom[pos + 11:pos + 64]).find(b"\0")
        if nend < 0:
            break
        nm = bytes(rom[pos + 11:pos + 11 + nend]).decode("ascii", "replace")
        hdrlen = 11 + nend + 1
        body = pos + hdrlen
        blen = size - hdrlen
        if nm == "Setup" and blen > ICE_VAR_OFFSET:
            old = rom[body + ICE_VAR_OFFSET]
            if old != ICE_FULL_SPEED:
                rom[body + ICE_VAR_OFFSET] = ICE_FULL_SPEED
                log_lines.append(
                    f"default ICE Performance Modes = Full Speed "
                    f"({'nested ' if depth else ''}Setup @{body + ICE_VAR_OFFSET:#x}: "
                    f"{old} -> {ICE_FULL_SPEED})")
                patched += 1
                changed_setup = (body, blen)
        elif nm == "StdDefaults":
            patched += patch_ice_nvar(rom, body, body + blen, log_lines, depth + 1)
        pos += size
    if changed_setup is not None:
        checksum = sum(rom[changed_setup[0]:changed_setup[0] + changed_setup[1]]) & 0xFFFF
        pos = start
        while pos + 12 <= end and bytes(rom[pos:pos + 4]) == b"NVAR":
            size = u16(rom, pos + 4)
            if size < 12 or pos + size > end:
                break
            nend = bytes(rom[pos + 11:pos + 64]).find(b"\0")
            if nend < 0:
                break
            nm = bytes(rom[pos + 11:pos + 11 + nend]).decode("ascii", "replace")
            hdrlen = 11 + nend + 1
            body = pos + hdrlen
            blen = size - hdrlen
            if nm == "LastCheckSum" and blen >= 2:
                old = u16(rom, body)
                rom[body:body + 2] = checksum.to_bytes(2, "little")
                log_lines.append(
                    f"default LastCheckSum @{body:#x}: {old:#06x} -> {checksum:#06x}")
            pos += size
    return patched


def apply_default_settings(rom, log_lines):
    """Apply build-time default settings to both 128 KiB NVAR stores."""
    total = 0
    for base in (0x37000, 0x57000):
        start = rom.find(b"NVAR", base, base + 0x200)
        if start < 0:
            log_lines.append(f"defaults: no NVAR entry in store @{base:#x}")
            continue
        total += patch_ice_nvar(rom, start, base + 0x20000, log_lines)
    if total == 0:
        log_lines.append("defaults: ICE byte already Full Speed everywhere")


KEEP_V1_AGESA = False  # --v9-keep-v1: keep the V1 AGESA PEIMs alongside the V9 insert
KEEP_CPU_INIT = False  # --v9-keep-cpu-init: keep only V1 AmdProcessorInitPeim (microcode loader)
INERT_V9 = False  # --v9-inert [REGEX]: rewrite the matching V9 inserts'
                  # PEI depex to unsatisfiable (no argument: every insert)
DEPEX_SUBS = []  # --v9-depex-sub OLD=NEW (UUID or 8-hex prefix), repeatable


def patch_dxe(rom, names, drops, log_lines):
    """Drop modules from the nested LZMA DXE volume, repack, recompress."""
    # Find the LZMA section whose payload is the big DXE FV.
    target = None
    for base, _ in [(MAIN_FV_BASE, None)]:
        for off, hdr, size, _g in ffsr.iter_ffs(rom, base):
            p = off + hdr
            end = off + size
            while p + 4 <= end:
                ssz = ffsr.u24(rom, p)
                if ssz in (0, 0xFFFFFF) or p + ssz > end:
                    break
                if rom[p + 3] == 0x02 and bytes(rom[p + 4:p + 20]) == ffsr.LZMA_GUID:
                    body = bytes(rom[p + 0x18:p + ssz])
                    try:
                        data, filt = ffsr._lzma_decompress(body)
                    except Exception:
                        p = (p + ssz + 3) & ~3
                        continue
                    if data.find(b"_FVH") >= 0 and len(data) > 0x100000:
                        target = (p, ssz, body, data, filt)
                        break
                p = (p + ssz + 3) & ~3
            if target:
                break
    if not target:
        raise SystemExit("DXE: compressed volume not found")
    p, ssz, body, data, filt = target
    fv_base = data.find(b"_FVH") - 0x28
    fv_len = u64(data, fv_base + 0x20)
    hdr_len = u16(data, fv_base + 0x30)
    header = bytes(data[fv_base:fv_base + hdr_len])
    ents = entry_list(data, fv_base)
    keep = []
    dropped = set()
    vol_end = fv_base + fv_len
    for e in ents:
        nm = ffs_name(e["guid"], names)
        if is_pad(e["guid"]):
            if e["off"] + e["size"] >= vol_end:
                continue  # trailing free space, refilled with 0xFF below
            # Keep in-volume pad files verbatim: the leading "Padding file"
            # carries data after its header, so it is not plain filler.
            e["data"] = bytes(data[e["off"]:e["off"] + e["size"]])
            keep.append(e)
            continue
        if any(r.search(nm) for r in drops):
            if BLANK_DXE:
                # Blank the module in place: same size, same offset, so no
                # file after it moves. Separates "module absent" from
                # "repack shifted offsets".
                e["data"] = pad_file(e["size"])
                keep.append(e)
                log_lines.append(f"DXE blank {nm} ({e['size']} B)")
                continue
            log_lines.append(f"DXE drop {nm} ({e['size']} B)")
            dropped.add(e["guid"])
            continue
        e["data"] = bytes(data[e["off"]:e["off"] + e["size"]])
        keep.append(e)
    if dropped and not KEEP_APRIORI:
        for e in keep:
            if e["guid"] in APRIORI_GUIDS:
                e["data"], _ = fix_apriori(e["data"], dropped, log_lines)
    new_fv = bytearray(header)
    for e in keep:
        blob = e["data"]
        new_fv += blob + b"\xff" * (align8(len(blob)) - len(blob))
    new_fv += b"\xff" * (fv_len - len(new_fv))
    errs = check_volume(bytes(new_fv), 0, fv_len)
    if errs:
        raise SystemExit("DXE: rebuilt volume invalid:\n  " + "\n  ".join(errs))
    new_data = bytes(data[:fv_base]) + bytes(new_fv)
    new_body = ffsr._lzma_compress(new_data, filt, len(body))
    if new_body is None:
        raise SystemExit("DXE: recompressed payload does not fit the slot")
    out = bytearray(rom)
    out[p + 0x18:p + ssz] = new_body
    log_lines.append(f"DXE: {len(ents)} entries -> {len(keep)}, "
                     f"{len(body):,} B slot, recompressed {len(new_body):,} B "
                     f"(decoded {len(new_data):,} B)")
    return out


def main():
    global VERBOSE, KEEP_APRIORI, BLANK_DXE, KEEP_V1_AGESA, KEEP_CPU_INIT, INERT_V9, DEPEX_SUBS, APPLY_DEFAULTS, MANIFEST
    args = sys.argv[1:]
    drops = []
    donor = tree = None
    verbose = False
    pos = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--drop":
            drops.append(re.compile(args[i + 1]))
            i += 2
        elif a == "--v9-insert":
            donor = args[i + 1]
            i += 2
        elif a == "--v9-manifest":
            global MANIFEST
            MANIFEST = args[i + 1]
            i += 2
        elif a == "--tree":
            tree = args[i + 1]
            i += 2
        elif a == "--keep-apriori":
            KEEP_APRIORI = True
            i += 1
        elif a == "--no-defaults":
            APPLY_DEFAULTS = False
            i += 1
        elif a == "--dxe-blank":
            BLANK_DXE = True
            i += 1
        elif a == "--v9-keep-v1":
            KEEP_V1_AGESA = True
            i += 1
        elif a == "--v9-keep-cpu-init":
            KEEP_CPU_INIT = True
            i += 1
        elif a == "--v9-depex-sub":
            spec = args[i + 1]
            if "=" not in spec:
                print("--v9-depex-sub expects OLD=NEW", file=sys.stderr)
                return 2
            old_s, new_s = spec.split("=", 1)
            def pg(s):
                try:
                    return uuid.UUID(s).bytes_le
                except ValueError:
                    m = [g for g in (uuid.UUID(x) for x in [
                        "4a99b0fc-494e-c49e-5097-b7a1ef8b4569",
                        "a1192fdd-bf51-49cb-9767-8781df7abb8c",
                        "977f787b-b3cd-47b8-b8e9-7644d1cb6ef2",
                        "01f34d25-4de2-23ad-3ff3-36353ff323f1",
                        "2ab86ef5-ecb5-4134-b556-3854ca1fe1b4",
                        "cf9f89c0-a9ea-4e86-8070-fe6f00113366",
                        "060212b6-101c-43ba-a034-0c63e94e73ad",
                        "b5c44b35-2f12-4956-8899-8122b15e0e46",
                        "04126c85-5c4e-458f-abc1-29f1f7da365e",
                        "5f02b45f-a78e-4462-ba08-c0c907fd6568",
                        "d030fc8c-31d3-4eee-9057-000b45ecef69",
                        "f9c1ef1c-09f1-44cc-8c71-4d56bf6fdcfc",
                        "c3902c7a-424a-435d-9a18-7b9ba3ebd596",
                        "e54e6e84-020b-4081-8156-37e9c62c1ed6",
                    ]) if str(g).startswith(s.lower())]
                    if len(m) != 1:
                        raise SystemExit(f"--v9-depex-sub: cannot resolve {s}")
                    return m[0].bytes_le
            DEPEX_SUBS.append((pg(old_s), pg(new_s),
                               f"{old_s[:8]}->{new_s[:8]}"))
            i += 2
        elif a == "--v9-inert":
            # Optional REGEX argument: inert only the matching inserts.
            if i + 1 < len(args) and not args[i + 1].startswith("--"):
                INERT_V9 = re.compile(args[i + 1])
                i += 2
            else:
                INERT_V9 = True
                i += 1
        elif a == "--shrink-dxe":
            print("--shrink-dxe is disabled: disproven by transplant-log "
                  "flash tests 9-11.\n"
                  "Any change to the FVMAIN_COMPACT size declarations is "
                  "fatal on this firmware:\n"
                  "  - FFS file size shrunk: the main-FV walk ends early and "
                  "hides the trailing\n"
                  "    files (setup OK, boot launch dead - tests 9/10)\n"
                  "  - section shrunk, file size stock: no POST at all "
                  "(test 11)\n"
                  "A shorter stream 0xFF-padded inside the stock slot boots "
                  "(probe1, blank), so the\n"
                  "slot headroom from --dxe-blank is the insertion budget; "
                  "nothing needs to shrink.",
                  file=sys.stderr)
            return 2
        elif a in ("-v", "--verbose"):
            verbose = True
            i += 1
        else:
            pos.append(a)
            i += 1
    if len(pos) != 2:
        print(__doc__)
        return 2
    VERBOSE = verbose
    base_path, out_path = pos
    rom = bytearray(open(base_path, "rb").read())
    if len(rom) != 8 * 1024 * 1024:
        print(f"expected 8 MiB, got {len(rom):#x}")
        return 2
    names = name_map(tree) if tree else {}
    log_lines = []

    pei = check_fv(rom, PEI_FV_BASE, PEI_FV_LEN)
    rom = build_pei(rom, pei[0], pei[1], drops, names, donor, log_lines)
    rom = patch_dxe(rom, names, drops, log_lines)
    if APPLY_DEFAULTS:
        apply_default_settings(rom, log_lines)

    for line in log_lines:
        print(line)
    if not any("drop" in l or "insert" in l or "replace" in l for l in log_lines):
        print("nothing matched: check --tree and --drop")
        return 1
    out = bytes(rom)
    open(out_path, "wb").write(out)
    print(f"wrote {out_path}: {len(out):,} B, sha256 {hashlib.sha256(out).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
