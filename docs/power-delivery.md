# Power delivery in the M715q firmware

Where the UEFI image controls CPU/SoC/DRAM/chipset power, and how to compare
that between two M715q images (e.g. the Gen-2 reference and an older Gen-1
mule).

This is about **what the firmware configures**. It cannot by itself prove
how many VRM phases a board has, which controller is populated, or what
LDOs exist physically - for that you inspect the board. It *can* show
whether two images target the same rails, the same voltage IDs, and the
same board-power sequencing.

Source for the module table: the Gen-2 reference dump
`donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom` (M1XKT41A, Type 10VH).
Offsets are in the UEFIExtract tree's `info.txt`: for DXE modules they are
relative to the nested LZMA DXE volume, for PEI modules relative to the PEI
FV at `0xD00000`.

## The layers

Power delivery is split across several firmware layers, and it helps to
keep them apart:

| Layer | What it does | Where in the image |
| --- | --- | --- |
| **CPU core / SoC VRM** | Sets VID codes over SVI2 (SVI3 on newer SoCs) to the board's CPU/SoC VRM controllers; current/power limits | `AmdNbioSmuV9Dxe` (family 15h), `AmdNbioSmuV10Dxe` (Zen) |
| **Integrated LDOs (DLDO)** | Core/GFX low-dropout regulators inside the APU: bypass and PSM margin | same SMU modules |
| **DRAM rails** | `VDDIO` (DRAM), `VDDP` (DDR PHY), `VTT` (termination): program and restore | `AmdMemCzPei`, `AmdMemS3CzDxe`, `AmdPbsSetupDxe` |
| **Board / chipset sequencing** | VRM enables, power-good, S5/S3 rails, GPIO power sequence | Lenovo CPM modules (`AmdCpm*`), FCH modules (`Fch*`, `SbSoc*`) |
| **Runtime knobs** | ACPI/SMI methods to change VID/VDDP/VTT at runtime | AOD SSDT `8E1C914F-…`, ACPI table `7FD41B4B-…` |
| **User setup** | Pstate VID, CLDO_VDDP, PPT/TDC/EDC, memory/VTT trims | `CbsSetupDxeRV/ZP`, `AmdPbsSetupDxe` |
| **Thermal** | Fan curves and PWM, which protect the delivery network | `FanPolicyDxe`, CBS fan options |

## Gen-2 module inventory (evidence strings)

