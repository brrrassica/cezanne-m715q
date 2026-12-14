# Project status

Snapshot: 2026-12-14. This file is the single place that answers "where are
we?" Update it whenever a workstream changes state.

**One-line status:** the firmware has been mapped and several transplant
images have been built and statically validated, but **nothing has been
boot-tested yet** — the test mule is not available. The power-cap work is
researched and scaffolded, not enforced.

## Workstreams

| Workstream | State | Evidence / notes |
| --- | --- | --- |
| Firmware archaeology / map | **Done** | `docs/firmware-map.md`: full 16 MiB layout, PSP/BIOS directories, microcode, key modules |
| CPU-support gating analysis | **Done** | `docs/modding-plan.md` §4: no Lenovo CPU blacklist; the gate is AGESA + microcode + PSP |
| Headless-POST analysis | **In progress** | Halt points located by inspection; the actual hang is an unproven hypothesis until the mule with serial/beeps |
| AGESA transplant (Layer A) | **Built, unverified** | `v1`–`v3`; full rebuild in `v3` (`docs/transplant-log.md`) |
| `$BL2` microcode/APCB | **Built, unverified** | `v4`–`v6`; pspTool-valid checksums, microcode matches the donor |
| SPI-lock removal | **Not started in images** | Plan and GUIDs in `docs/hardware-bringup.md` §3b; no built image strips it yet |
| Power cap — firmware | **Researched, not enforced** | `docs/power-limit.md`, `docs/ctdp.md`, `docs/eco-mode.md`; driver scaffold in `v7` is a no-op |
| Power cap — runtime | **Done and tested** | `tools/power-cap.sh` + `tools/tests/test-power-cap.sh` (4/4 pass) |
| Subsystem mapping (power, SIO, memory) | **Gen-2 done; Gen-1 blocked** | `docs/power-delivery.md`, `docs/superio.md`, `docs/memory-training.md`; comparison tools ready, need the mule image |
| Hardware bring-up | **Blocked** | Mule hardware pending; the working daily M715q is not modded |

## Image matrix

All images are 16 MiB, live in `roms/`, and match `roms/SHA256SUMS`
(verified with `sha256sum -c`). **None has been booted.**

| Image | What it changes | Static verification |
| --- | --- | --- |
| `v1` | One PEI module: `AmdNbioGfxRVPei` | one diff region; transplanted TE hash equals the donor's |
| `v2` | One DXE module: `AmdSocAm4RvDxe` | PE32 hash equals the donor's |
| `v3` | Full AGESA rebuild: 33 PEI + 57 DXE modules replaced, 9 inserted, 14 obsolete removed | strict FV walk, no duplicate GUIDs, 62/62 DXE and 37/37 PEI donor hashes match |
| `v4` | `$BL2`: Cezanne + Matisse microcode added | pspTool checksum valid; payloads byte-identical to the donor |
| `v5` | `v4` + donor `APCB_COPY` | pspTool valid; APCB topology is a guess |
| `v6` | `v4` + donor `APCB` and `APCB_COPY` | pspTool valid; APCB topology is a guess |
| `v7` | `v4` + no-op `smu-power-cap` DXE driver | 440 DXE files vs 439; 439 shared files byte-identical to `v4`; depex and PE32 checked |

Hashes are in `roms/SHA256SUMS`; per-image details and lessons are in
`docs/transplant-log.md`.

## Blockers

1. **No test mule.** Runtime questions (which `CbsSetupDxe*` is active,
   whether the NBIO/CBS page is reachable, actual wall power, whether any
   image POSTs) cannot be answered without it.
2. **No recovered `SetPptLimit` SMU message ID.** A wrong ID can hang the
   SMU, so the driver stays a no-op until it is validated on hardware.
3. **MSR `0xC0010061` P-state limits are read-only** (error-on-write), so
   that ID-free fallback is dead.
4. **PSP signature risk.** Swapping ABL/SMU blobs (Layer B) may fail PSP
   verification if the Lenovo and donor OEM keys differ.

## Next actions

In order:

1. On the mule: dump stock via clip, verify with `tools/rom-check.py` and
   against the official capsule (`tools/fvmap.py`).
2. Flash a rescue-CPU-safe image (Bristol Ridge A8-9600 first) to prove the
   image is structurally bootable, then the 3600 headless.
3. Wire the optional serial header and capture evidence; test beep/NIC/USB
   signals from `docs/hardware-bringup.md` §4.
4. Check which `CbsSetupDxe*` runs and whether the NBIO Common Options page
   is reachable (`docs/ctdp.md`).
5. Measure wall power with a meter; decide whether cTDP in setup is enough
   or whether a firmware default/image change is needed.
6. Only then attempt Layer B (ABL/SMU) and an enforced power cap.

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

**Assumed / unproven:** that a mixed-AGESA image boots; that the donor
graphics modules fix headless POST; that APCB from the ASRock donor trains
memory on the M715q; that cTDP will accept a 35 W setting; that a firmware
power cap is enforceable without signed SMU changes. These are exactly what
the mule is for.
