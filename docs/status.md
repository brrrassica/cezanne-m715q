# Project status

Snapshot: 2026-12-18. This file is the single place that answers "where are
we?" Update it whenever a workstream changes state.

**One-line status:** the Ryzen 5 3600 does **not** POST on test 18
(`8m-s2nobra-mem-ice-nospi`, `52d0491b…`), test 20 (`8m-mts-v9`,
`c71f67ff…`, full AB350M Matisse AGESA V9 PEI closure), test 21
(`8m-mts-v9-mcu`, `f5d78216…`, same closure plus microcode-injected V1
`AmdProcessorInitPeim`), test 22 (`8m-s2nobra-mem-ice-mts`, `db61e735…`,
proven test-18 base plus Matisse microcode only), test 23
(`8m-mts-v9-nopsp`, `e184570f…`, full closure minus AB350M PSP PEIMs),
test 24 (`8m-mts-v9-min`, `ab90bd01…`, Matisse-focused closure) nor
test 25 (`8m-mts-v9-min-psp`, `d1f15ec9…`, first family-17h PSP/ABL/BHD
transplant); all show unresponsive keyboard and nominal-speed fan, and
the board auto-powers on. All lower-risk PEI-only candidates are
exhausted; the family-17h PSP/ABL/BHD transplant is now built
(`tools/psp-transplant.py`, three candidates in `roms/` and
`SHA256SUMS`) and under test — test 25 did not change the boot
signature, and the leading suspect is the EFS address mode (our
first-gen/physical MMIO pointers vs the donor's second-gen/REL-BIOS
plain offsets). All candidates include ICE Full Speed defaults with
repaired `LastCheckSum`.

Earlier milestones: test 14 proved inserted PEI files are structurally
accepted (`s2dinert` boots); test 15 found the two Bristol Ridge V9 modules
were the dispatch killer (`s2nobra` boots); test 16 unlocked OS-side
flashing by blanking `AmdSpiRomProtectDxe`; test 17 made selected V9
memory-init modules dispatchable and still booted the A6; test 18 defaulted
ICE Performance Modes to Full Speed without Error 162. cTDP 45 W cannot be
defaulted in the current Gen 1 DXE (no `CbsSetupDxe`/cTDP strings).

## Workstreams

| Workstream | State | Evidence / notes |
| --- | --- | --- |
| Firmware archaeology / map | **Done** | `docs/firmware-map.md` (16 MiB Gen 2) and `docs/firmware-map-gen1.md` (8 MiB Gen 1): layouts, PSP directories, microcode, key modules, space use |
| CPU-support gating analysis | **Done** | `docs/modding-plan.md` §4: no Lenovo CPU blacklist; the gate is AGESA + microcode + PSP |
| Headless-POST analysis | **Root cause found** | All real-deletion images hang at end of DXE / BDS entry; test 8 proved the hang is the offset shift itself, not module absence (`docs/transplant-log.md` test 8) |
| AGESA transplant (Layer A) | **Built, unverified** | `v1`–`v3`; full rebuild in `v3` (`docs/transplant-log.md`) |
| `$BL2` microcode/APCB | **Built, unverified** | `v4`–`v6`; pspTool-valid checksums, microcode matches the donor |
| SPI-lock removal | **Not started in images** | Plan and GUIDs in `docs/hardware-bringup.md` §3b; no built image strips it yet |
| Power cap — firmware | **Researched, not enforced** | `docs/power-limit.md`, `docs/ctdp.md`, `docs/eco-mode.md`; driver scaffold in `v7` is a no-op |
| Power cap — runtime | **Done and tested** | `tools/power-cap.sh` + `tools/tests/test-power-cap.sh` (4/4 pass) |
| Subsystem mapping (power, SIO, memory) | **Gen-2 done; Gen-1 blocked** | `docs/power-delivery.md`, `docs/superio.md`, `docs/memory-training.md`; comparison tools ready, need the mule image |
| 8 MiB size-optimisation plan | **v0 + v1net-blank boot; shrink disproven; S2 built** | `docs/8mb-port-plan.md`; control `8m-v0` and pad-substitution `8m-v1net-blank` boot; all real-deletion images hang (offset shift); `--dxe-blank` frees ~86 KB inside the stock DXE slot (the insertion budget); no size declaration may change (tests 9–11, `--shrink-dxe` now refuses); S2 (`8m-v1net-s2`, V9 PEI closure, no shrink) built and in the flash queue |
| Hardware bring-up | **Proven loop** | Gen 1 mule POSTs to UEFI setup with an A6-8570E (35 W Bristol Ridge; BIOS `M11KT53A`) and boots `8m-v0` and `8m-v1net-blank`. Rule: the board does not POST while the SOIC clip/programmer is attached — flash, then remove before power-on. Serial console shelved: this BIOS has no COM menus. The 65 W A8-9600 never POSTs and is eliminated. Working daily M715q is not modded |

