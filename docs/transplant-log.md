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

Two further scratch builds from this era are superseded and are **not** kept
in the repo: `v1c` (`ef511b53…`, network-stack-only drops with the pad-file
bug still present, write aborted) and `v1a` (`0f032542…`, recipe not
recorded). Both are reproducible or irrelevant given the tests below; the
result matrix starts at `v1`.

Next: boot `v1`. A clean POST keeps the deletions; a failure tells us the DXE
repack (not the CPU/AGESA path) is the problem, and v0 is one 2.5-minute flash
away.

## Flash test 3 — v1 fails, and why

**`v1` does not POST.** Power-on gives a beep pattern (heard as eight beeps,
reported as 3 long + 1 short ×2), fans at full speed, no display. A read-back
taken before any recovery is byte-identical to the flashed file, so the failure
writes nothing to NVRAM or the PSP: the board dies very early in DXE dispatch.

Static analysis of the `v1` DXE volume first ruled out corruption: the volume
re-parses, the FV header checksums hold, free space is well-formed `0xFF`, and
all 333 surviving files are byte-identical to their stock copies. The build was
also reproduced bit-for-bit from the documented drop list, so the recipe is
deterministic. Two real defects were found:

- The DXE apriori file `fc510ee7-ffdc-11d4-bd41-0080c73c8881` still listed the
  deleted `LEMHddSecurityEndProtocolHook` (a dangling dispatch entry).
- `patch_dxe()` discarded the DXE volume's leading 44-byte "Padding file".

**The repack path itself is fine.** `m715q-8m-probe1.rom` (`08e94327…`) changes
no code at all: the decoded DXE volume is bit-identical to stock, only the LZMA
stream bytes differ, plus an 11-byte marker in unused flash at `0x500000`. It
boots. So the firmware accepts a recompressed DXE payload and does not
authenticate the raw image; the failure had to come from the edits.

## Flash test 4 — apriori fix alone does not help

`v1b` (`92d721f8…`) is `v1` with the dangling apriori GUID removed and the
file's header checksum fixed. Same beep pattern, no display. A dangling
apriori entry is a defect worth fixing, but it is not the abort.

## Flash test 5 — the 44-byte pad file is load-bearing

Every rebuilt image so far had one difference in common beyond the dropped
modules: `patch_dxe()` skipped all in-volume pad files, including the 44-byte
file at FV offset `0x48`. It is not filler — after a 16-byte all-`FF` GUID it
carries a GUID and a size record:

```
0x48: 16x FF | f4aaf000 2c00 00f8 | 67f3605c-05a5-9a41-859e-2a4ff6ca6fe5 | 14 00 00 00
```

`probe1` booted precisely because it never went through the repacker and kept
this file. It is the same class of bug the PEI path already documents: the FV
extended header lives inside AMI's first pad file, so that pad must be
preserved verbatim.

`patch_dxe()` now keeps every in-volume pad file byte-for-byte and only
refills the trailing free space. It also keeps the apriori file at its original
316-byte size (the shortened section is followed by `0xFF` padding), so no file
after it moves because of the GUID removal.

`v1p` (`98c8958f…`): 14 modules dropped, apriori cleaned, pad preserved. The
44-byte pad is byte-identical, the apriori sits at `0x78` with 17 entries, and
the first deletion is at its exact stock offset.

**`v1p` no longer beeps**, so the pad file was the cause of the DXE abort. It
still does not boot: no display, Num Lock unlit, fans at full speed, and no
ping or SSH answer after five minutes. That is a hang at the end of DXE / entry
to BDS rather than a DXE dispatch abort — video and keyboard are initialised
only after the dispatcher completes.

## Flash test 6 — the pad fix is not the whole story

`v1q` (`6f484071…`) drops the same 14 modules as `v1p` except it keeps
`LEMHddSecurityEndProtocolHook`, so the apriori file no longer references any
dropped module. Identical result: no beeps, no display, Num Lock unlit, fans
full, no network. The dangling apriori entry was never the abort cause, and the
silent hang is not that hook.

`v1nobadge` (`c4725843…`, 11 drops) keeps both the hook and the `OemBadging`
pair and still hangs, clearing the badging pair. `v1nf` (`99f2fb9d…`, 9 drops)
additionally keeps `HddSecurity`/`SmmHddSecurity` and still hangs, clearing that
pair too. `v1nobadge` rebuilt with `--keep-apriori` produced a byte-identical
image (`c4725843…`), confirming the apriori file was already untouched in that
build.

## Flash test 7 — network-only deletion still hangs

`v1net` (`6c4a926b…`) is the minimal change: it drops only `TcpDxe`,
`UefiPxeBcDxe`, `Ip4Dxe`, `Ip6Dxe`, and keeps every fingerprint driver,
`HddSecurity`/`SmmHddSecurity`, `OemBadging` and the hook. The DXE volume has
344 entries (down from 348), the 44-byte pad is byte-identical, every surviving
file is byte-identical to stock, and the first offset shift is at `TcpDxe`'s
own slot (`0x3a89a0`) — nothing moves before the first deletion.

Write and both independent read-backs matched `6c4a926b…`. Boot result: the
same silent hang. So removing the network stack alone is sufficient to stall
the firmware after the dispatcher, with no beep.

The mirror image, `v1finger` (`8c212ae8…`), drops only the five fingerprint
modules and keeps the network set; the result is recorded in the next test.

## Programmer reliability note

Late in this round the programmer produced one write that left a single
256-byte page (`0x204900`) erased but unprogrammed, and the next attempt failed
in erase at `0x2B0000` (`Expected=0xff, Found=0x00`). Repeat reads of the same
chip differed by isolated single bytes (`0x74003`, `0x67B15`, `0x68007`,
`0x186141`). That is marginal SOIC-clip contact, not a bad image: a full
`flashrom -E` then succeeded, and recovery is always one rewrite of
`m715q-8m-v0.rom` away. Treat any `VERIFIED` result as provisional until two
independent read-backs agree with the file.

## Flash test 8 — pad-substitution boots: the hang was offset shift

Two false alarms first. v0 was reflashed and verified (`a6571025…`, two
read-backs) but "did not boot" — cause was the SOIC clip still attached: the
board does not POST while the clip or programmer is on the chip. Rule:
flash, then remove clip and programmer before power-on. All earlier hang
results stand (those boots had the clip off).

`v1net-blank` (`4308cd60…`) = `v1net`'s four network modules (`TcpDxe`,
`UefiPxeBcDxe`, `Ip4Dxe`, `Ip6Dxe`) replaced with same-size FFS pad files:
348 entries, every offset identical to v0, decoded DXE volume unchanged in
size (`0x8fc010`), leading 44-byte pad intact. Write + two read-backs
matched. **Boot result: it boots.** First v1-family image with modified DXE
content that POSTs.

