#!/usr/bin/env python3
"""Header/section audit: native v0 PEIMs vs inserted V9 files in s2dual."""
import importlib.util, uuid, os, re, collections

ROOT = os.path.expanduser("~/projects/cezanne-m715q")
os.chdir(ROOT)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
ffsr = load("ffsr", "tools/ffs-replace.py")

PEI = 0x680000
NAME = lambda g: str(uuid.UUID(bytes_le=bytes(g))).upper()

def files(rom, base):
    return [dict(off=o, size=s, guid=bytes(g)) for o, h, s, g in ffsr.iter_ffs(rom, base)]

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

def hdrtab(rom, f):
    h = rom[f["off"]:f["off"] + 24]
    d = dict(f)
    d["name"] = NM.get(NAME(h[0:16]), NMD.get(NAME(h[0:16]), NAME(h[0:16])[:8]))
    d.update(type=h[0x12], attr=h[0x13], fcsum=h[0x11], state=h[0x17], hcsum=h[0x10],
             sum8=sum(h) & 0xFF, edk2=(sum(h) - h[0x17] - h[0x11]) & 0xFF)
    return d

def sects(rom, f):
    end = f["off"] + f["size"]; p = f["off"] + 0x18; out = []
    while p + 4 <= end:
        sz = ffsr.u24(rom, p); t = rom[p + 3]
        ok = 4 <= sz <= end - p
        out.append((t, sz, ok))
        if not ok:
            break
        p = (p + sz + 3) & ~3
    return out, end - p

v0 = open("roms/m715q-8m-v0.rom", "rb").read()
s2d = open("roms/m715q-8m-s2dual.rom", "rb").read()

NM = name_map("roms/m715q-8m-v0.rom.dump")
NMD = name_map("donors/dumps/m715q-10vh-2400ge")

fv0 = [hdrtab(v0, f) for f in files(v0, PEI)]
fs2 = [hdrtab(s2d, f) for f in files(s2d, PEI)]

gv0 = {f["guid"] for f in fv0}
inserts = [f for f in fs2 if f["guid"] not in gv0 and f["guid"] != b"\xff" * 16]
pads = [f for f in fs2 if f["guid"] == b"\xff" * 16]
native = [f for f in fs2 if f["guid"] in gv0]

print(f"== v0 PEI FV: {len(fv0)} files | s2dual: {len(fs2)} "
      f"(native {len(native)}, pads {len(pads)}, inserted {len(inserts)}) ==")
print("first 3 files (prefix/ext-header pad preserved?):")
for label, rows, rom in (("v0", fv0, v0), ("s2dual", fs2, s2d)):
    for f in rows[:3]:
        h = rom[f["off"]:f["off"] + 24]
        print(f"  {label} @{f['off']:#x} size {f['size']:>7,} type {h[0x12]:#04x} "
              f"guid {h[0:8].hex()}")

def counter(rows, key):
    return collections.Counter(r[key] for r in rows)

for label, rows in (("v0 native", fv0), ("s2dual native-kept", native),
                    ("s2dual inserted", inserts), ("s2dual pads", pads)):
    if not rows:
        continue
    print(f"\n-- header conventions: {label} ({len(rows)}) --")
    print("  state:", {hex(k): v for k, v in counter(rows, 'state').items()})
    print("  attr :", {hex(k): v for k, v in counter(rows, 'attr').items()})
    print("  fcsum:", {hex(k): v for k, v in counter(rows, 'fcsum').items()})
    print("  hcsum byte10 varies; sum8(all 24):",
          {hex(k): v for k, v in counter(rows, 'sum8').items()})
    print("  edk2 sum-state-fcsum:", {hex(k): v for k, v in counter(rows, 'edk2').items()})
    print("  type :", {hex(k): v for k, v in counter(rows, 'type').items()})

for label, rows, rom in (("v0 native", fv0, v0), ("s2dual inserted", inserts, s2d)):
    slacks = collections.Counter(); seqs = collections.Counter(); depex = 0; bad = []
    for f in rows:
        ss, slack = sects(rom, f)
        slacks[slack] += 1
        seqs[tuple(t for t, _, _ in ss)] += 1
        if any(t == 0x1B for t, _, _ in ss):
            depex += 1
        if any(not ok for _, _, ok in ss):
            bad.append((f["name"], f["off"]))
    print(f"\n-- sections: {label} --")
    print("  chain-fill slack bytes:", dict(slacks), "(0 = chain exactly fills file)")
    print(f"  PEI DEPEX (type 0x1B) present: {depex}/{len(rows)}")
    if bad:
        print("  BAD chains:", bad[:8])
    print("  top sequences:", [([hex(t) for t in s], n) for s, n in seqs.most_common(5)])