| Domain / rail | Module | File GUID | Tree offset | Evidence |
| --- | --- | --- | --- | --- |
| CPU+SoC VRM, current limits (Zen) | `AmdNbioSmuV10Dxe` | `6F960C35-FFED-4778-99A1-4D998CE519B9` | `0x176E78` (DXE) | `VRM_MAXIMUM_CURRENT_LIMIT`, `VRM_CURRENT_LIMIT`, `VddcrVddVoltageMargin`, `VddcrSocVoltageMargin`, `Telemetry_VddcrVdd…` |
| CPU VRM, DLDO (family 15h) | `AmdNbioSmuV9Dxe` | `5AD83885-8955-499B-8E9A-EBC24B6E76B1` | `0x16A8C8` (DXE) | `ForceVddcrCpuVidEn`, `ForceVddcrCpuVid`, `DldoBypass`, `DldoPsmMargin`, `Telemetry_VddcrCpu…` |
| Integrated core/GFX LDOs | `AmdNbioSmuV10Dxe` | same | `0x176E78` | `CoreDldoBypass`, `GfxDldoBypass`, `CoreDldoPsmMargin`, `GfxDldoPsmMargin` |
| DRAM `VDDIO`/`VDDP` | `AmdMemCzPei` | `6E67A6B5-84EF-4F26-902F-E508D8F3F1AF` | `0x53580` (PEI) | `AmdMemoryVddpVddr.Voltage`, `VDDIO = 1.%dV`, `VDDP = %s`, `Determine VDDIO` |
| DRAM `VDDIO` on S3 resume | `AmdMemS3CzDxe` | `E41BE5F9-EC41-454E-B125-A50EE117CA02` | `0xF4EF8` (DXE) | `VDDIO = 1.%dV`, `Warning: Initial Value for VDDIO has been changed.` |
| `VDDIO`/`VTT`/`VDDP` trims | `AmdPbsSetupDxe` | `BBB77CB9-762D-436C-AC40-8EE4901C3446` | `0x1F4210` (DXE) | `Adjust MEM VDDIO`, `Adjust VTT MEM`, `Adjust APU VDDP`, `Adjust VRM SVI2 - VDDCR_CPU` |
| Pstate VID, CLDO_VDDP, TDC/EDC | `CbsSetupDxeRV` | `3E7788CA-2BFC-4FCE-8122-5176CA492D9F` | `0x1D8EC0` (DXE) | 42 power strings: `Pstate0…7 VID`, `CLDO_VDDP voltage`, `VDDCR_CPU TDC Limit`, `VDDCR_SOC EDC Limit`, `GFX Core voltage` |
| same, Zeppelin build | `CbsSetupDxeZP` | `A5E369C8-ABF9-4B43-B212-FF1BFD35666D` | `0x1BCD50` (DXE) | 28 power strings (CLDO_VDDP, Pstate VID, PWM) |
| PCIe/GFX/NB voltage and VID | `AmdNbioBaseCZDxe` | `F81B1762-B783-4E64-AAE3-BE61B5A9039F` | `0x124888` (DXE) | `PcieSetVoltageCZ`, `VddNbVid`, `SCLK/GNB VID`, `GFX VID` |
| Runtime `CLDO_VDDP`, `SOC VID`, `VTT` | AOD SSDT | `8E1C914F-82F6-4AD6-BAE2-C1A33B19B9B1` | `0x7EAC40` (DXE) | `Set CLDO_VDDP`, `Set SOC VID`, `SVID`, `MVTTp` |
| Voltage-ID ACPI fields | freeform ACPI table | `7FD41B4B-42AE-47BA-BA77-87D3BD829E86` | `0x7C0C38` (DXE) | `RVID`, `DVID`, `SVID` |
| Board power sequence / GPIO | `AmdCpmOemRvInitPeim` | `4DF17188-F320-4715-82DA-A05DEF51F1D8` | `0x157AF0` (PEI) | table-driven; few strings |
| Board power / SMU glue | `AmdCpmSocAm4RvPei` | `EF351864-16F3-4A2F-B57D-3B9B785A6248` | `0x154000` (PEI) | table-driven |
| Board power / GPIO (DXE) | `AmdCpmSocAm4RvDxe` | `18EBDB3E-95C2-4725-AB63-74B478C475DE` | `0x1F3830` (DXE) | table-driven |
| GPIO init (power enables/PG) | `AmdCpmGpioInitPeim` | `DE3E049C-A218-4891-7469-4FC0AE853298` | `0x1607A8` (PEI) | GPIO tables |
| Board SMM power hooks | `AmdCpmOemSmm` | `B9B0F38D-1F27-4F46-9F44-42D694729882` | `0x6F34A8` (DXE) | SMI handlers |
| Fan / thermal | `FanPolicyDxe` | `FE2F54A9-017D-45C2-A82D-9822BCF14CA6` | `0x1FE708` (DXE) | fan policy |
| Chipset power states / reset | `FchKernDxe`, `FchTaishanDxe`, `SbSocRavenDxe`, `PowerButton`, `PowerLossFun` | see `firmware-map.md` | main FV / PEI FV | S3/S5 save, power button, power-loss handling |

Notes:

- `AmdNbioSmuV9Dxe` is the family-15h (Bristol Ridge) path; `V10` is the Zen
  path. Which one runs depends on the installed CPU, not on the board.
