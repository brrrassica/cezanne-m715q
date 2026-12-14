# Firmware porting guide — grafting AM4 CPU support into a Lenovo OEM image

The strategy in one sentence: **AMD blobs move, Lenovo guts stay.**

- AMD-signed and board-agnostic (safe to swap): PSP firmware, SMU firmware,
  CPU microcode, AGESA PEI/DXE modules, GOP/VBIOS.
- Board-specific (never replace): Super I/O init, fan control, power
  sequencing, Setup/HII, SMC — anything Lenovo wrote.

## Tooling

- **UEFITool NE (A58 branch)** — open FVs, replace FFS modules by GUID,
  repack FVs
- **PSPTool** — parse PSP directory tables and PSP/SMU blobs (better than
  UEFITool for the AMD firmware volume)
- **flashrom** — dumping and in-OS flashing
- AMI module extraction (e.g. `UEFITool` extract + LZMA decompress) to
  inspect compressed modules

## Phase 1 — firmware archaeology

1. Open the stock dump and the donor ROM side by side in UEFITool.
2. Inventory, for both:
   - FV layout (sizes, free space)
   - PSP directory entries and versions (PSPTool)
   - AGESA PEI/DXE module GUIDs and versions
   - Microcode FFS files (per CPU family)
   - Lenovo-specific DXEs (search strings: Nuvoton/ITE, SMC, fan, Setup)
3. Note the AGESA module dependency graph — newer AGESA DXEs often need new
   PEI modules; partial grafts fail when module A (new) imports a protocol
   from module B (old, absent).
4. Document everything; version strings are usually inside LZMA-compressed
   modules, so decompress before grepping.

## Phase 2 — Matisse (3600) port, ComboAM4v1

1. Donor: any retail B350 BIOS with Matisse support (all major vendors
   shipped one).
2. Extract: Matisse microcode, updated PSP directory blobs, SMU firmware,
   ComboAM4 PI 1.0.0.3+ AGESA DXE/PEI modules.
3. Replace corresponding modules in the Lenovo image by GUID match with
   UEFITool; insert genuinely new modules where needed.
4. If FV space runs short, strip Bristol-Ridge-only microcode or other
   unused Lenovo modules and repack.
5. Flash externally for the first image (the stock SPI lock prevents in-OS
   writes — see "SPI access lock" below), reboot, and classify headless boot
   signals (see `hardware-bringup.md`). In-OS flashing is the fast loop only
   after the `AmdSpiRomProtect` modules are stripped.

Known failure signatures and what they mean:

| Symptom | Likely cause |
|---|---|
| Hang in PEI (no NIC, no USB, no beep after beep-free start) | memory training / IOD init — try a single JEDEC stick first |
| No POST at all, instant dead | PSP version mismatch — PSP directory blobs not fully swapped |
| NIC links but no boot / DXE hang | Lenovo SIO/SMC module calling an old AGESA interface |

## Phase 3 — Cezanne (5600G) port, ComboAM4v2

1. Donor: ASRock AB350M-HDV BIOS 10.50 (`donors/`) — official, non-beta,
   proves Cezanne on B350 silicon is firmware-only viable.
2. Extract: entire ComboAM4v2 AGESA FV set + matching PSP directory + SMU
   firmware + Cezanne microcode + **GOP/VBIOS** (the 5600G's display comes
   from the iGPU; the stock image carries Raven-Ridge-era GOP).
3. Graft as in Phase 2, keeping every Lenovo board-specific module.
4. Expected pain point: Lenovo DXEs importing protocols from old AGESA
   modules whose GUIDs/versions changed in v2. Fix by updating the Lenovo
   modules' dependencies or hex-patching version checks. Budget many
   iterations.
5. fTPM: old fTPM firmware hangs Zen 3 — swap the fTPM blob from the donor
   or disable TPM in setup.
6. If memory training fails persistently, make sure the donor's
   memory-init PEI module was brought over too — Cezanne's IOD trains RAM
   differently from Picasso.

Alternative direction (usually worse, keep as fallback): start from the
ASRock image and inject Lenovo's board-specific modules into it.

## SPI access lock (applies to every flash step below)

The stock Lenovo BIOS locks in-OS SPI access via AGESA `AmdSpiRomProtect`
(verified: `SPI_Cntrl0 = 0x4f0c2105`, both RomEn bits cleared each boot).
Practical consequences:

- The **first dump and first modded flash of any unit are external** (clip /
  socketed chip). flashrom cannot read or write from the running OS until
  the protection modules are gone.
- **The first modded build must strip the `AmdSpiRomProtect` modules**
  (the DXE and PEI ones in this image; GUIDs and the SMM caveat in
  `docs/hardware-bringup.md` §3b). Once a protection-stripped image is
  installed, `flashrom -w build.rom` over SSH becomes the primary fast
  iteration loop; the clip demotes to recovery-only.
- Lenovo's own flash tool still works on stock BIOS because it uses signed
  SMM/capsule paths — but it can only install Lenovo-signed images, not
  modded ones.

## Flash capacity

16 MB is enough. The ASRock donor with full ComboAM4v2 support is a 16 MB
image, and grafting swaps modules within existing FV space. Only repack or
strip modules if a graft genuinely overflows. A pin-compatible 32 MB chip
(W25Q256) with a patched SPI descriptor is a last-resort expansion.
