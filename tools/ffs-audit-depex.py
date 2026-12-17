#!/usr/bin/env python3
"""PEI depex cross-reference for inserted modules.

Answers: can the inserted PEIMs dispatch on the target image? A depex PUSH
is satisfiable only if some PEIM's *body* installs that PPI (the GUID
appears in its TE/PE32 image bytes), or if the PPI is installed outside the
FV (SEC/PEI-core handoff) - the latter is only provable by a stock image
that boots with PEIMs depending on it.

Run from the repo root. Results printed for the 8 MiB s2dual control image
and the 2400GE donor (audit of 2026-12-17, transplant-log "PEI insert
header audit").
"""
import collections
import importlib.util
import os
import re
import uuid

ROOT = os.path.expanduser("~/projects/cezanne-m715q")
os.chdir(ROOT)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ffsr = load("ffsr", "tools/ffs-replace.py")

PEI = 0x680000
NAME = lambda g: str(uuid.UUID(bytes_le=bytes(g))).upper()
GSHORT = lambda g: str(uuid.UUID(bytes_le=bytes(g)))

# PPI installed by SEC/PEI-core handoff: referenced by the depex of all 73
# stock PEIMs (incl. apriori-dispatched PcdPeim) with no in-FV body hit;
# the stock image boots, so it is satisfied in pass 1.
EXTERNAL_PPI = {"01f34d25-4de2-23ad-3ff3-36353ff323f1"}


def files(rom, base):
    return [dict(off=o, size=s, guid=bytes(g))
            for o, h, s, g in ffsr.iter_ffs(rom, base)]


def name_map(tree):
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


def depex_payload(rom, f):
    end = f["off"] + f["size"]
    p = f["off"] + 0x18
    while p + 4 <= end:
        sz = ffsr.u24(rom, p)
        t = rom[p + 3]
        if not (4 <= sz <= end - p):
            return None
        if t == 0x1B:
            return rom[p + 4:p + sz], p + 4 - f["off"]
        p = (p + sz + 3) & ~3
    return None


def in_depex_section(f, dpl, abs_off):
    return f["off"] + dpl[1] <= abs_off < f["off"] + dpl[1] + len(dpl[0])


def occurrences(rom, lo, hi, gbytes):
    hits, i = [], rom.find(gbytes, lo, hi)
    while i != -1:
        hits.append(i)
        i = rom.find(gbytes, i + 1, hi)
    return hits


def parse_depex(pl):
    out, i = [], 0
    while i < len(pl):
        op = pl[i]
        i += 1
        if op == 0x02:
            out.append(("PUSH", GSHORT(pl[i:i + 16])))
            i += 16
        elif op in {0x03: "AND", 0x04: "OR", 0x05: "NOT", 0x06: "TRUE",
                    0x07: "FALSE", 0x08: "END"}:
            out.append((None if op == 0x02 else {0x03: "AND", 0x04: "OR",
                        0x05: "NOT", 0x06: "TRUE", 0x07: "FALSE",
                        0x08: "END"}[op], None))
        else:
            out.append(("??", op))
    return out


v0 = open("roms/m715q-8m-v0.rom", "rb").read()
s2d = open("roms/m715q-8m-s2dual.rom", "rb").read()

NM = name_map("roms/m715q-8m-v0.rom.dump")
NMD = name_map("donors/dumps/m715q-10vh-2400ge")

fv0 = files(v0, PEI)
fs2 = files(s2d, PEI)
gv0 = {f["guid"] for f in fv0}
inserts = [f for f in fs2 if f["guid"] not in gv0 and f["guid"] != b"\xff" * 16]
iname = {f["off"]: NMD.get(NAME(f["guid"]), NAME(f["guid"])[:8]) for f in inserts}
ins_lo = min(iname)
ins_hi = max(f["off"] + f["size"] for f in inserts)

# Donor module bodies (concatenated section blobs), keyed by module name.
donor = "donors/dumps/m715q-10vh-2400ge"
dbodies = []
for dp, dn, _ in os.walk(donor):
    for d in dn:
        info = os.path.join(dp, d, "info.txt")
        if not re.match(r"^\d+ ", d) or not os.path.exists(info):
            continue
        if "Type: File" not in open(info, errors="ignore").read():
            continue
        blob = b""
        for sdp, sdn, sfn in os.walk(os.path.join(dp, d)):
            for fn in sfn:
                if fn in ("header.bin", "body.bin"):
                    blob += open(os.path.join(sdp, fn), "rb").read()
        dbodies.append((re.sub(r"^\d+ ", "", d), blob))

all_guids = collections.OrderedDict()
print("== depex expressions of the 11 inserts ==")
for f in inserts:
    pl = depex_payload(s2d, f)
    if not pl:
        print(f"  {iname[f['off']]:<28} NO DEPEX")
        continue
    expr = parse_depex(pl[0])
    expr_s = [f"PUSH({v[:8]}...)" if v else o for o, v in expr]
    print(f"  {iname[f['off']]:<28} {' '.join(expr_s)}")
    for o, v in expr:
        if o == "PUSH":
            all_guids.setdefault(v, None)

print("\n== producer search per depex GUID ==")
prod = {}
for g in all_guids:
    gb = uuid.UUID(g).bytes_le
    v0_body, v0_depex = set(), set()
    for a in occurrences(v0, PEI, PEI + 0x180000, gb):
        f = next(x for x in fv0 if x["off"] <= a < x["off"] + x["size"])
        dpl = depex_payload(v0, f)
        nm = NM.get(NAME(f["guid"]), NAME(f["guid"])[:8])
        (v0_depex if dpl and in_depex_section(f, dpl, a) else v0_body).add(nm)
    ins_body, ins_depex = set(), set()
    for a in occurrences(s2d, ins_lo, ins_hi, gb):
        f = next(x for x in inserts if x["off"] <= a < x["off"] + x["size"])
        dpl = depex_payload(s2d, f)
        nm = iname[f["off"]]
        (ins_depex if dpl and in_depex_section(f, dpl, a) else ins_body).add(nm)
    donor_mods = sorted(nm for nm, blob in dbodies if gb in blob)
    prod[g] = dict(v0_body=v0_body, v0_depex=v0_depex,
                   ins_body=ins_body, ins_depex=ins_depex,
                   donor=donor_mods)
    print(f"\n  {g}")
    print(f"    v0 body producers : {sorted(v0_body) or '-'}")
    print(f"    v0 depex refs     : {len(v0_depex)}")
    print(f"    insert body prod. : {sorted(ins_body) or '-'}")
    print(f"    donor body owners : {donor_mods[:8] or '-'}")

print("\n== dispatchability verdict (body producers only) ==")
for f in inserts:
    pl = depex_payload(s2d, f)
    expr = parse_depex(pl[0])
    missing = []
    for o, v in expr:
        if o != "PUSH" or v in EXTERNAL_PPI:
            continue
        p = prod[v]
        if not p["v0_body"] and not p["ins_body"]:
            missing.append(v[:8])
    tag = ("DISPATCHABLE (all deps produced in-image or external)"
           if not missing else f"BLOCKED, no producer for {missing}")
    print(f"  {iname[f['off']]:<28} {tag}")