## Image matrix

All images live in `roms/` and match `roms/SHA256SUMS` (verified with
`sha256sum -c`): `v1`–`v7` are 16 MiB Gen 2, the `8m-*` images are 8 MiB
Gen 1. `8m-v0`, `8m-probe1` and `8m-v1net-blank` boot on the mule; every
image that moves a surviving DXE file hangs, and no size declaration of
the compressed FVMAIN_COMPACT may change (tests 9–11); the 16 MiB
`v1`–`v7` remain unbooted.

| Image | What it changes | Static verification |
| --- | --- | --- |
| `v1` | One PEI module: `AmdNbioGfxRVPei` | one diff region; transplanted TE hash equals the donor's |
| `v2` | One DXE module: `AmdSocAm4RvDxe` | PE32 hash equals the donor's |
| `v3` | Full AGESA rebuild: 33 PEI + 57 DXE modules replaced, 9 inserted, 14 obsolete removed | strict FV walk, no duplicate GUIDs, 62/62 DXE and 37/37 PEI donor hashes match |
| `v4` | `$BL2`: Cezanne + Matisse microcode added | pspTool checksum valid; payloads byte-identical to the donor |
| `v5` | `v4` + donor `APCB_COPY` | pspTool valid; APCB topology is a guess |
| `v6` | `v4` + donor `APCB` and `APCB_COPY` | pspTool valid; APCB topology is a guess |
| `v7` | `v4` + no-op `smu-power-cap` DXE driver | 440 DXE files vs 439; 439 shared files byte-identical to `v4`; depex and PE32 checked |
| `8m-v0` | Control: byte-identical to the pristine stock dump | flashed externally, read back byte-identical, **boots to UEFI setup** |
| `8m-v1` | 8 MiB Gen 1 deletions only: fingerprint, network boot, badging, HDD security | only the DXE LZMA payload differs from the pristine dump; dropped modules absent; PSP intact; flashed and read back byte-identical; **beep abort, no POST** — the dropped 44-byte pad file (test 3) |
| `8m-v2` | `8m-v1` + AGESA V9 PEI closure (`AmdProcessorInitPeim`/`AmdInitPostPeim` out, Czn/Mts/Zen3 PEI in) | PEI volume re-parses, no duplicate GUIDs, DXE payload identical to `8m-v1`; never flashed |
| `8m-probe1` | No code change: DXE LZMA recompressed with the decoded payload bit-identical, plus an 11-byte marker in unused flash | **boots** — the firmware accepts a recompressed DXE payload and does not authenticate the raw image |
| `8m-v1b` | `8m-v1` with the dangling apriori GUID removed | same beep abort — the dangling entry is not the cause |
| `8m-v1p` | 14 drops with the 44-byte pad preserved, apriori cleaned | no beeps but **silent hang** at end of DXE / BDS entry |
| `8m-v1q/nobadge/nf/net/finger` | deletion variants isolating which module group hangs | all **silent hang**; each shifts DXE offsets after its first deletion |
| `8m-v1net-blank` | the four network modules replaced by same-size pad files; every offset identical to `8m-v0` | **boots** — module absence is harmless; the hang was the offset shift (test 8) |
| `8m-v1net-shrunk` | `8m-v1net-blank` + `--shrink-dxe` v1 (buggy): FFS file size + section size both shrunk, DXE section 2,836,319 → 2,750,254 B (86,065 B freed) | byte-diff vs `8m-v1net-blank` is 7 bytes; flashed and read back byte-identical; **hangs at boot launch** (test 9: video + setup OK, every boot option incl. live USB stuck at splash) — the shortened FFS file ends the main-FV walk at `0x47ab00`, hiding the ~10 files after the DXE file (test 10) |
| `8m-v1net-shrunk2` | `8m-v1net-blank` + fixed `--shrink-dxe`: GUID section shrunk only, FFS file size stock; diff vs `8m-v1net-blank` is exactly the 3 section-size bytes at `0x1db3d0` | flashed and read back byte-identical; **no POST at all** (test 11: black screen, no numlock, fans full tilt) — the section chain must exactly fill the FFS file |
| `8m-v1net-bc` | `8m-v1net-blank` + serial/POST-code breadcrumb driver injected (pad-split, no layout shift) | structural verification only; unflashed until serial works |
| `8m-v1net-s2` | S2 port candidate: Gen 1 skeleton + V9 PEI closure (`--v9-insert` from the 2400GE donor), four network DXE modules blanked, recompressed into the stock slot — **no shrink**; diff vs `8m-v1net-blank` confined to the PEI FV | PEI: V1 `AmdProcessorInitPeim` out, 11 V9/BR modules in, 718 KB pad left, VTF at `0x7fef38` (stock); main-FV walk complete; decoded DXE volume identical to blank; flashed and read back byte-identical; **no POST** (test 12: same signature as test 11 — the PEI change alone kills it before video) |
| `8m-v1net-s2dual` | discriminator: both stacks — V1 AGESA PEIMs kept (`--v9-keep-v1`), V9 closure inserted alongside; V1 trains memory as stock, V9 rides along | 96 PEI files, both `AmdProcessorInitPeim` (400,898 B) and `AmdMemCzPei` (299,052 B) present, 317 KB pad, VTF stock; DXE identical to blank; flashed and read back byte-identical; **no POST, identical signature** (test 13 — with V1 training untouched, "V9 can't train BR" and "V1 handoff" are out; only walker-death or V9 dispatch-crash remain) |
| `8m-v1net-s2dinert` | control: = `s2dual` with every insert's PEI depex rewritten in place to an unsatisfiable same-size expression (`--v9-inert`); files present, never dispatched | total diff vs `s2dual` = 626 bytes, all inside the 11 depex payloads; file table/layout identical; depex parses `PUSH(FF…)×N AND×(N−1) END`; decoded DXE/VTF/main-FV walk unchanged; flashed and read back byte-identical (built-in verify + 3 clean reads; one intermediate read glitched a 2,804-byte `0x50350c–0x503fff` span 0xFF→0x00 — read-side, not write; clip contact history), **BOOTS TO OS** (test 14: POST, video, full OS boot — first image with PEI inserts ever to boot; `s2dual`/`s2dinert` differ by exactly 626 depex bytes with opposite outcomes ⇒ insert mechanics 100% valid AND tests 12–13's no-POST was **V9 dispatch**) |
| `8m-v1net-nospi` | OS-flash unlock: = `v1net-blank` + `AmdSpiRomProtectDxe` blanked in place (the ReadyToBoot callback that clears `SpiAccessMacRomEn|SpiHostAccessRomEn` in FCH `SPI_Cntrl0`, locking the host out of the ROM at runtime) | **BOOTS TO OS; internal flashing UNLOCKED** — runtime `CNTRL0=0x0fc82105` (bits 22/23 = 1, was `0x0f082105`), PRRs still 0; `flashrom -p internal` finds the W25Q64.W and reads back (hash `af0c5b9a…`, diff vs flashed image confined to the runtime-NV regions); sole-arming-path census confirmed on hardware; `c37e135b…` |
| `8m-v1net-s2nobra` | bisection rung 1: = `s2dual` with ONLY the two pass-1 Bristol Ridge modules depex-neutralised (`--v9-inert "SmBrPei|SocAm4BrPei"`) — 9 inserts keep donor depex | **BOOTS TO OS (test 15, first OS-side flash)** — the BR pair was the V9 dispatch killer; eligible V9 set: `AmdNbioSmuV8Pei`, `AmdNbioSmuV9Pei`, `AmdSocAm4SmPei` (MemCzPei blocked via BR-only PPI). Built before the nospi discovery → still contains the armer → boot re-locks (`CNTRL0=0x0f082105`); `8c768aa3…` |
| `8m-v1net-s2nobra-nospi` | the rung-1 booting recipe + `AmdSpiRomProtectDxe` blanked — first unlock-from-OS base | decoded-DXE diff vs `s2nobra` = exactly the 5,890 B module span → pad, PEI insert region byte-identical; clip-flashed; **BOOTS TO OS, internal flashing UNLOCKED** — `CNTRL0 = 0x0fc82105` (bits 22/23 = 1), PRRs 0, `flashrom -p internal` finds the W25Q64.W; `7a649ece…` |
| `8m-v1net-s2nobra-mem-nospi` | `s2nobra-nospi` + all four depex-blocked V9 memory modules unblocked (`--v9-depex-sub`: `977f787b`, `cf9f89c0`, `d030fc8c`, `f9c1ef1c` → external `01f34d25`; those GUIDs occur only in depex, never code) — V9 memory-init closure dispatchable alongside V1 | diff vs `s2nobra-nospi` = exactly 4 × 16-byte depex spans; OS-flashed, **BOOTS TO OS** (test 17), internal access stays unlocked; `7679a958…` |
| `8m-s2nobra-mem-ice-nospi` | `s2nobra-mem-nospi` + default settings: ICE Performance Modes = Full Speed in live Setup and nested `StdDefaults/Setup` (both NVAR stores), with matching `LastCheckSum` updates | diff vs `7679a958…` = 4 ICE bytes (`0x2C` = 2) + 4 `LastCheckSum` bytes; OS-flashed and verified; **BOOTS TO OS WITHOUT Error 162**, fan full speed, runtime store #1 `Setup[44]=2`, `LastCheckSum=0x0128`, `SetupDataChecksumError=0`; `52d0491b…` |