This decides the open question from tests 6-7: module absence is harmless;
the silent hang in every real-deletion image was the offset shift (files
after the deleted region move, including the VBIOS/GOP file). The deletion
strategy survives: deletions must preserve the layout of everything else.

### Shrinking is disproven (tests 9–11)

`--shrink-dxe` (new at the time) stops padding the recompressed DXE body
back to the stock slot and instead declares the real compressed size.
`v1net-shrunk` (`09a3fee3…`): section 2,836,319 -> 2,750,254 B (**86,065 B
freed**) with the same four modules blanked. Byte-diff vs `v1net-blank`:
7 bytes (the file-header checksum plus the file and section size fields);
the "freed" tail was already 0xFF. Because blanked modules are 0xFF-filled
pads, they contribute almost nothing to the LZMA stream — so blank+shrink
saves essentially what real deletion would, without moving a single file.
Flash tests 9–11 then killed every variant of this idea: a shortened FFS
file size hides the files behind the DXE file (test 10), and a shrunk
section inside a stock file does not even POST (test 11). The recipe went
back to recompressing into the stock slot, 0xFF-padded — the slot's
86,065 B of headroom from blanking is the real insertion budget.

## Flash test 9 — shrunk declarations accepted; boot-to-OS fails later

`v1net-shrunk` (`09a3fee3…`) written, built-in verify passed and both
read-backs matched. Boot result: **video works, BIOS setup fully usable**
(`M11KT53A` main page correct), but letting it boot — or exiting setup, or
force-booting from the boot menu — ends stuck on the Lenovo logo splash.

This is a much later failure point than the `v1p`-family hang: display,
setup and the splash all come from fully dispatched DXE and a running BDS,
so the firmware accepts the shrunk section size declarations (86,065 B
freed) and decompresses the identical decoded volume. The failure is
downstream of BDS console init: no boot option succeeds and AMI BDS sits at
the logo.

Because the decoded DXE volume is byte-identical to the booting
`v1net-blank`, the image content itself is not a candidate for the
difference. Suspects, to be separated by test: (a) SSD/ESP state damaged by
repeated forced power-offs (a corrupt ESP/bootloader makes every boot
option fail, which looks exactly like this), (b) NVRAM boot-order junk from
the interrupted boots, (c) `v1net-blank` itself never verified beyond
setup, i.e. network-module absence breaking the boot path after all.
Discriminator: boot a live USB (no SSD involved), check Startup boot
order/NVRAM entries, then if needed reflash `v1net-blank` and compare;
`v0` remains the control.

**Outcome (same day):** the live USB hung at the same splash. That
eliminates (a) and (b): with no SSD and no stored boot-order involvement,
the boot-launch path itself is broken in this image.

## Flash test 10 — root cause: the FFS file size must stay stock

The live-USB result pinned the difference to those 7 header bytes.
Enumerating the main FV (`0x187000`–`0x680000`) shows what they did: the
FV walker stops at the first 0xFF-looking file header, and shortening the
DXE file's FFS size made the walk stop inside the old file extent — at
`0x47ab00` instead of past `0x4a5728`. Everything stored after the DXE
LZMA file was silently hidden: a RAW file
`a4e64d1b-0f44-4d2a-a2af-fdfa3606a07d` (0xabe B), four AMI RAW files
`05ca01fd/01fe/0201/0202-0fc1-11dc-9011-00173153eba8` (4/16/8/4 KiB,
power-of-two sizes — almost certainly CPU microcode patches), and a
FREEFORM file `5c3db34c-75be-4641-b064-c6247abe1ff6` (0x9725 B). Setup kept
working because DXE dispatch runs out of the decompressed inner volume;
boot launch needs whichever of the hidden files AGESA/BDS consume from the
outer FV.