- The Lenovo image has **no AOD setup UI** (`docs/eco-mode.md`), so the
  runtime VDDG/VDDIO/VDDP/VTT knobs that an ASRock board exposes are absent;
  Lenovo exposes the CBS/PBS subset instead.
- The board-specific CPM modules contain mostly compiled tables, so absence
  of a rail name in their strings does not mean they do not touch it.

## What this proves and does not prove

It proves which rails and controls the firmware knows about, and lets you
detect if two images program a different rail set, different voltage IDs,
or different board sequencing.

It does **not** prove the physical circuit. Phase count, VRM controller
part numbers, inductor/capacitor population and LDO placement are board
facts. Two images can differ in firmware because they target different
**CPU families** (family 15h vs Zen) while the board hardware is identical -
that is the expected trap here: the same PCB `3130` shipped with both
Bristol Ridge and Raven Ridge, so a firmware difference may reflect the
CPU, not a different power design.

## Comparing with the older mule UEFI

Prerequisite: the mule's UEFI image. It is not in this repo and not on this
machine (searched), so the comparison is pending until the Gen-1 dump is
available.

Procedure once you have it:

```sh
# extract both images
uefiextract donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom all
uefiextract /path/to/mule.rom all

# compare power-delivery modules and strings
python3 tools/power-compare.py \
  donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom.dump \
  /path/to/mule.rom.dump
```

How to read the report (`=`, `~`, `+`, `-` are per module name + GUID):

- A **different** rail set (`VDDCR`, `VDDIO`, `VDDP`, `VTT`, `SVI`, `LDO`)
  is meaningful: it suggests the images configure different regulators.
- A module that exists only on one side may be a **CPU-family** difference
  (`SmuV9` vs `SmuV10`, `MemCz` vs `MemAm4`) rather than a board difference.
- Setup-only strings (`Adjust …`, `Pstate VID`) differ with the menu build,
  not necessarily with the hardware.

For a physical answer, also compare the boards directly: VRM controller
markings, phase counts, LDO/inductor population, and the power connector.
The two body tags already show the same 20 V × 3.25 A (65 W) input.

## No-POST power behaviour on the mule (tests 19–27)

Since the Ryzen 5 3600 was installed there is no POST on any image, but
the power behaviour is *not* uniform: with the proven test-18 image
(test 19) the board behaved normally at AC apply, while from the
test-20 session onward the board powers on by itself when AC is applied
and the power button does not respond to presses. The fan runs at
nominal (fixed EC default) speed in all no-POST sessions.

### Timeline

| Tests | Image class | POST? | Auto-power / button |
| --- | --- | --- | --- |
| 15–18 | A6-8570E + V1 images | boots to OS | normal button and power-loss behaviour |
| 19 | 3600 + proven test-18 image | no POST | **no auto-power** (operator-confirmed 2026-12-18) |
| 20–24 | 3600 + PEI-only Matisse variants | no POST | auto-power-on **first appears here** (test-20 session) and repeats every session; button unresponsive incl. the 4 s hold |
| 25–26 | 3600, incl. PSP/ABL transplants | no POST | same |
| 27 | 3600 + `8m-mts-v9-psp2` | flash verified, awaiting boot evidence | — |

### The two symptoms individually

Background (still true): on family-17h SoCs the PMC (SMU domain)
firmware is loaded by the PSP from the SPI PSP directory before the x86
cores are released, and managing the SLP_S3#/SLP_S4#/SLP_S5# handshake
is its job. Two consequences:

- A short power-button press is a firmware-mediated event (PWRBTN# →
  PMC → a suspend request that the OS/firmware stack consumes). On a
  machine whose firmware never runs, a short press doing nothing is
  *expected*, not anomalous.
- The 4-second hold is the hardware override path and does not need
  running firmware. Operator result (2026-12-18): **the 4 s hold does
  not cut power**, and has not since the behaviour first appeared —
  the override path is not executing. A healthy EC restoring last
  state would still force off; that model is dead (see below).