| `8m-s2nobra-mem-ice-mts` | test 18 base + Matisse microcode injected into `AmdProcessorInitPeim` table in the PEI pad | Matisse patch `0x00870F10`/`0x08701035` added to table (count 2→3); family 15h entries untouched; only TE count/immediate + trailing pad changed; clip-flashed with 3600, **no POST** (test 22 — keyboard dead, fan nominal); `db61e735…` |
| `8m-mts-v9-min` | stock v0 + Matisse-focused AB350M V9 PEI closure (V1 AGESA removed, Soc family modules omitted except Mts, one depex alias `798cf784`) | 42 donor modules replace/insert (`manifests/ab350m-matisse-min.txt`); `MemDetect` replaced with V9 version; all Matisse modules depex-satisfied, only old V1/recovery/FchMulti blocked; pad ~726 KB; clip-flashed with 3600, **no POST** (test 24 — keyboard dead, fan nominal); `ab90bd01…` |
| `8m-mts-v9-nopsp` | full Matisse AB350M closure minus its PSP PEIMs, `977f787b` aliased to pass-1 PPI | 44 donor modules; keeps Gen 1 `iTpmPei`/PSP untouched; Matisse modules depex-satisfied; pad ~613 KB; clip-flashed with 3600, **no POST** (test 23 — keyboard dead, fan nominal); `e184570f…` |
| `8m-mts-v9` | full Matisse AB350M V9 PEI closure incl. all five family SoC modules, AB350M PSP PEIMs, FCH wrappers, `MemDetect` | 47 donor modules (`manifests/ab350m-matisse.txt`); V1 `AmdProcessorInitPeim`/`AmdInitPostPeim` removed; all Matisse modules depex-satisfied; only pre-existing `FchMultiFchPei` (`c076ec1b`) and V1/recovery modules blocked; pad ~558 KB; clip-flashed with 3600, **no POST** (test 20 — keyboard dead, fan nominal); `c71f67ff…` |
| `8m-mts-v9-mcu` | `8m-mts-v9` + V1 `AmdProcessorInitPeim` retained and injected with Matisse microcode | 47 donor modules plus kept V1 CPU-init file (count 2→3, new table in pad); files 121; pad ~154 KB; clip-flashed with 3600, **no POST** (test 21 — keyboard dead, fan nominal); `f5d78216…` |
| `8m-mts-v9-min-psp` | `8m-mts-v9-min` + donor family-17h boot stack via `tools/psp-transplant.py`: relocated AB350M Zen1/Zen2 `$PSP` dir 4 (BL 0.8.0.97, ABL0–7 21.9.27.1) in a main-FV pad file, one-entry `2PSP` combo (Matisse `0xbc0a0100`), relocated Matisse `$BHD` (APCB, PMU firmware, Matisse microcode, APOB_NV entry dropped) in the unused legacy-PSP gap `0xa1340–0xf3000`, PEI FV wrapped as the compressed BHD BIOS reset image, EFS `0x14`/`0x18/0x1c/0x20/0x28` filled as 8 MiB MMIO physical pointers, legacy A6 `$PSP` path untouched | pspTool parses legacy `$PSP`, new `$PSP` (Zen 2 `0xbc0a0100`) and `$BHD` with clean checksums; flash verified with double read-back; clip-flashed with 3600, **no POST** (test 25 — same signature as tests 20–24); `d1f15ec9…` |
| `8m-mts-v9-psp` | full `8m-mts-v9` closure + the same family-17h PSP/ABL/BHD transplant | pspTool clean; clip-flashed with 3600 as test 26 — **no POST, same signature as tests 20–25**; `3516930f…` |
| `8m-mts-v9-psp2` | `8m-mts-v9-psp` + donor-shaped second-gen EFS (`--efs-rel-bios`): multi-gen word `0x24=0xfffffffe` (REL-BIOS mode), `new_psp_directory` (`0xa1400`), BHD (`0x20=0xa1500`) and a one-entry `2BHD` combo (`0x28=0xc6100`, donor `additional_info` verbatim) as plain flash offsets, donor combo `additional_info` copied into the `2PSP` header, `bios0/bios1` (`0x18/0x1c`) erased as in a Matisse-only image; 62-byte diff vs `8m-mts-v9-psp`, everything else byte-identical | pspTool clean (only the benign 8M-ROM-size note); clip-flashed with 3600 as test 27 — **no POST, same signature as tests 20–26**; `83c15815…` |
| `8m-v0-psp` | stock `8m-v0` + the same transplant (A6 legacy path left intact as a control) | pspTool clean; queued behind `8m-mts-v9-psp`; `1ba687db…` |

