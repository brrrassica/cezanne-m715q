# Project status

Snapshot: 2026-12-17. This file is the single place that answers "where are
we?" Update it whenever a workstream changes state.

**One-line status:** the first modified-content 8 MiB image **boots**:
`8m-v1net-blank` (`4308cd60…`, four network DXE modules blanked in place)
reaches UEFI setup. The root cause of every earlier silent hang is
identified: it is the offset shift from real deletions, not module absence.
The port recipe is therefore **blank modules in place (never move a
survivor) and recompress into the stock slot** — shrinking is disproven
(tests 9–11): a shortened FFS file hides the files behind the DXE file
(setup OK, boot launch dead), and a shrunk section in a stock-sized file
does not even POST. The blanked network modules free ~86 KB inside the
stock DXE slot — that headroom, not a shrink, is the insertion budget.
Serial console is
shelved (the mule BIOS exposes no COM menus),
and the board does not POST while the SOIC clip/programmer is attached.
The 65 W A8-9600 stays eliminated. The power-cap work is researched and
scaffolded, not enforced.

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
| `8m-v1net-s2dinert` | control: = `s2dual` with every insert's PEI depex rewritten in place to an unsatisfiable same-size expression (`--v9-inert`); files present, never dispatched | total diff vs `s2dual` = 626 bytes, all inside the 11 depex payloads; file table/layout identical; depex parses `PUSH(FF…)×N AND×(N−1) END`; decoded DXE/VTF/main-FV walk unchanged; flashed and read back byte-identical (built-in verify + 3 clean reads; one intermediate read glitched a 2,804-byte `0x50350c–0x503fff` span 0xFF→0x00 — read-side, not write; clip contact history), **boot test pending** |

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
   handoff PPI every stock PEIM uses). The surviving theory: V9 modules
   dispatch on top of V1 and one of them is fatal. `8m-v1net-s2dinert`
   (depex-neutralised inserts, 626-byte diff vs `s2dual`) discriminates
   mechanics vs dispatch in one flash. The 65 W A8-9600
   never POSTs (no display in any RAM configuration; discoloured pins) and
   stays eliminated. Remaining runtime questions — which `CbsSetupDxe*` is
   active, whether the NBIO/CBS page is reachable, actual wall power, and
   whether the S2 port candidate POSTs — can be answered on this unit.
2. **No recovered `SetPptLimit` SMU message ID.** A wrong ID can hang the
   SMU, so the driver stays a no-op until it is validated on hardware.
3. **MSR `0xC0010061` P-state limits are read-only** (error-on-write), so
   that ID-free fallback is dead.
4. **PSP signature risk.** Swapping ABL/SMU blobs (Layer B) may fail PSP
   verification if the Lenovo and donor OEM keys differ.

## Next actions

In order:

1. Boot-test `8m-v1net-s2dinert` (`5b2ac26d…`), clip off before power-on.
   It differs from the no-POSTing `8m-v1net-s2dual` by exactly the 11
   insert depex payloads (626 bytes): same files, same layout, same V1
   stack — only the V9 modules can never be dispatched. Boots →
   mechanics valid and V9 dispatch is the killer; no POST → the mere
   presence of the files is fatal.
2. If `s2dinert` boots: the V9 PPI producers and the pass-1 Bristol
   Ridge pair are the suspects. Iterate with selective depex edits
   (e.g. inert everything but one module per flash, or drop the two BR
   pass-1 modules entirely) — the tooling now supports per-build depex
   surgery. If it does not POST: same-size pad-file control at the same
   offsets (`--v9-inert` + pad bodies), and if that also fails, declare
   the 8 MiB mixed-AGESA route dead without serial and pivot to the
   16 MiB chip swap (`W25Q128FWSQ`, Gen 2 image at `0x800000`).
3. Swap the 8 MiB SPI part for the 16 MiB 1.8 V `W25Q128FW`
   (`docs/firmware-map-gen1.md` §Fitting a 16 MiB SPI flash): program it in
   a socket, then test the existing 8 MiB image in the top half first.
4. Serial console is shelved until the `COM1` header pinout/levels are
   known; the breadcrumb image (`8m-v1net-bc`) is ready to test then.
5. Check which `CbsSetupDxe*` runs and whether the NBIO Common Options page
   is reachable (`docs/ctdp.md`).
6. Measure wall power with a meter; decide whether cTDP in setup is enough
   or whether a firmware default/image change is needed.
7. Only then attempt Layer B (ABL/SMU) and an enforced power cap.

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
(recompressed DXE) and `8m-v1net-blank` (four network modules blanked in
place), so board, socket, RAM, video, external flashing and recovery are
functional, and DXE module absence is harmless when no file moves. Every
image that shifts a surviving DXE file's offset hangs silently. The board
does not POST while the SOIC clip/programmer is attached; that is not a
firmware fault. A boot rewrites only NVAR #1 and the PSP training block;
every code region stays byte-identical. The 65 W A8-9600 never POSTs with
multiple known-good DIMMs across single/dual channel and both slots, and
its pins are discoloured; it is not a usable CPU.

**Assumed / unproven:** that a
mixed-AGESA (V9 closure) image can dispatch cleanly on the Gen 1 skeleton
— the two naive variants are **falsified by tests 12–13** (V9 replacing
V1: no POST; V9 inserted alongside V1: no POST with stock V1 training
untouched); the header audit cleared insert mechanics (files are
byte-convention-identical to native PEIMs) and showed 8/11 inserts are
dispatchable on the Gen 1 PEI, so the live theory is **V9 dispatch on
top of V1 is fatal** — `8m-v1net-s2dinert` (depex-neutralised inserts)
tests it next; that the donor graphics
modules fix headless POST; that APCB from the donor trains memory on the
M715q; that cTDP will accept a 35 W setting; that a firmware power cap is
enforceable without signed SMU changes. These are exactly what the mule
is for.