The nominal-speed fan fits the dead-firmware picture: fan PWM is
firmware-driven (test 18's Full Speed change is visible exactly because
firmware runs); at the EC default the fan sits at a fixed nominal duty.

### The test-19/20 contrast is the key datum

- Test 19 (3600 + the proven test-18 V1 image) did **not** auto-power.
- Auto-power-on first appeared in the test-20 session — the first image
  carrying Ryzen (Matisse V9) PEI code — and has repeated in every
  session since.

Two mechanisms fit:

**A. EC/PMC wedge (state latched since the first dead-on AC pull —
the simpler model).** Test 19's session ended the way no earlier
session had: AC pulled while the machine was stuck powered-on with a
dead host. If that wedged the EC's power state machine (or latched a
recovery state in its NVRAM), every later session would show exactly
this: rails on at AC apply, every button path dead including the 4 s
override, fan at default — regardless of which image is flashed. Under
this model the power symptoms carry no boot-depth information; they
are mule state.

(Exonerated lead: our own test-18 settings change. `Setup[44]=2` is
the ICE byte at offset `0x2C`, not an After-Power-Loss policy, and the
operator never enabled auto-power-on.)

**B. Reprogrammed power policy (image-correlated).** For PEI x86 code
to run at all, the stock Gen1 PSP/ABL chain would have to run on the
Matisse die far enough to release the cores. If it does — even
partially — the V9 closure's FCH/EC PEI modules could reprogram the PM
power-loss policy before AGESA crashes. Under this model auto-power is
real evidence that family-17h code partially executes on the mule,
which would move the failure point much deeper than assumed.

### Bisect result (2026-12-18): state, not image

Operator ran the ladder:

- (a) Free session with `8m-mts-v9-psp2` (test 27): same signature.
- (b) Re-flash of the historically normal test-19 image
  (`8m-s2nobra-mem-ice-nospi`, `52d0491b…`, double read-back verified)
  with the 3600 and AC applied **without draining first**: the power
  behaviour did **not** return to its test-19 baseline — the board
  still auto-powers at AC apply and the 4 s hold still does not cut
  power.

The image-correlated model (B) is therefore dead. The
auto-power-on + dead-button state is **latched mule state** (EC/PMC),
independent of which image is flashed. The no-POST conclusions of
tests 20–27 are unaffected — they rest on video/NumLock, not on the
power symptoms. Step (c) — full drain + CMOS coin-cell pull — result:

- (c) **The behaviour persists**: auto-power at AC apply and the dead
  4 s hold survive a full power drain and battery removal. All
  volatile-state models are dead (the EC also loses all power at AC
  unplug, so no EC-RAM wedge could have survived earlier sessions
  either). Surviving explanations:

  1. **EC NVRAM/flash policy** written around the first dead-on AC
     pull (end of test 19 / sessions 20+). Predicts a clean A6 boot +
     OS shutdown rewrites the policy to stock and the auto-power stops.
  2. **Stuck PWRBTN line / button hardware** (damaged around the CPU
     swap + thermal-paste session). Predicts a multimeter shows the
     button pads shorted to ground unpressed, or disconnecting the
     front-panel connector stops the auto-power.
  3. **PMC-side behaviour with the 3600** (no SMU firmware loads on
     any of our images). Predicts the button paths (short press and
     4 s override) stay dead on every no-POST 3600 session and work
     again as soon as the A6 runs its SMU firmware.

### A-B CPU result (2026-12-18): behaviour follows the socket content in real time

Same flash (`52d0491b…`, double read-back verified), CPU swapped only:

- A6-8570E installed: no self-power; normal power behaviour.
- Ryzen 5 3600 installed: self-power at AC apply + dead 4 s hold,
  immediately.