Hashes are in `roms/SHA256SUMS`; per-image details and lessons are in
`docs/transplant-log.md`.

## Blockers

1. **A modded-content image boots; the audit moved the question from
   mechanics to dispatch.** The Gen 1 8 MiB unit reaches UEFI setup with
   an A6-8570E (35 W Bristol Ridge) and boots `8m-v0`, `8m-probe1` and
   `8m-v1net-blank`, so board, socket, RAM, video and the flash/recovery
   loop work, and blanking DXE modules in place is safe. The shrink
   experiments are closed: both size declarations are load-bearing
   (tests 9–11 — shrunk file = boot launch dead, shrunk section = no
   POST), so the port build recompresses into the stock slot with nothing
   declared smaller. Tests 12–13: no POST with the V9 closure either
   replacing V1 or inserted alongside it. The zero-cost header audit then
   cleared the insert mechanics — inserted files are byte-convention
   identical to native PEIMs (state 0xF8, attributes 0x00, file csum
   0xAA, header sums 0xA2, `DEPEX,TE,UI,Ver` sections, chains exactly
   filled) — and the depex cross-reference showed 8 of 11 inserts,
   including the 299 KB `AmdMemCzPei`, are *dispatchable* on the Gen 1
   PEI (their V9 PPIs are produced within the insert set; the two Bristol
   Ridge CPM/SOC modules are eligible from pass 1 via the external
   handoff PPI every stock PEIM uses). Test 14 resolved the mechanics-vs-
   dispatch question: `8m-v1net-s2dinert` (depex-neutralised inserts,
   626-byte diff vs `s2dual`) **boots to OS** while the identical-file
   `s2dual` does not POST — insert mechanics are fully valid and the
   killer is **V9 dispatch**; the port continues by depex/sequence
   control. A second campaign unlocked OS flashing: the runtime SPI
   lockdown (`SpiHostAccessRomEn=0`, unfixable from the host) is armed
   by `AmdSpiRomProtectDxe`'s ReadyToBoot callback
   (disassembly-confirmed sole arming path), and `8m-v1net-nospi`
   (`c37e135b…`) blanks it — one clip flash, then clip-free flashing.
   The 65 W A8-9600
   never POSTs (no display in any RAM configuration; discoloured pins) and
   stays eliminated. Remaining runtime questions — which `CbsSetupDxe*` is
   active, whether the NBIO/CBS page is reachable, actual wall power, and
   which V9 module kills the mixed-AGESA PEI — can be answered on this unit.