Fix (in `tools/gen1-build.py`): shrink the GUID section only. The FFS file
header keeps its stock size, bytes and checksums; the freed 86,065 B stay
inside the stock-sized file as 0xFF, ready to absorb future stream growth
(the stock slot is the port build's insertion budget). `v1net-shrunk2`
(`9f56c83a…`) therefore differs from the booting `v1net-blank` by
**exactly 3 bytes** (the section size at `0x1db3d0`), its main-FV walk is
complete (all 12 trailing entries, ending at the known bogus trailer), and
its decoded volume is byte-identical to blank's.

Flash: the first write attempt found no chip ("unknown SPI chip (RDID)" —
the marginal SOIC-8 clip again). After reseating: write and built-in verify
passed, and both independent read-backs match `9f56c83a…` byte-for-byte.

## Flash test 11 — stock file size + shrunk section: no POST at all

`v1net-shrunk2` (`9f56c83a…`) flashed clean (built-in verify, both
read-backs match), clip removed before power-on. Boot result: **no POST at
all** — black screen, no numlock, fans at full tilt, identical on SSD and
live USB power-on paths. This is worse than test 9, which at least reached
setup.

The three DXE variants now form a complete 2×2 on the two size
declarations, with stream bytes and decoded volume byte-identical across
all of them:

| build | FFS file size | GUID section size | result |
| --- | --- | --- | --- |
| `v0` / `probe1` / `v1net-blank` | stock | stock | **boots** |
| `v1net-shrunk` (test 9) | shrunk | shrunk | video + setup OK, boot launch dead |
| `v1net-shrunk2` (test 11) | stock | shrunk | **no POST** |
| (implied: shorter stream, both stock) | stock | stock | boots — `probe1`, `v1net-blank` |

The only variable left is the file/section size *pair*: AMI's FVMAIN
processor requires the section chain to exactly fill the FFS file. With a
shrunk section inside a stock file, a "ghost" 0xFF region follows the
declared section inside the file, the parse fails before decompression,
and the board never reaches POST. Combined with test 10 (the FV walker
must also reach the files behind the DXE file), the rule is:

> **No size declaration of the compressed FVMAIN_COMPACT may change.**
> The only safe savings are content savings inside the stock slot:
> blank modules in place, recompress, 0xFF-pad to the stock size.

Consequence for the port build: `--shrink-dxe` is disabled in
`tools/gen1-build.py` (it refuses with this evidence), and the S2
candidate is built without it — blanked network modules free ~86 KB inside
the stock slot, which is the budget for any stream growth.

## Flash test 12 — S2 (V9 closure replacing V1): no POST at all

`8m-v1net-s2` (`549fd621…`) — Gen 1 skeleton, V1 AGESA PEIMs
(`AmdProcessorInitPeim` 400,898 B + `AmdInitPostPeim` 378 B) removed, 11
donor V9/Bristol-Ridge PEIMs inserted (`AmdMemCzPei` 299,052 B,
`AmdSocAm4BrPei`, `AmdNbioSmuV8/9/10Pei`, …), PEI pad resized to 718,256 B,
VTF left at its stock `0x7fef38`; DXE side recompressed into the stock slot
with the four network modules blanked. Flash clean (built-in verify, both
read-backs match).

Boot result with the A6-8570E: **no POST at all** — black screen, no
numlock, fans full tilt, same signature as test 11. The DXE side of this
image is byte-identical to the booting `v1net-blank` and the main FV is
untouched, so the PEI change alone kills the boot before any video —
consistent with "memory never gets trained" (no training → no POST, full
fans, nothing else).

Not yet separated by this test:
(a) the V9 modules crash the Gen 1 PEI dispatcher or runtime when present;
(b) the V9 closure needs V9 framework/board PPIs the Gen 1 PEI lacks;
(c) the V9 closure cannot train the 8570E at all (the 2400GE donor's
Bristol Ridge support is unverified — the `Br` modules may be vestigial);
(d) the inserted files are not dispatchable in the Gen 1 PEI (header
checksum convention, DEPEX);
(e) the Gen 1 APCB does not satisfy the V9 memory init (APCB format
changed across AGESA generations).

Discriminator build `8m-v1net-s2dual` (`fe991641…`): both stacks in one
PEI FV (`--v9-keep-v1`). V1 keeps training memory exactly as stock, the V9
closure rides along. If it boots, V9 presence is harmless on the Gen 1
PEI and the failure is in the V1-removal/handoff; if it does not POST,
V9 presence alone is fatal and the 8 MiB mixed-AGESA route is dead without
serial visibility — the 16 MiB chip swap with a full V9 image becomes the
only path.

## Flash test 13 — s2dual (V1 kept, V9 inserted): no POST, identical

`8m-v1net-s2dual` (`fe991641…`) flashed clean (built-in verify, both
read-backs match), clip off before power-on. Boot result with the
A6-8570E: **no POST at all** — identical signature to tests 11 and 12
(black screen, no numlock, fans full tilt).

This is a sharper negative than test 12: the PEI FV of `s2dual` contains
the *stock* V1 AGESA in its stock positions — `AmdProcessorInitPeim`
(400,898 B) still trains memory exactly as in the booting
`8m-v1net-blank`, every stock PEIM including `DxeIpl` sits at its stock
offset *before* the first insert (`0x741c20`), and the DXE side is
byte-identical to the booting blank. So "V9 cannot train Bristol Ridge"
(c) and "V1 removal breaks the handoff" are both out: the failure happens
with V1 memory training untouched. What remains: either the FV walker
dies on the inserted files themselves, or the V9 modules *dispatch* on
the Gen 1 PEI and crash at runtime.

## PEI insert header audit — the inserted files are structurally native

Zero-cost static audit before the next flash (`tools/ffs-audit-headers.py`,
`tools/ffs-audit-depex.py`), comparing the 11 inserted files in `s2dual`
against all 87 native v0 PEI FV files:

| check | v0 native (87) | inserted (11) |
| --- | --- | --- |
| state byte | 0xF8 (87/87) | 0xF8 (11/11) |
| attributes | 0x00 (83), 0x08/0x0C/0x20 outliers | 0x00 |
| file checksum byte | 0xAA | 0xAA |
| sum8(24 B header) | 0xA2 (87/87) | 0xA2 (11/11) |
| EDK2 sum−state−fcsum | 0x00 (87/87) | 0x00 (11/11) |
| section sequence | `DEPEX,TE,UI,Ver` (66/73 PEIMs) | `DEPEX,TE,UI,Ver` (11/11) |
| chain fills file exactly | yes (real files) | yes (slack 0) |

The 0xA2 patch in `build_pei()` is correct: a header with state 0xF8 and
file checksum 0xAA that sums to 0xA2 over all 24 bytes satisfies EDK2's
`VerifyHeaderChecksum` (`sum8 − state − fcsum ≡ 0`), which is exactly the
native convention. The donor modules use TE images (section type 0x12),
as do the native PEIMs. Alignment, the leading 44 B ext-header pad, the
rebuilt trailing pad (native-shaped), apriori, PeiCore and DxeIpl are all
untouched. **"AMI aborts the PEI walk at the first structurally alien
file" is now essentially dead**: the inserted files are
byte-convention-identical to native ones, and every stock PEIM sits
before them — a skip-and-continue walker would have booted.

What the audit *did* find, in the depex cross-reference:

- Every insert's DEPEX is preserved from the donor, and all of them push
  `01f34d25-4de2-23ad-3ff3-36353ff323f1` — a PPI that all 73 native
  PEIMs also depend on with no in-FV body producer (it is installed by
  the SEC/PEI-core handoff, outside the FV). The stock image boots, so
  this PPI is available in the **first** dispatch pass.
- `AmdCpmSocAm4SmBrPei` and `AmdSocAm4BrPei` depend on *nothing else*
  (`PUSH 01f34d25, END`) — they are dispatch-eligible in pass 1.
- Every other V9 depex GUID has **zero occurrences** anywhere in the v0
  PEI FV — but all of them are produced *within the insert set itself*
  (e.g. `cf9f89c0` by `AmdSocAm4BrPei`, `a1192fdd` by
  `AmdSocAm4SmPei`). A corrected producer-only verdict
  (`tools/ffs-audit-depex.py` — the first cut wrongly counted a module's
  own depex as its producer): **8 of 11 inserts are dispatchable on
  `s2dual`, including `AmdMemCzPei` itself** (its 6 V9-only PPI deps are
  all produced by other inserted modules), plus `AmdNbioSmuV8/9Pei` and
  `AmdSocAm4SmPei`. Blocked: `AmdMemAm4Pei` (`977f787b`),
  `AmdMemRestorePei` (`d030fc8c`), `AmdMemoryHobInfoPeim` (`f9c1ef1c`),
  `AmdNbioSmuV10Pei` (`c3902c7a`).
- Wrinkle recorded: the donor tree contains two
  `AmdMemoryHobInfoPeim`-named files with different GUIDs; the one whose
  GUID matches v0's stock module was skipped (stock copy kept), the
  other (4,256 B, presumably a recovery-FV copy) was inserted. For the
  eventual port, insert-set selection should dedupe by name and prefer
  the donor's main-FV copy.

So the surviving explanation for tests 12–13: **the V9 modules whose
depex the Gen 1 PEI can satisfy — starting with the two pass-1 Bristol
Ridge CPM/SOC modules — do dispatch, and at least one of them is fatal
on this board.** That is a *dispatch* problem, not a header/mechanics
problem.

## Control build — s2dinert: identical layout, undispatchable inserts

`8m-v1net-s2dinert` (`5b2ac26d…`) = `s2dual` with one change: every
inserted module's PEI DEPEX payload is rewritten in place
(`--v9-inert`) to `PUSH <never-installed GUID>` ANDed with itself, then
`END` — same section byte length (native depex payloads here are
18+18k B, so the grammar stays exact), same file size, same FV layout.
The files remain in the FV with native-looking headers and sections but
can never be dispatched.

Verified: PEI file table identical to `s2dual` (96 files, same
offsets/sizes/GUIDs); the total diff vs `s2dual` is 626 bytes and every
differing byte is inside one of the 11 depex payloads; each new depex
parses as `PUSH(FF…)×N AND×(N−1) END`; decoded DXE volume still
identical to blank's; main-FV walk complete; VTF stock.

This is the decisive mechanics-vs-dispatch control:

| `s2dinert` boot result | conclusion |
| --- | --- |
| boots | insert mechanics 100% valid AND the no-POST is V9 *dispatch* — the port then needs depex/sequence control of the V9 modules, not different plumbing |
| no POST | the mere presence of these byte-native files is fatal — a walker/anti-tamper behaviour outside the audited conventions; next control would be same-size pad files at the same offsets |

## Flash test 14 — s2dinert (inserts present, undispatchable): BOOTS TO OS

`8m-v1net-s2dinert` (`5b2ac26d…`) — flashed clean (built-in verify plus
three clean read-backs; one intermediate read glitched a single 2,804-byte
free-space span at `0x50350c–0x503fff` — `0xFF` read as `0x00`, ending on
a 4 KiB boundary, never reproduced — read-side, not write; consistent
with the clip contact history). Clip off before power-on.

Result with the A6-8570E: **POST, video, and a full OS boot** (Toshiba
SATA SSD).

This is the first image with inserted PEI files that has ever booted
anywhere in this project (the 16 MiB `v1`–`v3` included), and the
`s2dual`/`s2dinert` pair is a matched experiment: they differ by exactly
626 depex bytes and have opposite outcomes. It settles both open
questions at once:

1. **Insert mechanics are fully valid.** Native-convention FFS headers,
   `[DEPEX,TE,UI,Ver]` section chains, inserted-file placement, the
   resized trailing pad, the ext-header pad, apriori, `PeiCore` and
   `DxeIpl` untouched — the AMI PEI walker accepts the inserted files,
   skips them as undeliverable, dispatches the stock PEIMs, trains
   memory with the V1 AGESA exactly as stock, and hands off to the
   untouched DXE volume. The `--v9-insert` pipeline
   (`tools/ffs-assemble.py` header conventions, the 0xA2 patch, pad
   resize, VTF preservation) is validated by a boot at last.
2. **The tests 12–13 no-POST is V9 dispatch.** Identical files, layout
   and V1 stack — only the depex changed, so the V9 modules can never be
   dispatched — and it boots. The fatal behaviour is the *runtime
   execution* of dispatched V9 modules (8 of 11 were
   dispatch-eligible: the two Bristol Ridge pass-1 modules, the 299 KB
   `AmdMemCzPei`, `AmdNbioSmuV8/9Pei`, `AmdSocAm4SmPei`), not their
   presence, not the headers, and not the V1 handoff.

Port consequence: the 8 MiB mixed-AGESA route is **alive**. The road to
Matisse is depex/sequence control of the V9 closure — bisect which
dispatched module(s) kill the Gen 1 PEI, keep those suppressed, and get
the memory-relevant closure running in a working order. First bisection
rung: `8m-v1net-s2nobra` (`8c768aa3…`), built with the new
`--v9-inert REGEX` form: identical to `s2dual` except only the two
pass-1 Bristol Ridge modules (`AmdCpmSocAm4SmBrPei`, `AmdSocAm4BrPei`)
are depex-neutralised — 9 inserts keep their donor depex. Verified:
diff vs `s2dual` = 32 bytes, both 16-byte spans inside exactly those two
depex payloads. Predicted eligibility from the depex cross-reference:
inerting `AmdSocAm4BrPei` also blocks `AmdMemCzPei` (its PPI `cf9f89c0`
has no other in-image producer), leaving `AmdNbioSmuV8Pei`,
`AmdNbioSmuV9Pei` and `AmdSocAm4SmPei` as the dispatch-eligible set
(subject to mutual/circular dependencies among them). Boots → the BR
pair (or its cascade) was the killer and a plausible port configuration
already exists; no POST → the killer is among the SMU/Soc trio.

## OS flashing campaign — the blocker is `AmdSpiRomProtectDxe`

Rationale (user): every SOIC-8 clip cycle risks the pad contacts, and
the mule now boots to OS — flashing from the running OS removes the
clip from the loop entirely, except for recovery.

Empirical chain, mule running `s2dinert` (test 14, Debian 13, pve
kernel, lockdown `none`, flashrom 1.4.0 installed):

1. `flashrom -p internal`: finds chipset "AMD FP4" (LPC 1022:790e, SPI
   BAR at `0xfec10000`), then **"No EEPROM/flash device found"** — even
   RDID never reaches the chip.
2. Root cause visible in `SPI_Cntrl0` (`SPI BAR+0x00 = 0x0f082105`):
   **`SpiAccessMacRomEn=0` (bit 22) and `SpiHostAccessRomEn=0` (bit
   23)** — the FCH arbiter rejects *all* host-originated ROM access.
   This is an arbiter-level lockdown, not chip SRWD bits and not PRRs
   (the protected-range registers at `0x70`–`0x7c` are all zero).
3. A host poke cannot undo it: RMW of CNTRL0 setting bits 22/23 reads
   back unchanged — the write is discarded above the host.
4. Static census over all 347 decoded-DXE + 96 PEI modules (SPI BAR
   immediate `0xfec10000` × the clear-masks `0xff3fffff`/`0xffbfffff`):
   the only module whose code performs the exact arming is
   **`AmdSpiRomProtectDxe`** (`c178e415…`, 5,890 B). Disassembly of its
   ReadyToBoot callback (event GUID `7ce88fb3…` = gEfiEventReadyToBoot):

   ```
   mov  esi, 0xfec10000
   and  DWORD PTR [rsi], 0xff3fffff   ; clears SpiAccessMacRomEn|SpiHostAccessRomEn
   ...  ; SPI_CS bits at 0xfec1001d (|0x8, |0x20)
   ...  ; range table programming via protocol + stack args (0xa70 table)
   ```

   The `0xff3fffff` sites in `FchDxe`/`FchSmmInit`/`AmdAgesaDxeDriver`
   decoded as a *different* mechanism — the shared FCH library's LPC
   ROM-window tables (`edx=0xa1, r8d=0x83, 0x400000` ranges through a
   helper call), not CNTRL0 writes. `LEMSetFlashProtectedRange` never
   touches the SPI BAR immediate. So there is exactly one arming path.

5. Control build **`8m-v1net-nospi`** (`c37e135b…`): the booting
   `v1net-blank` recipe plus `AmdSpiRomProtectDxe` blanked in place
   (`--drop AmdSpiRomProtectDxe --dxe-blank`; the module is not in the
   DXE apriori and nothing depends on anything it installs — the
   `e857caf6…` GUID in its depex is an input, referenced by a dozen
   other modules as a dependency). Verified: decoded-DXE diff vs
   `v1net-blank` = exactly the 5,890 B module file replaced by a pad
   file, everything else byte-identical; stock slot recompressed.

| `v1net-nospi` boot result | consequence |
| --- | --- |
| boots, `SpiHostAccessRomEn=1` at runtime, internal flashrom finds chip | OS flashing unlocked: from here on, clips only for recovery; `s2nobra` flashes from the OS |
| boots, but bits still 0 | a second armer exists (PSP or an SMM module) — next census: disassemble `FchSmmInit`/`SmiFlash`/`FlashDriverSmm` BAR sites |
| no POST | the module does something else load-bearing at ReadyToBoot — restore, rethink |

**Outcome (2026-12-17): row 1.** Clip-flashed (`c37e135b…`, two
independent external read-backs), boots to OS, and from the running OS:
`CNTRL0 = 0x0fc82105` — bits 22/23 **set** (armed was `0x0f082105`),
PRRs still zero; `flashrom -p internal` finds the W25Q64.W and reads
back stably (`af0c5b9a…`; diff vs the flashed image confined to NVAR
store #1 and the 12 KiB tail below the main FV — runtime variable
writes only). The census-based single-arming-path conclusion is
confirmed on hardware. **Internal flashing is the primary path from
here on**; the clip is a recovery tool for candidates that no-POST.
(Operational notes: flashrom flags the SMBIOS "unknown laptop"
false-positive on this Tiny desktop — pass
`-p internal:laptop=this_is_not_a_laptop`; the pre-flash baseline read
with a worn clip produced ~300 KB of flaky-contact noise, replaced
clip gave byte-exact repeats; a freshly launched YAFFlasher GUI held
the CH341 and had to be closed.)

## Test 15 — `8m-v1net-s2nobra` (`8c768aa3…`): BOOTS TO OS (2026-12-17)

Flashed **from the running OS** (`flashrom -p
internal:laptop=this_is_not_a_laptop -w /tmp/s2nobra.rom`; erase/write
+ flashrom verify, independent internal read-back byte-exact) — the
first OS-side flash of the campaign, no clip involved. Rebooted:
POST, video, full OS boot.

**Bisection rung 1 answered: the two pass-1 Bristol Ridge modules
(`AmdCpmSocAm4SmBrPei`, `AmdSocAm4BrPei`) were the V9 dispatch killer.**
With only those two depex-inerted, the mixed-AGESA PEI (V1 stack + 9
donor depex inserts) boots; per the depex audit the remaining eligible
V9 set is `AmdNbioSmuV8Pei`, `AmdNbioSmuV9Pei`, `AmdSocAm4SmPei`
(`AmdMemCzPei` blocked — its PPI `cf9f89c0` has no other producer once
the BR pair is inert). Dispatch of the trio is not directly observable
without serial; the discriminating fact (inert BR pair → boot) stands.

**Caught:** `s2nobra` was built before the nospi discovery and still
contains `AmdSpiRomProtectDxe`, so this boot **re-locked** the arbiter
(`CNTRL0 = 0x0f082105`, bits 22/23 = 0; internal flashrom refuses) —
second on-hardware confirmation that the module is the armer, and the
reason every future candidate recipe includes
`--drop AmdSpiRomProtectDxe`. Built
`8m-v1net-s2nobra-nospi` (`7a649ece…`; decoded-DXE diff vs `s2nobra` =
exactly the 5,890 B module span → pad, PEI insert region
byte-identical) to take over with one clip cycle; from then on the
bisection/port loop is OS-flash → reboot → iterate, clip only for
no-POST recovery.

## Test 16 — `8m-v1net-s2nobra-nospi` (`7a649ece…`): BOOTS TO OS, UNLOCKED (2026-12-17)

The chip write itself was the saga: the CH341A adapter fails under
sustained load (short 256 KiB reads 6/6 byte-identical, full 8 MiB
reads consistently noisy, bus drops at the end of each burst with auto
re-enumeration; rails healthy — 3.3 V at 3.37 V under write load, 1.8 V
stable at 1.82 V; cable/port/cooling/reseat changes no help). The
two-byte-exact-reads baseline gate could therefore never pass, so the
known-good rung-1 image was written once in a single `flashrom -w`
(erase/program are many short transactions) without a gate and without
an independent read-back; the boot itself validated the write.

**Outcome:** POST, video, OS boot. From the running OS:
`CNTRL0 = 0x0fc82105` (bits 22/23 = 1, unlocked), PRR0–3 = 0, and
`flashrom -p internal:laptop=this_is_not_a_laptop --flash-name` finds
the `W25Q64.W` mapped at `0xff800000`. The chip now holds the
go-forward port base and OS-side flashing is live again — clip is
recovery-only for no-POST candidates.

## Test 17 — `8m-v1net-s2nobra-mem-nospi` (`7679a958…`): V9 memory-init made dispatchable, BOOTS TO OS (2026-12-17)

Depex audit under the BR-inert state: `AmdMemAm4Pei` is still blocked
on `977f787b` (PSP common-service PPI, only produced by donor
`AmdPspPeiV1/V2`), and `AmdMemCzPei` is now blocked on `cf9f89c0`
(producer `AmdSocAm4BrPei` is inert). Two more memory modules are
blocked on Raven-only producers: `AmdMemRestorePei` (`d030fc8c`),
`AmdMemoryHobInfoPeim` (`f9c1ef1c`). Disassembly check: **none of those
four GUIDs appears in the module's TE code body — only in the depex
payload**, so the gates are pure dispatch conditions, not locate calls.

New builder flag `--v9-depex-sub OLD=NEW`: rewrite a `PUSH`ed PPI GUID
inside an insert's PEI depex in place (same 16 bytes, layout/size
unchanged). Built with all four missing deps aliased to the external
pass-1 PPI `01f34d25-4de2-23ad-3ff3-36353ff323f1`. Diff vs
`s2nobra-nospi` = exactly 4 × 16-byte spans, all in the PEI FV; decoded
DXE identical. NEI `AmdNbioSmuV10Pei` left blocked.

