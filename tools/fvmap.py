#!/usr/bin/env python3
"""Map UEFI firmware volumes in a ROM and attribute diffs to volumes.

Usage: fvmap.py <romA> [romB]

Prints the FV table of romA (start, end, size, FileSystemGuid). With romB,
also prints regions where the two images differ and which FV each diff
falls into — the integrity argument for a chip dump vs an official image:
static FVs must match byte-for-byte, per-machine regions (NVRAM, PSP NV,
DMI) are expected to differ.
"""
import struct
import sys


def _fv_ok(rom: bytes, base: int) -> bool:
    """Structural sanity for a candidate FV header (same checks as fv-validate.py).

    Filters incidental b"_FVH" matches inside module data: sane header
    length, 16-bit header checksum zero, block map sum == FvLength, and
    the volume must fit inside the ROM.
    """
    if base + 0x38 > len(rom):
        return False
    (hl,) = struct.unpack_from("<H", rom, base + 0x30)
    if hl < 0x38 or hl % 8 or hl > len(rom) - base:
        return False
    if sum(struct.unpack_from("<H", rom, base + i)[0] for i in range(0, hl, 2)) & 0xFFFF:
        return False
    (fv_len,) = struct.unpack_from("<Q", rom, base + 32)
    if base + fv_len > len(rom):
        return False
    bs = 0
    p = base + 0x38
    while p + 8 <= base + hl:
        nb, ln = struct.unpack_from("<II", rom, p)
        if nb == 0 and ln == 0:
            break
        bs += nb * ln
        p += 8
    return bs == fv_len


def find_fvs(rom: bytes):
    fvs = []
    pos = rom.find(b"_FVH")
    while pos != -1:
        base = pos - 40  # signature sits at offset 40 of EFI_FIRMWARE_VOLUME_HEADER
        if base >= 0 and _fv_ok(rom, base):
            fs_guid = rom[base + 16 : base + 32]  # after ZeroVector
            (fv_len,) = struct.unpack_from("<Q", rom, base + 32)
            fvs.append((base, base + fv_len, fs_guid))
        pos = rom.find(b"_FVH", pos + 1)
    return fvs


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    with open(sys.argv[1], "rb") as f:
        a = f.read()
    b = None
    if len(sys.argv) == 3:
        with open(sys.argv[2], "rb") as f:
            b = f.read()
        if len(a) != len(b):
            print(f"FAIL: size mismatch {len(a):#x} vs {len(b):#x}")
            return 2

    fvs = find_fvs(a)
    print(f"FV table ({len(fvs)} volumes):")
    for s, e, g in fvs:
        print(f"  {s:#010x}-{e:#010x}  ({e - s:>10} bytes)  FS-GUID {g.hex()}")

    if b is None:
        return 0

    print("\nDiff regions (A=rom, B=reference) with FV attribution:")
    runs = []
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    if not diff:
        print("  images identical")
        return 0
    start = prev = diff[0]
    for i in diff[1:]:
        if i - prev <= 4096:
            prev = i
            continue
        runs.append((start, prev + 1))
        start = prev = i
    runs.append((start, prev + 1))
    for s, e in runs:
        inside = [f"#{k} {fs:#x}-{fe:#x}" for k, (fs, fe, _) in enumerate(fvs)
                  if fs <= s and e <= fe]
        crossing = [f"#{k} {fs:#x}-{fe:#x}" for k, (fs, fe, _) in enumerate(fvs)
                    if (fs < e and fe > s) and not (fs <= s and e <= fe)]
        if inside:
            tag = f"inside FV {inside[0]}"
        elif crossing:
            tag = f"** CROSSES FV boundary {crossing} **"
        else:
            tag = "outside any FV (inter-FV gap: dynamic data / padding)"
        print(f"  {s:#010x}-{e:#010x} ({e - s} bytes)  -> {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