2. **No recovered `SetPptLimit` SMU message ID.** A wrong ID can hang the
   SMU, so the driver stays a no-op until it is validated on hardware.
3. **MSR `0xC0010061` P-state limits are read-only** (error-on-write), so
   that ID-free fallback is dead.
4. **PSP signature risk.** Swapping ABL/SMU blobs (Layer B) may fail PSP
   verification if the Lenovo and donor OEM keys differ.

## Next actions

In order:

1. **DONE (2026-12-17).** `8m-v1net-nospi` (`c37e135b…`) clip-flashed,
   boots to OS, and the unlock verified from the running OS:
   `CNTRL0 = 0x0fc82105` (bits 22/23 = 1; armed was `0x0f082105`), PRRs
   still zero, `flashrom -p internal` finds the W25Q64.W and reads back
   stably (two reads, `af0c5b9a…`; diff vs the flashed image confined to
   NVAR store #1 and the tail below the main FV — runtime variable
   writes only, same regions as the pre-flash baseline). The clip is now
   a recovery tool, not the primary tool.
2. **DONE (2026-12-17, test 15).** `s2nobra` (`8c768aa3…`) was
   OS-flashed and **BOOTS TO OS** — the BR pair (or its cascade) was
   the V9 dispatch killer; the mixed-AGESA configuration is real. The
   build predated the nospi discovery so it re-locked the arbiter on
   boot (`CNTRL0` bits 22/23 = 0 again) — expected; armer blanking is
   in every recipe from now on.
