# AGESA transplant build log

Working images live in `build/` (gitignored). Base is always the verified
stock dump `donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom`
(`783238853b7b7378ef6b5480caeba9cd6df2015e198e4d024fda332343ad40df`).
Donor tree: `/tmp/opencode/donor-map/AB35HDV10.50.dump` (regenerate with
`uefiextract` on `donors/asrock-ab350m-hdv-10.50/AB35HDV10.50`).

> **Base-image note:** the images below were built from the consensus
> *dump*, which carries this unit's NVRAM/APOB. The donor README
> (`donors/dumps/m715q-10vh-2400ge/README.md`) recommends the official
> capsule `IMAGEM1X.rom` as the modding base because it has clean factory
> NVRAM. The two differ only in per-machine regions (verified with
> `tools/fvmap.py`), so the transplant results are not invalidated, but new
> images should follow the capsule guidance unless a test specifically needs
> the dump's NVRAM state.

## Tooling

- `tools/ffs-replace.py` — replaces one FFS file inside an FV, keeping the
  slot size, padding with 0xFF, recomputing EDK2 header/data checksums.
  Works both on the uncompressed PEI volume at `0xD00000` and inside the
  nested LZMA-compressed DXE volume (decompress → patch → recompress → pad
  back to the original section size; first used for `v2`).
- `tools/transplant.py` drives the full PEI + DXE rebuild (`v3`);
  `tools/bl2-patch.py` handles `$BL2` (`v4`–`v6`); `tools/inject-driver.py`
  adds the power-cap scaffold (`v7`). See `docs/tools.md`.

## v0

`build/m715q-agesa-transplant-v0.rom` = stock dump.

## v1

`build/m715q-agesa-transplant-v1.rom`
sha256 `5427301d3213bc05ef222b28b889e3f6a4af10513e4396827d82e8c2aef9522d`

- First transplant: `AmdNbioGfxRVPei` (`D0FF5E04-1D07-491D-970E-E220A3B79611`)
  in the PEI FV @0xD00000, Lenovo 0x609E → donor TE image (donor body
  0x4568 padded to 0x6086).
- Diff vs v0: exactly one region, `0xDA4C7E–0xDAACA6` (the dependency
  section is byte-identical; the TE/UI/version sections change).
- Verified: UEFIExtract parses the new image, the module is still named
  `AmdNbioGfxRVPei`, and its TE section sha256 equals the donor's
  (`56c9b62f38f144fc54da05f35ee0f4381103cfa28cb35917d582b6a9b36d9b47`).
- **Not boot-tested.** This is a dissection/transplant exercise; a
  mixed-AGESA image is expected to be unbootable until the full module set
  (CCX, NBIO, memory, APCB, microcode) is consistent.

## v2

`roms/m715q-agesa-transplant-v2.rom`
sha256 `c5b3512c00c67f52d1dd2f96533974090d71a367665fa362cd1e7851e8ff85da`

- First replacement inside the nested LZMA DXE volume:
  `AmdSocAm4RvDxe` (`90A06ED8-…`), done with `tools/ffs-replace.py`'s
  nested path (decompress → patch FV → recompress → 0xFF-pad to the old
  section size).
- Verified: the module's PE32 sha256 equals the donor's
  (`88f538705a225eef0fa0889bb861d7039949f947c251639e3e53bdfb7856a214`).

## v3

`roms/m715q-agesa-transplant-v3.rom`
sha256 `e071fe2d71f4559775d52d11e6f78bd5a35c30c003f229f10bb6a9f1409a9ea1`

- Full AGESA-volume rebuild (`tools/transplant.py`):
  - PEI FV: 33 modules replaced, 4 inserted (`AmdSocAm4CznPei`,
    `AmdSocAm4MtsPei`, `AmdCcxZen3CznPei`, `AmdCcxZen3Pei`).
  - nested DXE FV: 57 replaced, 5 inserted (`AmdSocAm4CznDxe`,
    `AmdSocAm4MtsDxe`, `AmdCcxZen3CznDxe`, `AmdCcxZen3Dxe`,
    `AmdCcxZen3Smm`).
  - 14 obsolete Lenovo-only modules removed to make room (Carrizo `Cz`,
    `Xv`, Zen1 PSP `V1`, `Unb`, …): the DXE FV was 99.98% full.
  - PEI trailing pad shrunk from the front; the PSP/fTPM NV bytes at
    `0xFFE000…` stay at the same absolute addresses (verified).
  - LZMA section `0x30853C → 0x302724`; the enclosing FFS shrank and the
    following files moved back, so no outer-FV growth was needed.