OS-flashed (`flashrom -p internal`, VERIFIED; runtime `CNTRL0 =
0x0fc82105`, bits 22/23 = 1, internal access stayed unlocked) and
rebooted with the A6-8570E: **POST, OS boot**. Dispatching V9
`AmdMemCzPei`/`AmdMemAm4Pei`/`AmdMemRestorePei`/`AmdMemoryHobInfoPeim`
alongside V1 training is non-fatal on the Gen 1 board — the base is
ready for a 3600/Matisse attempt.

## Test 18 — ICE default (`8m-s2nobra-mem-ice-nospi`, `52d0491b…`): boots clean, fan Full Speed (2026-12-17)

Extending `s2nobra-mem-nospi` with build-time default settings. The Gen 1
`Setup` IFR defines **ICE Performance Modes** as `ONE_OF` qid 336 in the
`Setup` varstore (GUID `EC87D643-EBA4-4BB5-A1E5-3F3E36B20DA9`, size 423 /
`0x1a7`), offset 44 (`0x2C`): 0 Better Acoustic, 1 Better Thermal, 2 Full
Speed. `gen1-build.py` now applies this by default (`apply_default_settings`,
opt-out `--no-defaults`): byte 44 → 2 in the live `Setup` variable and in
the nested `StdDefaults/Setup` in both NVAR stores (4 bytes changed:
`0x370e4`, `0x3ad9a`, `0x570e4`, `0x5a286`).