3. **DONE (2026-12-17, test 16).** `8m-v1net-s2nobra-nospi`
   (`7a649ece…`) clip-flashed in one write (the CH341A's long reads are
   unstable so no gate/verify was run; boot was the validation), boots
   to OS, and from its OS: `CNTRL0 = 0x0fc82105` (bits 22/23 = 1), PRRs
   zero, `flashrom -p internal` finds the W25Q64.W at `0xff800000`. The
   clip is back to recovery-only; every further candidate is OS-flashed.
4. **DONE (2026-12-17, test 17).** Depex audit: `AmdMemAm4Pei`
   (`977f787b`), `AmdMemCzPei` (`cf9f89c0`), `AmdMemRestorePei`
   (`d030fc8c`), `AmdMemoryHobInfoPeim` (`f9c1ef1c`) each had one
   unsatisfiable dep occurring only in depex, never code. New
   `--v9-depex-sub` aliases them to the external pass-1 PPI
   `01f34d25`; built `8m-v1net-s2nobra-mem-nospi` (`7679a958…`),
   OS-flashed, **BOOTS TO OS** on the A6-8570E with internal access
   unlocked.
5. **CURRENT:** 3600 attempts on `52d0491b…`, the five PEI-only
   `8m-mts-*` variants (tests 19–24), `8m-mts-v9-min-psp` (`d1f15ec9…`,
   test 25), `8m-mts-v9-psp` (`3516930f…`, test 26) and the REL-BIOS
   EFS variant `8m-mts-v9-psp2` (`83c15815…`, test 27) all gave no POST
   with the same signature — the EFS address-mode variable is
   eliminated. All three built PSP/ABL transplant candidates are
   exhausted; the `8m-v0-psp` A6 control stays queued behind the
   operator's power-behaviour bisect (item 6). Power-behaviour note:
   auto-power-on starts with the test-20 session (the first
   Ryzen-code image), not test 19 (operator timeline, 2026-12-18);
   analysis and discriminator experiments in `power-delivery.md`.
   Risk note for the
   REL-BIOS variant: if the Bristol Ridge PSP ROM also honours `0x24`,
   the legacy A6 path (`0x10`, physical) could regress — acceptable on
   the mule, and the A6 control variant keeps a fallback. Do not pursue
   Cezanne/5600G
   until a Matisse image boots. cTDP 45 W stays deferred until a V9 CBS
   DXE transplant or SMU path is validated.