- Verified: every donor-named module that is present has a TE/PE32 hash
  matching the donor (62/62 in DXE, 37/37 in PEI except
  `AmdMemAm4ZpPei`, whose Lenovo GUID maps to a differently-named donor
  module and was therefore not replaced); no duplicate FFS GUIDs; strict
  structural walk of both FVs (`tools/fv-validate.py`).
- Note: `uefiextract`'s nested-volume extraction is flaky in this build
  (identical images sometimes yield the nested tree, sometimes not), so
  v3 was validated by decompressing the LZMA section ourselves and
  parsing it directly.

## v4 / v5 / v6 ($BL2)

`tools/bl2-patch.py` rewrites the primary `$BL2` BIOS directory at
`0x478000` (the second copy at `0x5e7000` is left untouched) and recomputes
its fletcher32 checksum (pspTool verifies it). All three are verified by
pspTool with valid checksums; microcode payloads are byte-identical to the
donor's.

| Image | sha256 | APCB policy | Added microcode |
| --- | --- | --- | --- |
| v4 | `7db5cb14…` | untouched | Cezanne 0xA500014, Matisse 0x8701035 (reuses Zen1 slot 8) |
| v5 | `c8671f68…` | APCB_COPY inst0/1 ← donor | Cezanne 0xA500014, Matisse 0x8701035 |
| v6 | `161f85e5…` | APCB_COPY + APCB inst0 ← donor | Cezanne 0xA500014, Matisse 0x8701035 |

APCB caveat: the donor is an ASRock AB350M-HDV; its APCB encodes that
board's DRAM topology. v5/v6 are experiments, not expected to train
memory correctly on the M715q. v4 keeps Lenovo APCB and only adds
CPU-family microcode.

## v7 (no-op driver scaffold, not a power cap)

`roms/m715q-agesa-transplant-v7.rom`
sha256 `16d8d22ec0b23eb21a080ecc998da03230e6f6eb460919c47d59ef86707566c4`

Requested: `v4` plus a hard 35 W power cap. What exists is `v4` plus
`drivers/smu-power-cap`, which locates the SmuServices protocol and then
does nothing (`SMU_PPT_MSG_ID = 0`). A real cap was not built: the firmware
has no stored power-limit value to patch, the SMU firmware that enforces
limits is signature-protected, and a guessed message ID could hang the
SMU. Flashing `v7` only tests the injection/LZMA-growth pipeline. See
`docs/power-limit.md` for the evidence and for the runtime cap
(`tools/power-cap.sh`).

## Lessons

- FFS sections must be 4-byte aligned; the donor dependency section is
  0x5E raw, so 2 pad bytes are needed before the next section, otherwise
  UEFITool silently drops the UI/version sections and the module loses
  its name.
- FV file walk must skip all-FF pad files instead of stopping at them.
- A decompressed UEFI LZMA payload is the *whole* section content
  (raw section + volume-image section + FV), not just the FV; recompressing
  only the FV produces a stream UEFITool rejects.
- `$BL2` entries are 0x18 bytes: type u8, region u8, flags u16
  (instance = bits 4–7, subprogram = bits 8–10), size u32, offset u32
  (0xFF000000-based), rsv0 u32, destination u64.

## 8 MiB Gen 1 builds (v1, v2)

Base: the pristine 8 MiB mule dump
`dumps/m715q-10m2-mule/10m2-mule-1.bin`
(`a6571025ba89e24617f16f9bc1f878e9096f264c9343dbef9f0e6b22fbe158c1`).
Builder: `tools/gen1-build.py` (new; the 16 MiB transplant tool is
hardcoded for the Gen 2 layout). Plan: `docs/8mb-port-plan.md`.

| Image | sha256 | What it changes |
| --- | --- | --- |
| `m715q-8m-v0.rom` | `a6571025…` | Control: byte-identical to the pristine stock dump |
| `m715q-8m-v1.rom` | `03d42dcb…` | Deletions only: fingerprint, network boot, OEM badging and HDD-security DXE modules replaced by pads |
| `m715q-8m-v2.rom` | `35dc138c…` | `v1` plus the AGESA V9 PEI closure: `AmdProcessorInitPeim`/`AmdInitPostPeim` removed, Matisse/Cezanne PEI modules inserted, PEI volume repacked |

Both are 8 MiB and structurally valid, but **neither has been booted**.
`v1` is the safe baseline (every PEI offset preserved, DXE volume repacked
in place). `v2` is the plan's Phase 2 static-fit experiment; it keeps the
Gen 1 DXE side and swaps only PEI, so a POST failure isolates the PEI
closure. It is not expected to boot without further work.

