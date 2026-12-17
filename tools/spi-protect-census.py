#!/usr/bin/env python3
"""Census: which firmware modules combine the FCH SPI BAR immediate with
the arbiter clear-masks?

Finds, for every FFS file in the decoded nested DXE FV and the PEI FV,
whether its body contains the SPI BAR immediate 0xfec10000 and/or the
CNTRL0 clear masks 0xff3fffff (clears SpiAccessMacRomEn|SpiHostAccessRomEn)
and 0xffbfffff (clears SpiAccessMacRomEn only). The 0xffbfffff constant is
common in unrelated data; the SPI BAR immediate combined with 0xff3fffff in
code is the signature of the runtime SPI lockdown arming (see
transplant-log "OS flashing campaign").

Usage: spi-protect-census.py <decoded-dxe.fv> <rom> <base-tree> [<donor-tree>...]
"""
import re
import sys

import importlib.util
import os


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)), path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ffsr = load("ffsr", "ffs-replace.py")
gb = load("gb", "gen1-build.py")

dxe_path, rom_path, tree, *extra_trees = sys.argv[1:]
names = gb.name_map(tree)
for t in extra_trees:
    names.update(gb.name_map(t))

BAR = b"\x00\x00\xc1\xfe"        # 0xfec10000 as a 32-bit immediate lane
M23 = b"\xff\xff\x3f\xff"        # AND imm32 0xff3fffff
M22 = b"\xff\xff\xbf\xff"        # AND imm32 0xffbfffff


def scan(tag, data, base):
    for off, hdr, size, g in ffsr.iter_ffs(data, base):
        if gb.is_pad(g):
            continue
        nm = gb.ffs_name(g, names)
        body = bytes(data[off + 24:off + size])
        hits = {
            "BAR": body.find(BAR),
            "m23": body.find(M23),
            "m22": body.find(M22),
        }
        if any(v >= 0 for v in hits.values()):
            pretty = " ".join(f"{k}@{v:#x}" if v >= 0 else f"{k}=-" for k, v in hits.items())
            print(f"{tag:3s} {nm:38s} {pretty}")


dxe = open(dxe_path, "rb").read()
scan("DXE", dxe, dxe.find(b"_FVH") - 0x28)
rom = open(rom_path, "rb").read()
scan("PEI", rom, 0x680000)