No stored state can flip with the CPU in real time — EC NVRAM, VBAT
domains and volatile wedges are all dead as explanations (the stuck
PWRBTN line was already ruled out by multimeter, and a continuously
stuck line would trip the force-off timer anyway). What remains is
PMC-side behaviour of the installed die:

- The A6's Bristol Ridge PMC loads its matching (Bristol-era) SMU
  firmware from the image's stock Gen1 PSP directory, initialises and
  holds proper S5 at AC apply; button paths work.
- The 3600's Matisse PMC has no matching firmware in any image flashed
  so far (Bristol-era PSP content in tests 19–24). An un-initialised
  Matisse PMC does not manage the SLP handshake; the sequencing powers
  the rails at AC apply and no firmware consumes PWRBTN events (short
  press or 4 s override).

This is not socket damage or pin incompatibility — AM4 keeps these
functions pin-compatible; it is the power-side signature of a die
whose power-management firmware never loaded.

**Thermal confirmation (operator, all 3600 sessions):** the Ryzen
5 3600 never got warm — not even once, in any session, including the
donor-stack transplants — despite the 35 W-class cooling loop, which
would warm a live 65 W die quickly; Bristol Ridge sessions get toasty
around the socket. A cold die under spinning rails means the SoC never
progressed past the PSP boot ROM: no SMU firmware, no memory training
(IMC training is measurably hot), no core release. The die draws only
standby-level power — firmware-locked at the front door in every
3600 session, with our BR-era content and with the donor stacks alike.

### Canary (with a caveat)

Self-power with the 3600 ≈ "no PMC firmware ran this session" is a
useful indicator for stock-content images, but confounded for
donor-content images: donor SMU firmware configured for the AB350M
(whose default AC-restore policy may be power-on) could initialise the
PMC and still self-power. Record the behaviour for every session, but
treat it as diagnostic mainly in combination with other evidence.

### Pivotal next test: the 3600 in the donor board

Superseded (2026-12-18, operator): the Ryzen 5 3600 is a known-good
retail chip that was pulled from the AB350M-HDV donor board, where it
booted Matisse content on its stock 10.50 BIOS. The PSB-fused-chip
theory is therefore dead (retail chips ship unfused, and this chip
proven runs ASRock-signed PSP content), and a donor-board chip test is
moot. The failure locus is confirmed to be board/image-side: the same
chip + the same PSP content work on the donor board, and never get past
the PSP boot ROM on the mule, in any EFS layout so far.

### POST-time address audit (2026-12-18): which fetches leave the 8 MiB window

Full byte audit of the donor and both transplants, with the coreboot EFS
field map (`0x10` legacy `psp_directory`, `0x14` `new_psp_directory`,
`0x18/0x1c` bios0/bios1, `0x20` bios2, `0x24` mode word, `0x28` bios3).

Donor convention map (AB350M 10.50 — boots Matisse, mode word
`0x24=0xfffffffe`): the working image mixes styles per level:

| Level | Style in the donor |
| --- | --- |
| EFS `0x14` (new_psp), `0x20` (bios2), `0x28` (bios3 → 2BHD) | plain offsets |
| EFS `0x18/0x1c` (bios0/1 → other-gen BHDs), promontory | physical `0xff…` |
| 2PSP combo entries | mixed: Matisse `0xbc0a0100` → `0xff260000` physical; Raven `0xbc0c…` → plain |
| dir4 `$PSP` — all 31 locations | physical `0xff26xxxx` |
| main BHD — all 24 locations | plain `0x5exxxx` |
| bios0/bios1-target BHDs (`0x240000` addl `0x420`, `0x3af000` addl `0x430`) | all locations physical |

The transplants reproduced these per-level conventions faithfully
(dir4 physical, BHD plain, combo entry physical like the donor's
Matisse entry) — the interim "internally inconsistent chain / build
bug" reading is retracted; it came from a mis-offset donor EFS dump.

