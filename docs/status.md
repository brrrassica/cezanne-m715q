# Project status

Snapshot: 2026-12-15. This file is the single place that answers "where are
we?" Update it whenever a workstream changes state.

**One-line status:** the Gen 1 mule **POSTs and reaches UEFI setup** with a
35 W Bristol Ridge A6-8570E, and the control image `8m-v0` **boots**, so the
external flash/verify/recovery loop is proven on hardware. The deletions-only
`8m-v1` is flashed and readback-verified, awaiting its boot test. The 65 W
A8-9600 was eliminated (never POSTs, even with verified-good RAM). The
power-cap work is researched and scaffolded, not enforced.

## Workstreams

| Workstream | State | Evidence / notes |
| --- | --- | --- |
| Firmware archaeology / map | **Done** | `docs/firmware-map.md` (16 MiB Gen 2) and `docs/firmware-map-gen1.md` (8 MiB Gen 1): layouts, PSP directories, microcode, key modules, space use |
| CPU-support gating analysis | **Done** | `docs/modding-plan.md` §4: no Lenovo CPU blacklist; the gate is AGESA + microcode + PSP |
| Headless-POST analysis | **In progress** | Halt points located by inspection; the actual hang is an unproven hypothesis until the mule with serial/beeps |
| AGESA transplant (Layer A) | **Built, unverified** | `v1`–`v3`; full rebuild in `v3` (`docs/transplant-log.md`) |
| `$BL2` microcode/APCB | **Built, unverified** | `v4`–`v6`; pspTool-valid checksums, microcode matches the donor |
| SPI-lock removal | **Not started in images** | Plan and GUIDs in `docs/hardware-bringup.md` §3b; no built image strips it yet |
| Power cap — firmware | **Researched, not enforced** | `docs/power-limit.md`, `docs/ctdp.md`, `docs/eco-mode.md`; driver scaffold in `v7` is a no-op |
| Power cap — runtime | **Done and tested** | `tools/power-cap.sh` + `tools/tests/test-power-cap.sh` (4/4 pass) |
| Subsystem mapping (power, SIO, memory) | **Gen-2 done; Gen-1 blocked** | `docs/power-delivery.md`, `docs/superio.md`, `docs/memory-training.md`; comparison tools ready, need the mule image |
| 8 MiB size-optimisation plan | **v0 boots; v1 flashed** | `docs/8mb-port-plan.md`; `roms/m715q-8m-v0.rom` (control) boots, `-v1.rom` (deletions) flashed and readback-verified, `-v2.rom` (V9 PEI closure) built but not flashed. All built with `tools/gen1-build.py` |
| Hardware bring-up | **Proven loop** | Gen 1 mule POSTs to UEFI setup with an A6-8570E (35 W Bristol Ridge; NumLock on, BIOS `M11KT53A`) and boots the `8m-v0` control image. The 65 W A8-9600 never POSTs and is eliminated. Working daily M715q is not modded |

## Image matrix

All images live in `roms/` and match `roms/SHA256SUMS` (verified with
`sha256sum -c`): `v1`–`v7` are 16 MiB Gen 2, `8m-v0`–`8m-v2` are 8 MiB
Gen 1. `8m-v0` boots on the mule; `8m-v1` is flashed and readback-verified;
the 16 MiB `v1`–`v7` remain unbooted.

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
| `8m-v1` | 8 MiB Gen 1 deletions only: fingerprint, network boot, badging, HDD security | only the DXE LZMA payload differs from the pristine dump; dropped modules absent; PSP intact; flashed and read back byte-identical, boot test pending |
| `8m-v2` | `8m-v1` + AGESA V9 PEI closure (`AmdProcessorInitPeim`/`AmdInitPostPeim` out, Czn/Mts/Zen3 PEI in) | PEI volume re-parses, no duplicate GUIDs, DXE payload identical to `8m-v1` |

Hashes are in `roms/SHA256SUMS`; per-image details and lessons are in
`docs/transplant-log.md`.

## Blockers

1. **Built image boots; no modded image booted yet.** The Gen 1 8 MiB unit
   reaches UEFI setup with an A6-8570E (35 W Bristol Ridge) and boots the
   byte-identical `8m-v0` control, so board, socket, RAM, video and the
   flash/recovery loop work. `8m-v1` is flashed and awaiting its boot test;
   `8m-v2` has never been flashed. The 65 W A8-9600 never POSTs (no display
   in any RAM configuration; discoloured pins) and is eliminated. Remaining
   runtime questions - which `CbsSetupDxe*` is active, whether the NBIO/CBS
   page is reachable, actual wall power, whether a modded image POSTs - can
   now be answered on this unit.
2. **No recovered `SetPptLimit` SMU message ID.** A wrong ID can hang the
   SMU, so the driver stays a no-op until it is validated on hardware.
3. **MSR `0xC0010061` P-state limits are read-only** (error-on-write), so
   that ID-free fallback is dead.
4. **PSP signature risk.** Swapping ABL/SMU blobs (Layer B) may fail PSP
   verification if the Lenovo and donor OEM keys differ.

## Next actions

In order:

1. On the mule: `8m-v0` booted; `8m-v1` is flashed. Next: boot `v1` and
   confirm the deletions POST, then decide whether `v2` is worth a flash.
2. Flash a rescue-CPU-safe image (supported 35 W CPU first) to prove the
   image is structurally bootable, then the 3600 headless. The 8 MiB Gen 1
   unit is a hardware/recovery mule, not the AGESA V9 port target
   (`docs/firmware-map-gen1.md`).
3. Swap the 8 MiB SPI part for the bought 16 MiB 1.8 V `W25Q128FW`
   (`docs/firmware-map-gen1.md` §Fitting a 16 MiB SPI flash): program it in a
   socket, then test the existing 8 MiB image in the top half first.
4. Wire the optional serial header and capture evidence; test beep/NIC/USB
   signals from `docs/hardware-bringup.md` §4.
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
(35 W Bristol Ridge) and boots the `8m-v0` control image, so board, socket,
RAM, video, external flashing and recovery are functional with family 15h
parts. A boot rewrites only NVAR #1 and the PSP training block; every code
region stays byte-identical. The 65 W A8-9600 never POSTs with multiple known-good
DIMMs across single/dual channel and both slots, and its pins are
discoloured; it is not a usable CPU.

**Assumed / unproven:** that a mixed-AGESA image boots; that the donor
graphics modules fix headless POST; that APCB from the ASRock donor trains
memory on the M715q; that cTDP will accept a 35 W setting; that a firmware
power cap is enforceable without signed SMU changes. These are exactly what
the mule is for.
