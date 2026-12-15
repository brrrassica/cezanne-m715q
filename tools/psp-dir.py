#!/usr/bin/env python3
"""List AMD PSP directories and their payloads in a SPI flash image.

Usage: psp-dir.py <image> [--entries]

Finds every $PSP directory, validates its 16-byte entries against the
image, and prints the payload size and flash ranges. PSP entries store the
address in the SPI MMIO window, which for an image of N bytes is based at
(4 GiB - N); the tool subtracts that base to report flash offsets.

With --entries, prints every validated entry (type, size, offset, end).
The final summary is the union of all valid ranges, so duplicate primary
and recovery directories are counted once.
"""
import struct
import sys

SIG = b"$PSP"
ENTRY = struct.Struct("<IIII")  # type, size, address low, address high


def find_dirs(rom: bytes):
    base = (1 << 32) - len(rom)
    dirs = []
    pos = rom.find(SIG)
    while pos != -1:
        entries = []
        for k in range(64):
            off = pos + 0x10 + k * ENTRY.size
            if off + ENTRY.size > len(rom):
                break
            typ, size, lo, hi = ENTRY.unpack_from(rom, off)
            if typ == 0xFFFFFFFF and size == 0xFFFFFFFF:
                break
            addr = (hi << 32) | lo
            start = addr - base
            if size not in (0, 0xFFFFFFFF) and 0 <= start and start + size <= len(rom):
                entries.append((typ, size, start))
        # A real directory has a run of plausible entries; random $PSP
        # strings inside payloads do not.
        if len(entries) >= 3:
            dirs.append((pos, entries))
        pos = rom.find(SIG, pos + 1)
    return base, dirs


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--entries"]
    if len(args) != 1:
        print(__doc__)
        return 2
    with open(args[0], "rb") as f:
        rom = f.read()

    base, dirs = find_dirs(rom)
    print(f"image {len(rom)} bytes, SPI MMIO base {base:#010x}, "
          f"{len(dirs)} valid $PSP director{'y' if len(dirs) == 1 else 'ies'}")

    ranges = []
    for n, (pos, entries) in enumerate(dirs):
        total = sum(size for _, size, _ in entries)
        print(f"\ndirectory {n} @ {pos:#08x}: {len(entries)} entries, "
              f"payload {total:#x} ({total / 1024:.0f} KiB)")
        if "--entries" in sys.argv:
            for typ, size, start in entries:
                print(f"  type {typ:#05x}  size {size:#08x}  "
                      f"{start:#08x}-{start + size:#08x}")
        ranges += [(s, s + z) for _, z, s in entries]

    ranges.sort()
    merged = []
    for start, end in ranges:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    unique = sum(end - start for start, end in merged)
    print(f"\nunion: {unique:#x} ({unique / 1024:.0f} KiB) "
          f"in {len(merged)} ranges")
    return 0


if __name__ == "__main__":
    sys.exit(main())