The first build (direct byte patch only) worked functionally — fan ran full
tilt and Setup byte 44 stayed 2 at runtime — but produced **Error 162:
Setup data integrity check failure** on POST, resumable with F2.
Disassembly of `ErrorMessage` (`5b48`) and `AMITSE` (`3888c`) identified the
integrity fields: `LastCheckSum` is the 16-bit sum of the 423 Setup bytes
(`0x126` in store #1, `0x128` in store #2), and `LastSetupdataSum` uses the
same sum with bit 15 as an error flag; the BIOS writes `LastCheckSum` after
a normal Setup change and clears `SetupDataChecksumError`. Patching Setup
without updating `LastCheckSum` left a stale checksum. The builder now
rewrites `LastCheckSum` in the same NVAR list whenever it patches Setup
(store #1 `0x126 → 0x128`, store #2 `0x128 → 0x12a`; nested StdDefaults
Setup has no sibling checksum entry). Final image
`52d0491b0864c2176cadcdc520a419ade5ac2316ad8c1132068e445262e8656d`
(diff vs `7679a958…` = those 4 ICE bytes + 4 LastCheckSum bytes), OS-flashed
and verified, rebooted unattended: **boots without Error 162**, and at
runtime store #1 shows `Setup[44] = 2`, `LastCheckSum = 0x0128`,
`SetupDataChecksumError = 0`; fan runs full tilt.

**cTDP 45 W default is not available in this Gen 1 8 MiB image.** The Gen1
DXE payload contains no `CbsSetupDxe` and no `cTDP`/`PPT`/`TDC`/`EDC`
strings; those controls exist only in the Gen 2 donor `CbsSetupDxeZP`. A 45 W
default would require a V9 CBS DXE transplant or a verified SMU path, so it
is deferred.

## Test 19 — Ryzen 5 3600 on `52d0491b…`: no POST; Gen 1 image lacks Matisse microcode and Matisse-capable AGESA (2026-12-17)

With the Ryzen 5 3600 installed, the chip holding test 18's image gave no
display, no keyboard lights, fan not full tilt and no SSH/OS. The A6-8570E
still boots the same image. Firmware analysis found two independent gaps:

1. **The stock Gen 1 `AmdProcessorInitPeim` carries only family 15h
   microcode** (`0x00006600`/`0x00006601`). The real Matisse patch is in the
   ASRock AB350M-HDV 10.50 donor (`0x00870F10`, revision `0x08701035`, 3200 B,
   body sha256 `61636f8910e6ae3c2d240e8cae80f86ffe1d611dc48b6c857806c01f97586aa5`);
   Cezanne (`0x00A50F00`, `0x0A500014`, 5568 B) is also there but is not
   pursued until Matisse works.
2. **The partial V9 set from the 2400GE donor cannot initialise Matisse.**
   That donor only has RV/ZP-family V9 modules. AB350M 10.50 instead contains
   the full V9 PEI stack for Matisse (`AmdSocAm4MtsPei`, `AmdCcxZen3Pei`,
   `AmdFabricSspPei`, `AmdNbioBaseSspPei`, `AmdMemAm4SspPei`,
   `SmuV11Pei`, `CbsBasePeiSSP`, `SbSocMatissePei`, family SoC modules and
   the AGESA CPM/FCH wrappers); its nested 4 MiB PEI volume was extracted to
   `/tmp/opencode/ab350m_unc.bin.dump` for building.

Gen 1 microcode-loader map (inside `AmdProcessorInitPeim` TE start):

| What | TE offset | Notes |
| --- | ---: | --- |
| stock pointer table | `0x2a304` | `[0xfff27cc4, 0xfff26f74, 0]` |
| count byte | `0x2b314` | `2`; passed to loader via callback |
| table-address immediate | `0x5111a` | `c7 00 90 48 ef ff` (`movl $0xffef4890,(%eax)`) |
| selector / writer | `0x3b702` / `0x3b873` | matches `[patch+0x18]` signature and PatchID `[patch+4]`, writes MSR `0xc0010020` |

New `tools/inject-microcode.py` stores a new table plus patch bodies in the
PEI FV trailing pad as a freeform FFS file, reduces the pad, and changes
only the count byte and table immediate in the TE image. Existing family 15h
patches and modules stay unchanged.

Candidates built (all 8 MiB, all include ICE Full Speed defaults with fixed
`LastCheckSum`; hardware results for all five are in tests 20–24
below):

| Image | What it changes | sha256 |
| --- | --- | --- |
| `m715q-8m-s2nobra-mem-ice-mts.rom` | test 18 base + Matisse microcode only (least invasive; A6 stack untouched) | `db61e735…` |
| `m715q-8m-mts-v9-min.rom` | stock v0 skeleton + Matisse-focused AB350M V9 PEI closure (`manifests/ab350m-matisse-min.txt`; V1 AGESA removed; one depex alias for `798cf784`) | `ab90bd01…` |
| `m715q-8m-mts-v9-nopsp.rom` | full Matisse manifest minus AB350M PSP PEIMs (`AmdPspPeiV2/Ssp/Ftpm`), aliasing `977f787b` to pass-1 PPI; keeps Gen 1 `iTpmPei`/PSP | `e184570f…` |
| `m715q-8m-mts-v9.rom` | full Matisse manifest (`manifests/ab350m-matisse.txt`, 47 modules) incl. all five family SoC modules, AB350M PSP PEIMs, FCH wrappers and `MemDetect` | `c71f67ff…` |
| `m715q-8m-mts-v9-mcu.rom` | `mts-v9` manifest + kept V1 `AmdProcessorInitPeim` reshaped with Matisse microcode table | `f5d78216…` |

All five pass the builder's PEI structural walk, have 8 MiB size, 0xA2
header sums on every non-pad FFS file, `Setup[44]=2` in both NVAR stores,
and updated `LastCheckSum` (`0x128`/`0x12a`). In `mts-v9`, the only
remaining depex-blocked module is the pre-existing `FchMultiFchPei`
(`c076ec1b`, also missing from AB350M PEI); `FchPei` and `AmdResetManager`
(V1) become blocked because their V1 provider was removed, and recovery
modules stay blocked as in stock AB350M. `MemDetect` was replaced with the
AB350M V9 version so it dispatches with the V9 PPIs.

(2026-12-18 operator correction: test 19 did **not** show the
auto-power-on; that behaviour first appeared in the test-20 session —
the first image carrying Ryzen code — and analysis of what it may mean
is in `power-delivery.md`.)

## Test 20 — Ryzen 5 3600 on `8m-mts-v9` (`c71f67ff…`): still no POST (2026-12-17)

Clip-flashed (`flashrom -p ch341a_spi`, full 8 MiB erase then write) and
powered the mule with the Ryzen 5 3600 still installed. No POST: keyboard
NumLock unresponsive, fan at nominal speed (not full tilt), no video/OS.
The full AB350M Matisse V9 PEI closure without a PEI microcode loader is
therefore not sufficient on the Gen 1 board. Next candidate to test is
`8m-mts-v9-mcu` (`f5d78216…`), which keeps the microcode-injected V1
`AmdProcessorInitPeim` alongside the same V9 closure.

## Test 21 — Ryzen 5 3600 on `8m-mts-v9-mcu` (`f5d78216…`): still no POST (2026-12-17)

Clip-flashed (`flashrom -p ch341a_spi`, full 8 MiB erase then write; no
separate read-back gate) and powered the mule with the Ryzen 5 3600 still
installed. No boot: NumLock/keyboard unresponsive, fan at nominal speed
(not full blast), no video/OS reported. Keeping the microcode-injected V1
`AmdProcessorInitPeim` alongside the full AB350M Matisse V9 closure
therefore does not change the no-POST outcome seen in test 20. The remaining
unflashed lower-risk PEI-only candidates are the microcode-only
`8m-s2nobra-mem-ice-mts` (`db61e735…`) and the `nopsp`/`min` V9 variants
(`e184570f…`, `ab90bd01…`); static analysis still points to the missing
family-17h PSP/ABL boot stack as the fundamental blocker.

## Test 22 — Ryzen 5 3600 on `8m-s2nobra-mem-ice-mts` (`db61e735…`): still no POST (2026-12-17)

Clip-flashed (`flashrom -p ch341a_spi`, full 8 MiB erase then write with
verification skipped) and powered the mule with the Ryzen 5 3600 still
installed. No boot: NumLock/keyboard unresponsive, fan at nominal speed
(not full blast), no video/OS reported. Adding the Matisse microcode table
to the proven test-18 V1 base therefore does not POST the 3600. The remaining
unflashed lower-risk PEI-only candidates are `8m-mts-v9-nopsp`
(`e184570f…`) and `8m-mts-v9-min` (`ab90bd01…`); static analysis still
points to the missing family-17h PSP/ABL boot stack as the fundamental
blocker.

## Test 23 — Ryzen 5 3600 on `8m-mts-v9-nopsp` (`e184570f…`): still no POST (2026-12-17)

Clip-flashed (`flashrom -p ch341a_spi`, full 8 MiB erase then write with
verification skipped) and powered the mule with the Ryzen 5 3600 still
installed. No boot: NumLock/keyboard unresponsive, fan at nominal speed
(not full blast), no video/OS reported; the system also powered on by
itself. The full AB350M Matisse V9 closure minus its PSP PEIMs therefore
does not POST the 3600 either. The only remaining unflashed lower-risk
PEI-only candidate is `8m-mts-v9-min` (`ab90bd01…`); static analysis
still points to the missing family-17h PSP/ABL boot stack as the
fundamental blocker.

## Test 24 — Ryzen 5 3600 on `8m-mts-v9-min` (`ab90bd01…`): still no POST (2026-12-17)

Clip-flashed with erase, program and two independent read-backs
(`flashrom -p ch341a_spi -E`, then `-n -w`, then two `-r`; both
read-backs were byte-identical to the source,
`ab90bd01efd59de28ef83ddb40e31eae06e8215da7767995d63e12306415e47f`) and
powered the mule with the Ryzen 5 3600 still installed. No boot:
NumLock/keyboard unresponsive, fan at nominal speed (not full blast), no
video/OS reported; the system also powered on by itself. The reduced
Matisse-focused AB350M V9 closure therefore does not POST the 3600 either.
All lower-risk PEI-only candidates are now exhausted. Static analysis
points to the missing family-17h PSP/ABL boot stack (ABL/APCB/BHD etc.)
as the fundamental blocker; the remaining path is the complex,
higher-risk PSP/ABL transplant, not yet built.

## Test 25 — Ryzen 5 3600 on `8m-mts-v9-min-psp` (`d1f15ec9…`): still no POST (2026-12-18)

First image carrying the donor family-17h boot stack. Clip-flashed with
erase, program and two independent read-backs (`flashrom -p ch341a_spi
-E`, then `-n -w`, then two `-r`; both read-backs were byte-identical to
the source,
`d1f15ec905745517a3e0af1f6648c08efa5429c0d251bddcaa553207de112408`) and
powered the mule with the Ryzen 5 3600 still installed. No boot: exactly
the same signature as tests 20–24 — NumLock/keyboard unresponsive, fan at
nominal speed, no video/OS. The image contains the relocated AB350M
Zen1/Zen2 `$PSP` dir 4 (BL 0.8.0.97, ABL0–7 21.9.27.1), a one-entry
`2PSP` combo for Matisse (`0xbc0a0100`), the relocated Matisse `$BHD`
(APCB, PMU firmware, Matisse microcode, APOB_NV entry dropped, our PEI FV
as the compressed BIOS reset image), and EFS `new_psp_directory` (`0x14`)
plus the BIOS-directory fields (`0x18/0x1c/0x20/0x28`) filled as 8 MiB
MMIO physical pointers. None of that changed the boot behaviour.

Leading suspect: the EFS is still in first-gen/physical address mode
(stock gen/multi-gen words untouched at `0x24`), and the pointers were
written as physical MMIO addresses, while the donor image runs its
family-17h stack in second-gen/REL-BIOS mode with plain flash offsets.
If the Matisse PSP ROM only honours `0x14` (and the BIOS-directory
fields) once the EFS generation marks second-gen, the transplant data
would be skipped entirely — matching the unchanged signature. Next
candidates: `8m-mts-v9-psp` (`3516930f…`, same stack, full V9 PEI
closure in the reset image), then a donor-mimicking EFS-mode variant
with REL-BIOS offsets and the second-gen words set, keeping the legacy
A6 `$PSP` path intact.

## Test 26 — Ryzen 5 3600 on `8m-mts-v9-psp` (`3516930f…`): still no POST (2026-12-18)

Second image carrying the donor family-17h boot stack, this time with
the full V9 PEI closure (full PEI closure + PSP transplant) in the
compressed BIOS reset image. Clip-flashed with erase, program and two
independent read-backs (`flashrom -p ch341a_spi -E`, then `-n -w`, then
two `-r`; both read-backs were byte-identical to the source,
`3516930f5784ea30261a2a564455fd7711a6ac0eaec523b017862378da2e844f`) and
powered the mule with the Ryzen 5 3600 still installed. No boot: exactly
the same signature as tests 20–25.

With the PEI-closure variable now also eliminated, the EFS address-mode
hypothesis stands as the leading suspect. The donor AB350M image
(known-good for Matisse) sets the EFS mode word `0x24=0xfffffffe`
(second-gen/REL-BIOS) and addresses all family-17h directories with
plain flash offsets (`0x14=0xe7000` 2PSP, `0x20=0x5df000` BHD,
`0x28=0xe7800` 2BHD), while tests 25/26 keep `0x24=0xffffffff`
(first-gen/physical) with MMIO pointers. Next candidate: `8m-mts-v9-psp2`
(`83c15815…`), the identical image with only a donor-shaped EFS mode
(62-byte diff): REL-BIOS words, plain offsets, verbatim donor combo
`additional_info`, and a one-entry `2BHD` combo like the donor carries.

## Test 27 — Ryzen 5 3600 on `8m-mts-v9-psp2` (`83c15815…`): still no POST (2026-12-18)

Third image carrying the donor family-17h boot stack, identical to
test 26 except the donor-shaped EFS: mode word `0x24=0xfffffffe`
(second-gen/REL-BIOS), plain flash offsets for `new_psp_directory`
(`0xa1400`), BHD (`0x20=0xa1500`) and a one-entry `2BHD` combo
(`0x28=0xc6100`, donor `additional_info` verbatim), `bios0/bios1`
erased as in a Matisse-only image — a 62-byte diff vs test 26, pspTool
clean. Clip-flashed with erase, program and two independent read-backs
(both byte-identical to the source,
`83c15815692a67c0738b3a7d94ea1a7cb00a024bb09b48754217be03389755a2`) and
powered the mule with the Ryzen 5 3600 still installed. No boot: the
same signature as tests 20–26.

The EFS address-mode variable is therefore eliminated: making the EFS
donor-shaped (second-gen/REL-BIOS with plain offsets) changed nothing.
Either the Matisse PSP ROM reads our family-17h directories fine in
first-gen/physical mode too, or it fails before any of that matters for
a reason we have not yet isolated. With all three transplant candidates
exhausted, the next activity is the operator's power-behaviour bisect
(`docs/power-delivery.md`), recorded as test 28 below.

## Test 28 — power-behaviour bisect on `52d0491b…` re-flash: wedge/state, not image (2026-12-18)

Operator-directed bisect of the power behaviour. Re-flashed the
historically normal test-19 image (`8m-s2nobra-mem-ice-nospi`,
`52d0491b…`; erase, program, two independent read-backs both
byte-identical to the source) with the Ryzen 5 3600 installed and
applied AC **without draining first**. The power behaviour did not
return to its test-19 baseline: the board auto-powers at AC apply and
the 4 s hold does not cut power — with an image that originally showed
normal power behaviour on the same CPU. The image-correlated
explanation is dead; the auto-power/dead-button state is latched mule
state (EC/PMC side), independent of the flashed image. Full drain +
CMOS coin-cell pull in progress as the next rung; analysis in
`power-delivery.md`.

## Post-test-28 address audit and staged candidates (2026-12-18, no hardware session)

Byte-level audit of the donor and tests 26/27 (`docs/power-delivery.md`):
the transplants reproduce the donor's per-level address conventions
faithfully — PSP-side physical, BHD-side plain, and the donor itself
mixes styles within one directory — so the interim "inconsistent chain"
reading is retracted. The audit shows every plain offset resolves below
the 8 MiB decode window under both candidate base models (fixed
`0xff000000`, the donor's base; or literal), explaining both failures at
the fetch level: test 27 at the first plain EFS pointer, test 26 at the
BHD payload fetches — which include the PMU firmware (types
0x64/0x65/0x66), so the power-management micro never got firmware
(self-power + cold die).

Two candidates built and committed BEFORE any power-on (no hardware
session yet):

- `m715q-8m-mts-v9-psp3.rom`
  (`3640e8f3a3b74579baa4ceb0ff676c0df74951d6617d83f5734e10032549d099`),
  all-physical: donor mode word `0x24=0xfffffffe`, EFS `0x14`/`0x20`
  physical, 2PSP entry physical, all dir4 and BHD locations physical,
  bios3/2BHD erased. Queued as test 29.
- `m715q-8m-mts-v9-psp3plain.rom`
  (`22e1c9fe645749a607be795170a482a98f79861301ed156bcfc017cf7f379923`),
  all-plain: EFS/2PSP/dir4/BHD/2BHD all plain. Window-relative-base
  control; queued as test 30 if needed.

If both fail with the unchanged cold-die signature, the 16 MiB SPI chip
swap (donor image verbatim) becomes the decisive control.