6. **Power-behaviour bisect** (operator plan, 2026-12-18): auto-power
   at AC apply + dead button (including the 4 s hold) appeared with the
   test-20 session and survives AC cycles. **Result:** (a) psp2 free
   session and (b) a `52d0491b…` re-flash **without draining** both
   show auto-power + dead 4 s hold — with an image whose historical
   3600 baseline was normal, so the killer is **latched mule state**
   (EC/PMC), not the images; tests 20–27 no-POST conclusions unaffected.
   **A-B CPU test (2026-12-18, same verified `52d0491b…` flash, CPU
   swapped only): A6-8570E → no self-power, normal button behaviour;
   3600 → self-power + dead 4 s hold immediately.** Behaviour follows
   the socket content in real time, so all stored-state theories
   (EC NVRAM, VBAT, wedges) and the stuck-PWRBTN theory (multimeter
   clean; a stuck line would trip the force-off timer anyway) are dead.
   The model is PMC-side: the Bristol Ridge PMC matches the image's
   BR-era PSP firmware and initialises; the Matisse PMC has no matching
   firmware in any image so far, never manages the SLP handshake, and
   its uninitialized defaults read as power-on. Socket/pinout is not
   implicated (AM4 keeps these pin-compatible; the donor AB350M boots
   both Bristol Ridge and the 3600 on the same board via firmware).
   Next: put the 3600 into the AB350M-HDV donor with its stock 10.50
   BIOS — **superseded (2026-12-18):** the 3600 is the chip that came
   out of the donor board (known-good, retail, unfused — it boots
   Matisse content there), so the fused-chip theory and that test are
   both dead. The failure locus is board/image-side: the same chip and
   the same PSP content work on the donor and never pass the PSP boot
   ROM on the mule, and the die never got warm in any 3600 session (no
   SMU FW, no training, ever). Post-test-27 byte audit
   (`power-delivery.md`): the transplants reproduce the donor's
   per-level address conventions faithfully (PSP-side physical, BHD
   side plain — the donor itself mixes); the earlier "inconsistent
   chain" reading is retracted. Every plain offset resolves below the
   8 MiB decode window under both base models, which explains both
   failures (test 27: first EFS pointer; test 26: BHD payload fetches,
   incl. PMU firmware → uninitialized PMC → self-power). Next:
   `8m-mts-v9-psp3` (`3640e8f3…`, all-physical, queued test 29) and
   `8m-mts-v9-psp3plain` (`22e1c9fe…`, all-plain control, test 30) —
   both staged and committed before any power-on.
7. Swap the 8 MiB SPI part for the 16 MiB 1.8 V `W25Q128FW`
   (`docs/firmware-map-gen1.md` §Fitting a 16 MiB SPI flash) — the
   **base-model control**, run only if both staged 8 MiB candidates
   (`psp3`, `psp3plain`) fail (see `power-delivery.md`): a 16 MiB part
   mapped at `0xff000000` makes
   every donor address valid as-is, removing all relocation/EFS
   variables in one step. Order of tests: (i) donor image **verbatim**
   — a warm/initialising die (PMC init, changed power behaviour, even
   failed donor-APCB training on SODIMM topology) proves the whole PSP
   stage works on the mule and reduces the problem to BHD/APCB/PEI
   adaptation; (ii) donor image with only the BHD payload swapped for
   our PEI closure. A still-cold die indicts board-level hardware
   (SPI controller/strapping/EC differences vs the ASRock) instead.
   Program the chip in a socket, then test the existing 8 MiB image in
   the top half first.
8. Serial console is shelved until the `COM1` header pinout/levels are
   known; the breadcrumb image (`8m-v1net-bc`) is ready to test then.
9. Check which `CbsSetupDxe*` runs and whether the NBIO Common Options page
   is reachable (`docs/ctdp.md`).
10. Measure wall power with a meter; decide whether cTDP in setup is enough
   or whether a firmware default/image change is needed.