print("\n-- inserted files detail --")
for f in sorted(inserts, key=lambda x: x["off"]):
    ss, slack = sects(s2d, f)
    print(f"  {f['off']:#x} {f['size']:>7,} {f['name']:<28} "
          f"sec={[hex(t) for t, _, _ in ss]} slack={slack}")

print("\n-- PE32 sanity + DEPEX payloads of inserts --")
for f in sorted(inserts, key=lambda x: x["off"]):
    end = f["off"] + f["size"]; p = f["off"] + 0x18; mz = "?"; dep = None
    while p + 4 <= end:
        sz = ffsr.u24(s2d, p); t = s2d[p + 3]
        if not (4 <= sz <= end - p):
            break
        if t == 0x10 and mz == "?":
            mz = s2d[p + 4:p + 6] == b"MZ"
        if t == 0x1B and dep is None:
            dep = s2d[p + 4:p + sz].hex()
        p = (p + sz + 3) & ~3
    print(f"  {f['name']:<28} MZ={mz} depex={dep}")

print("\n-- key offsets (v0 vs s2dual) --")
for label, rows in (("v0", fv0), ("s2dual", fs2)):
    for want in ("PeiCore", "DxeIpl", "AmdProcessorInitPeim", "AmdInitPostPeim",
                 "AmdMemCzPei"):
        for f in rows:
            if f["name"] == want:
                print(f"  {label:<7} {want:<22} @{f['off']:#x} size {f['size']:>7,}")
                break

ap = uuid.UUID("1b45cc0a-156a-428a-af62-49864da0e6e6").bytes_le
for f in fv0:
    if f["guid"] == ap:
        p = f["off"] + 0x18; sz = ffsr.u24(v0, p); payload = v0[p + 4:p + sz]
        gl = [NM.get(NAME(payload[i:i + 16]), NAME(payload[i:i + 16])[:8])
              for i in range(0, len(payload) - 15, 16)]
        print(f"\nPEI apriori @{f['off']:#x} ({len(gl)} entries):", gl)

print("\n-- donor native sections per inserted module --")
donor = "donors/dumps/m715q-10vh-2400ge"
mods = {}
for dp, dn, _ in os.walk(donor):
    for d in dn:
        mods[re.sub(r"^\d+ ", "", d)] = os.path.join(dp, d)
for f in sorted(inserts, key=lambda x: x["off"]):
    nm = f["name"]
    mod = mods.get(nm)
    if not mod:
        print(f"  {nm:<28} (dir not found)")
        continue
    txt = open(os.path.join(mod, "info.txt"), errors="ignore").read()
    at = re.search(r"Attributes: (.*)", txt)
    secs = sorted((d for d in os.listdir(mod) if re.match(r"^\d+ ", d)),
                  key=lambda x: int(x.split()[0]))
    parts = []
    for sd in secs:
        it = open(os.path.join(mod, sd, "info.txt"), errors="ignore").read()
        st = re.search(r"Subtype: (.*)", it)
        hb = os.path.getsize(os.path.join(mod, sd, "header.bin")) \
            if os.path.exists(os.path.join(mod, sd, "header.bin")) else 0
        bb = os.path.getsize(os.path.join(mod, sd, "body.bin")) \
            if os.path.exists(os.path.join(mod, sd, "body.bin")) else 0
        parts.append(f"#{sd.split()[0]} {st.group(1).strip() if st else '?'} h{hb} b{bb}")
    print(f"  {nm:<28} attr={at.group(1).strip() if at else '?'} :: " + " | ".join(parts))

print("\n-- native v0 PEIMs (type 0x06): state/attr/depeX cross-tab --")
peims = [f for f in fv0 if f["type"] == 0x06]
wdep = [f for f in peims if any(t == 0x1B for t, _, _ in sects(v0, f)[0])]
print(f"  PEIMs: {len(peims)}, with PEI DEPEX: {len(wdep)}")
for f in peims[:6]:
    print(f"  {f['name']:<28} attr={f['attr']:#04x} state={f['state']:#04x} "
          f"fcsum={f['fcsum']:#04x} sum8={f['sum8']:#04x}")
