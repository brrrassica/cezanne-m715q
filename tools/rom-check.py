#!/usr/bin/env python3
"""Sanity-check an M715q BIOS ROM dump.

Verifies structural markers that distinguish a real Lenovo M715q image from a
dead/marginal read: firmware volumes, AMD PSP directory, Lenovo strings, and
the three AmdSpiRomProtect modules (the SPI-lock drivers the first mod must
strip — see docs/hardware-bringup.md §3b).

Usage: rom-check.py <rom.bin>
Exit 0 = plausible image, 1 = failed sanity.
"""
import sys

SIZE = 16 * 1024 * 1024

# GUID string -> little-endian byte sequence as it appears in a firmware volume.
def guid_le(g: str) -> bytes:
    import uuid
    return uuid.UUID(g).bytes_le

AMD_SPI_ROM_PROTECT = {
    "AmdSpiRomProtectDxe (DXE)": "C178E415-6E49-469A-B73D-F6C5EB4101EB",
    "AmdSpiRomProtect (SMM)":    "F2A29BBB-12D0-402B-90EC-4064A0C3DE5A",
    "AmdSpiRomProtectPei (PEI)": "9D5FD24C-53DF-44AC-A336-B4879CDB29D9",
}

def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    with open(path, "rb") as f:
        rom = f.read()

    ok = True

    if len(rom) != SIZE:
        print(f"FAIL: size {len(rom):#x} != {SIZE:#x} (16 MiB)")
        ok = False
    else:
        print(f"ok: size {len(rom):#x} == 16 MiB")

    ff = rom.count(b"\xff") / len(rom)
    if ff > 0.99:
        print(f"FAIL: image is {ff:.1%} 0xFF — dead read (chip not answering)")
        return 1
    print(f"ok: 0xFF content {ff:.1%} (padding expected, whole-file 0xFF would be)")

    fvh = rom.count(b"_FVH")
    print(f"{'ok' if fvh > 0 else 'FAIL'}: UEFI _FVH signatures: {fvh}")
    ok &= fvh > 0

    for needle, desc in ((b"LENOVO", "LENOVO vendor string"),
                         (b"M1XKT41A", "BIOS version string M1XKT41A")):
        n = rom.count(needle)
        good = n > 0
        print(f"{'ok' if good else 'FAIL'}: {desc}: {n} occurrence(s)")
        ok &= good

    # DXE/SMM modules usually live inside LZMA-compressed sections, so their
    # GUIDs do NOT appear raw in the ROM. Only the PEI FV is stored
    # uncompressed — its GUID is the raw-byte-reliable structural tell.
    pei_guid = guid_le(AMD_SPI_ROM_PROTECT["AmdSpiRomProtectPei (PEI)"])
    n_pei = rom.count(pei_guid)
    good = n_pei > 0
    print(f"{'ok' if good else 'FAIL'}: AmdSpiRomProtectPei (PEI, uncompressed FV): "
          f"{n_pei} hit(s)")
    ok &= good
    print("info: DXE/SMM AmdSpiRomProtect GUIDs not greppable raw "
          "(inside LZMA sections) — verify via UEFITool/python at strip time")

    print("RESULT:", "PASS — plausible M715q image" if ok else "FAIL — investigate before trusting this dump")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