11. Only then attempt Layer B (ABL/SMU) and an enforced power cap.

## Acceptance criteria

The project is "done" for a given CPU when:

- [ ] the mule POSTs with that CPU and reaches an OS;
- [ ] it boots headless (3600) with a usable fallback console signal;
- [ ] the system stays inside the 35 W target (measured at the wall) under
      a sustained load;
- [ ] the image can be re-flashed in-OS (`AmdSpiRomProtect` removed), with a
      pristine dump available for recovery;
- [ ] the working daily M715q is untouched throughout.

## What is proven vs assumed

**Proven (from the actual images):** the firmware map; the absence of a CPU
blacklist; the presence of cTDP/PPT/TDC/EDC CBS knobs and their form path;
the SPI lock behaviour on the live unit; the structural validity and
hashes of `v1`–`v7`; the `power-cap.sh` dispatch.

**Proven on hardware:** the Gen 1 mule reaches UEFI setup with an A6-8570E
(35 W Bristol Ridge) and boots `8m-v0` (stock control), `8m-probe1`
(recompressed DXE), `8m-v1net-blank` (four network modules blanked in
place), `8m-v1net-s2dinert` (11 V9 PEI files inserted, depex
neutralised — **boots all the way to the OS**, test 14),
`8m-v1net-nospi` (`AmdSpiRomProtectDxe` blanked — boots to OS with
internal SPI access unlocked), `8m-v1net-s2nobra` (BR pair inerted —
**boots to OS**, test 15, written via the first OS-side flash) and
`8m-v1net-s2nobra-nospi` (rung-1 recipe without the armer — **boots to
OS with internal flashing unlocked**, test 16) and
`8m-v1net-s2nobra-mem-nospi` (V9 memory-init closure dispatchable —
**boots to OS**, test 17), and `8m-s2nobra-mem-ice-nospi` (ICE Full Speed
default with repaired `LastCheckSum` — **boots clean, no Error 162**, test
18), so
board,
socket, RAM, video, external flashing and recovery are functional, DXE
module absence is harmless when no file moves, and inserted PEI files
with satisfiable-looking headers are accepted by the AMI PEI walker.
Every
image that shifts a surviving DXE file's offset hangs silently. The board
does not POST while the SOIC clip/programmer is attached; that is not a
firmware fault. A boot rewrites only NVAR #1 and the PSP training block;
every code region stays byte-identical. The 65 W A8-9600 never POSTs with
multiple known-good DIMMs across single/dual channel and both slots, and
its pins are discoloured; it is not a usable CPU.

**Assumed / unproven:** that a
mixed-AGESA (V9 closure) image can dispatch cleanly on the Gen 1 skeleton
— insert mechanics are now **proven** (test 14: `s2dinert` boots with 11
inserted files present and undispatchable, while the identical-file
`s2dual` does not POST ⇒ tests 12–13 were V9 *dispatch*) and **rung 1 of
the killer bisection is proven** (test 15: `s2nobra` boots with only the
two Bristol Ridge modules inerted ⇒ the BR pair was the killer);
**unproven** is whether the remaining eligible V9 trio
(`AmdNbioSmuV8Pei`, `AmdNbioSmuV9Pei`, `AmdSocAm4SmPei`) actually
dispatched in test 15 (no serial to observe it directly) and whether V9
memory init can be made dispatchable (prerequisite for a 3600); that the
donor graphics
modules fix headless POST; that APCB from the donor trains memory on the
M715q; that cTDP will accept a 35 W setting; that a firmware power cap is
enforceable without signed SMU changes. Tests 19–25 also showed that
neither the test-18 base, the full AB350M Matisse V9 PEI closure, that
closure plus a Matisse-microcode V1 `AmdProcessorInitPeim`, Matisse
microcode alone on the test-18 base, that closure without the AB350M
PSP PEIMs, nor the reduced Matisse-focused closure POSTs with the 3600,
and the first family-17h PSP/ABL/BHD transplant image
(`8m-mts-v9-min-psp`, EFS pointers written as physical MMIO in a
first-gen-mode EFS) did not change the no-POST signature either;
whether the EFS must be second-gen/REL-BIOS like the donor is the
current hypothesis. These are exactly what the mule is for.