Verified for both: size 8 MiB, bytes outside the edited regions identical
to the base, PSP directory intact (651 KiB, 20 entries), nested DXE volume
re-parses and has no duplicate GUIDs. `v2` additionally: 100 PEI files,
no duplicate GUIDs, V9 Czn/Mts/Zen3 PEI modules present, DXE payload
identical to `v1`.

Lessons:

- AMI FFS headers sum to `0xA2`, not the EDK2 `0x00` (checksum seeded
  with `0xAA`). Newly assembled FFS files are adjusted to match.
- `fv-validate.py` rejects stock AMI volumes because it does not special
  case pad files; the builder uses its own pad-aware structural check.
- The donor family tags appear as both `Rv`/`RV`, `Rn`/`RN`, `Zp`/`ZP`,
  `Ssp`/`SSP`, so the pruning regex must list every form.
- The FV extended header (the FV name GUID, here `61C0F511…`) lives at
  `ExtHeaderOffset` *inside AMI's first pad file*. Repacking must preserve
  that pad verbatim or UEFITool rejects the volume ("not a single Volume
  Top File"). The builder now keeps the whole containing file as a prefix.
- `v2`'s inserted modules are donor TE images whose base addresses were
  built for the ASRock layout. UEFITool warns
  `checkTeImageBase: TE image base is neither zero, nor original, nor
  adjusted, nor top-swapped`; a real PEI dispatch may fail on that. This is
  the next thing to check before expecting `v2` to POST.

## Flash test 1 — v0 (control)

External flashing with `flashrom` over a 1.8 V CH341A-class programmer and a
SOIC-8 clip (`W25Q64.W`, 8192 kB detected). Every read and write was done with
the board powered down.

Sequence and result:

| Step | Result |
| --- | --- |
| Probe | `W25Q64.W`, 8192 kB |
| Read 1 + read 2 (pre-flash) | both `314aafc8…`, byte-identical to each other |
| Flash v0 (`flashrom -w`) | erase/write 0–0x7FFFFF, built-in verify `VERIFIED` |
| Independent readback | `a6571025…`, byte-identical to `roms/m715q-8m-v0.rom` |

The pre-flash content was the third current-state dump (`redump-3.bin`), which
differs from the archived stock image only in writable stores (NVAR #1/#2, PSP
NVRAM, and a 48-byte config record at `0x4910D8` in the main FV). The
programmer/write/verify loop is therefore proven end to end on this unit, and
the stock image lands byte-exactly.

Notes for later iterations:

- Per-boot NVRAM churn means a redump hash is only reproducible while the board
  has not booted; read twice before flashing to confirm a stable image.
- `0x4CC20` in NVAR #1 flapped `0x00`/`0x20` between redumps, then settled at
  `0x20` in two consecutive reads, confirming it is live variable data and not
  clip noise. All code regions (pre-NVAR, PEI tail, PXE area, main FV, free
  space) were byte-identical across every dump.
- v0 restores pre-`SbatLevel` NVRAM, so the first boot after the flash will
  rewrite the SB/shim variables. Readback must be compared **before** first
  power-on, never after.

## Flash test 2 — v0 boots, v1 flashed

**v0 booted.** The mule reached the UEFI firmware on the v0 image, so the
control image is proven bootable end to end. This is the first built image to
POST on this unit, and it clears the last "nothing has been booted" caveat.

Read-back of the chip after that boot (`post-v0-boot.bin`, `735b39b0…`) differs
from the v0 file at exactly:

| Region | Diffs vs v0 file |
| --- | --- |
| NVAR #1 | 6,785 B |
| PSP region | 6,923 B |
| every code region | 0 |

So a normal boot rewrites only variable and memory-training stores; the flashed
code stays put. That also confirms the `0x4910D8` config record and `SbatLevel`
writes seen in the redumps are ordinary post-boot state.

**v1 flashed and verified.** `flashrom -w roms/m715q-8m-v1.rom` (erase/write
`0–0x7FFFFF`, built-in verify passed), then an independent read-back matched
`03d42dcbfbf0215158743093dcb48765144b862004f295207dfcce46be417122` byte for
byte. `v1` is the deletions-only image: fingerprint, network-boot, OEM badging
and HDD-security DXE modules replaced with pads, DXE LZMA payload repacked,
every PEI offset preserved.

Next: boot `v1`. A clean POST keeps the deletions; a failure tells us the DXE
repack (not the CPU/AGESA path) is the problem, and v0 is one 2.5-minute flash
away.
