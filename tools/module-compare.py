#!/usr/bin/env python3
"""Compare AMD/CBS AGESA module inventories between two UEFIExtract trees.

Usage: module-compare.py <dumpA> <dumpB>

For each module name (Amd*/Cbs*/Aod*/Bct*/AmiAgesa*/AmiCbs*/AmiCpm*) prints
GUID and size in both trees, and lists modules present in only one tree.
GUIDs are stable across AGESA package versions, so matched names = same
module slot, replaceable in place with UEFITool.
"""
import os
import re
import sys

PREFIX = re.compile(r'^\d+ ((?:Amd|Cbs|Aod|Bct|AmiAgesa|AmiCbs|AmiCpm)[A-Za-z0-9_]*)$')

def collect(root):
    mods = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for d in dirnames:
            m = PREFIX.match(d)
            if not m:
                continue
            p = os.path.join(dirpath, d)
            info = os.path.join(p, 'info.txt')
            if not os.path.exists(info):
                continue
            txt = open(info, errors='ignore').read()
            if 'Type: File' not in txt:
                continue
            g = re.search(r'File GUID: (\S+)', txt)
            s = re.search(r'Full size: (\S+)', txt)
            mods.setdefault(m.group(1), []).append(
                (g.group(1) if g else '?', s.group(1) if s else '?'))
    return mods

def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    a, b = collect(sys.argv[1]), collect(sys.argv[2])
    print(f"{'module':28s} {'A GUID':38s} {'A size':>8s} | {'B GUID':38s} {'B size':>8s}")
    for n in sorted(set(a) & set(b)):
        ag, asz = sorted(a[n])[0]
        bg, bsz = sorted(b[n])[0]
        flag = '' if ag == bg else '  ** GUID DIFFERS **'
        print(f"{n:28s} {ag:38s} {asz:>8s} | {bg:38s} {bsz:>8s}{flag}")
    for label, only in (('A-only', set(a) - set(b)), ('B-only', set(b) - set(a))):
        print(f"\n{label}: {' '.join(sorted(only)) or '-'}")
    return 0

if __name__ == '__main__':
    sys.exit(main())