The donor proves the ROM consumes values per entry: physical-looking
values are used literally, plain values get a base added. The base is
the size-sensitive part. An 8 MiB part decodes only
`0xff800000`–`0xffffffff`; a plain value V resolves in-window only
under a window-relative base (`0xff800000 + V`) — under the donor's
fixed `0xff000000` base, or read literally, it lands out of window.

Required Matisse POST fetches vs the 8 MiB window:

| Step | test 26 (`8m-mts-v9-psp`) | test 27 (`8m-mts-v9-psp2`) |
| --- | --- | --- |
| EFS at `0xff820000` | in | in |
| `new_psp_directory` | `0xff8a1400` physical — in | `0xa1400` plain → `0xff0a1400` — **out** |
| 2PSP Matisse entry | `0xffca6000` — in | in |
| dir4 payload fetches (bootloader, SMU FW, ABL0-7, PSP_NV) | `0xffca6400`–`0xffdd8f70` — in | in |
| `bios2` | `0xff8a1500` — in | `0xa1500` plain — **out** |
| BHD payload fetches (APCB, PMU firmware 0x64/0x65/0x66, microcode, BIOS reset image, ROM_ARMOR) | plain `0xa1800`–`0x5f9000` — **out** | **out** |

Both failures are consistent with one mechanism: every plain offset
resolves below the 8 MiB decode window. Test 27 dies at the first EFS
pointer; test 26 walks EFS → 2PSP → dir4 fine and dies at the first BHD
payload fetch — and the PMU firmware (types 0x64/0x65/0x66) lives in
the BHD, so the power-management micro never gets firmware. That is
exactly the observed self-power-at-AC-apply + cold-die signature: the
power symptoms and the no-POST have a single cause. The stock M715q
image contains no `$BHD` at all (Bristol does not use the EFS BIOS
path), so no stock precedent is lost by reshaping the BHD.

### The 8 MiB fix and the base-model control (staged 2026-12-18, pre-session)

- `8m-mts-v9-psp3` (`3640e8f3…`, `--all-physical`, **queued test 29**):
  donor mode word `0xfffffffe`, but every pointer in the Matisse chain
  is a literal MMIO address (EFS `0x14`/`0x20`, 2PSP entry, all dir4
  locations, all BHD locations); bios3/2BHD erased (the donor proves
  Matisse boots via bios2 directly). Zero plain offsets remain, so
  every required POST fetch lands inside the 8 MiB window under every
  base model. Physical BHD precedent: the donor's bios1-target BHD
  (`0x430` additional_info, physical locations).
- `8m-mts-v9-psp3plain` (`22e1c9fe…`, `--all-plain`, queued test 30):
  everything plain. Boots only if the ROM's REL-BIOS base is
  window-relative — the base-model control; failing alongside psp3
  would pin the base as fixed.
- 16 MiB SPI chip swap: demoted from "decisive experiment" to control
  (donor image verbatim, then BHD-payload-swapped); pursue in parallel,
  decisive only if both 8 MiB candidates fail.

### Safety for flash sessions

The board now powers itself on at AC apply. Never attach the CH341A
clip with AC connected, and drain before every flash so the board
cannot self-power with the programmer attached.

### What to record for test 27

Video/POST and NumLock remain primary. Power observations, in order:
auto-power at AC apply, short-press effect, 4 s hold result, and
whether auto-power returns on the next AC apply. Under A the
auto-power presence/absence says nothing about the image quality; the
4 s-hold outcome and any video are the signals that matter.

## Related

- [`power-limit.md`](power-limit.md) - capping power at runtime or in
  firmware.
- [`ctdp.md`](ctdp.md) - the cTDP/PPT/TDC/EDC CBS questions.
- [`eco-mode.md`](eco-mode.md) - the AOD Eco Mode preset.
- [`firmware-map.md`](firmware-map.md) - full image layout.
- [`tools.md`](tools.md) - `power-compare.py` and the other tools.
