#!/usr/bin/env python3
"""Report and prune the flash budget of a UEFIExtract tree.

Usage: size-budget.py <tree> [--drop REGEX]... [--compress RATIO] [--top N]

Walks the tree, keeps only PEI/DXE/SMM modules, dedupes them by
(name, subtype), and prints the unique byte total split into PEI and
DXE/SMM. Container records (volume images, pads, raw sections) are not
counted, so the total never exceeds the image size. --drop removes every
module whose name matches any REGEX and reports what is left. --compress
scales the DXE/SMM total to estimate its on-flash cost when the DXE
volume is LZMA-compressed (measured 3.32x on the Gen 1 M715q image).

Sizes are uncompressed module payloads from info.txt, so they are an
upper bound on flash cost, not an exact image measurement.
"""
import argparse
import collections
import re
import sys
from pathlib import Path

PEI = {"PEI module", "PEI core"}
DXE = {"DXE driver", "SMM module", "DXE core"}


def walk(root: Path):
    best = {}
    for info in root.rglob("info.txt"):
        d = {}
        for line in info.read_text(errors="replace").splitlines():
            if ": " in line:
                k, v = line.split(": ", 1)
                if k in ("Type", "Subtype", "Text", "File GUID", "Full size") \
                        and k not in d:
                    d[k] = v
        if d.get("Type") != "File":
            continue
        m = re.match(r"([0-9A-Fa-f]+)h \((\d+)\)", d.get("Full size", ""))
        size = int(m.group(2)) if m else 0
        sub = d.get("Subtype", "")
        if sub not in PEI and sub not in DXE:
            continue  # containers, sections, pads: counted by the parent
        name = d.get("Text") or d.get("File GUID", "(unknown)")
        key = (name, sub)
        if key not in best or size > best[key]:
            best[key] = size
    return best


def totals(items):
    pei = sum(s for (_, sub), s in items.items() if sub in PEI)
    dxe = sum(s for (_, sub), s in items.items() if sub in DXE)
    other = sum(items.values()) - pei - dxe
    return pei, dxe, other


def mib(n):
    return f"{n / 2**20:.2f} MiB"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tree")
    ap.add_argument("--drop", action="append", default=[], metavar="REGEX")
    ap.add_argument("--compress", type=float, default=1.0,
                    help="on-flash factor for DXE/SMM (default 1.0)")
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    root = Path(args.tree)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    items = walk(root)
    pei, dxe, other = totals(items)
    print(f"tree: {root}")
    print(f"unique modules: {len(items)}, total {mib(pei + dxe + other)}")
    print(f"  PEI     {pei:10,d} B  {mib(pei)}")
    print(f"  DXE/SMM {dxe:10,d} B  {mib(dxe)}")
    print(f"  other   {other:10,d} B  {mib(other)}")

    if args.drop:
        # Case-sensitive: module names are consistently cased, and family
        # tags like RV/ZP/RN would otherwise match inside ordinary words.
        patterns = [re.compile(p) for p in args.drop]
        dropped = {k: s for k, s in items.items()
                   if any(p.search(k[0]) for p in patterns)}
        dpei, ddxe, dother = totals(dropped)
        print(f"\ndropped {len(dropped)} modules, {mib(dpei + ddxe + dother)}"
              f" (PEI {mib(dpei)}, DXE/SMM {mib(ddxe)})")
        for (name, sub), size in sorted(dropped.items(), key=lambda kv: -kv[1])[:args.top]:
            print(f"  -{size:9,d}  {sub:14s} {name}")
        items = {k: s for k, s in items.items() if k not in dropped}
        pei, dxe, other = totals(items)

    if args.compress != 1.0:
        on_flash = dxe / args.compress
        print(f"\non-flash estimate at {args.compress:.2f}:1 for DXE/SMM:")
        print(f"  PEI     {mib(pei)} (stored uncompressed)")
        print(f"  DXE/SMM {mib(dxe)} -> {mib(on_flash)}")
        print(f"  total   {mib(pei + on_flash + other)}")

    print(f"\nremaining {len(items)} modules, top {args.top}:")
    for (name, sub), size in sorted(items.items(), key=lambda kv: -kv[1])[:args.top]:
        print(f"  {size:9,d}  {sub:14s} {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
