# 35 W power cap: what is possible and what is not

Goal: stop the mule from browning out on a 65 W brick by capping the
socket to 35 W, ideally as firmware image `v7` based on `v4`.

## What the firmware actually contains

Searched the stock image, `v4` and the AB350M-HDV donor (raw image plus
the decompressed nested DXE volume, since the interesting strings are
inside the LZMA volume):

- The CBS setup forms do expose power knobs. The string package in the
  `v4` nested DXE volume contains (UTF-16):
  - `Socket PPT Limit [mW]`
  - `VDD_CPU TDC Limit [mA]`, `VDD_SOC TDC Limit [mA]`, EDC variants
  - `cTDP`, `TDP Control`, `PPT Control`
- No numeric power limit is stored anywhere. Searching for the natural
  defaults as little-endian words (`88000`, `65000`, `76000`, `56000`,
  `45000`, `35000`) finds **zero** hits in the stock image, in `v4`, and in
  the setup module itself. The options therefore default to "auto" (0),
  and the SMU derives STAPM/PPT/TDC/EDC from the CPU's fused values.
- The code that pushes limits to the SMU
  (`GnbSmuLoadPkgPowerParamsCZ`, `GnbSmuLoadTdcLimitParamsCZ`,
  `GnbSmuLoadEdcLimitParamsCZ`, `GnbSmuLoadCtdpParamsCZ`, …) reads a
  runtime config structure; it has no hard-coded wattage to patch.
- The SMU/PMU firmware that actually enforces the limits lives in the
  signed PSP chain (Layer B). Changing it invalidates the signature, so
  it is not a modifiable layer.
- The AGESA headers confirm the fields exist (`PLATFORM_POWER_LIMIT`:
  `CfgPkgPwrLimitAC/DC`, `CfgSystemConfiguration`, `CfgPlatStapmConfig`
  with `CfgStapmScalar/Boost/TimeConstant`) and are populated from
  build-config/APCB items (`BLDCFG_PPT_LIMIT_AC`). A scan of the SMU PEI
  module found no `0xFFFFFFFF` "auto" pair or wattage defaults stored
  inline, so they are supplied at runtime rather than compiled in.
- The setup defaults live in HII varstore data that the firmware builds at
  runtime; I could not locate an IFR `DEFAULT` opcode for the PPT question
  in the image. Even if a default were patched, it only takes effect after
  NVRAM is cleared, and it cannot be verified without the mule.

## Conclusion

A hard 35 W cap cannot be implemented as a reliable blind firmware patch
in this image, and it cannot be verified without hardware. **No
power-capped v7 was built** rather than shipping an unverifiable change
that looks like a cap but may do nothing (or, worse, misconfigure the SMU).
The `v7` that does exist is a no-op driver scaffold (see "v7 scaffold"
below), not a cap.

If the goal is protection on the bench, use the runtime cap below.

## Why an injected `SetPptLimit` DXE driver is not a shortcut

The next idea is always "inject a tiny DXE driver that sends the SMU
message at boot". Feasibility check on this image:

- The SMU code is the Carrizo/Zen-era path: the PEI volume has
  `GnbSmuLoadPkgPowerParamsCZ`, `GnbSmuLoadStapmLimitParamsCZ`,
  `GnbSmuLoadTdcLimitParamsCZ`, `GnbSmuLoadCtdpParamsCZ` (@0xD7F5xx),
  i.e. it already *loads* these limits from a config structure.
- The SMU firmware itself is in the signed PSP directory (0.19.53.0 on
  the secondary $PL2 chain, plus the SMU FW/FW2 entries in $PL2 and the
  $PL2 at 0x498000). A driver cannot change the SMU's message set.
- A Zen2 (Matisse) needs SMU ~46.x and Zen3 (Cezanne) ~56.x; family 15h
  (Bristol Ridge) uses yet another SMU interface. The message ID for
  `SetPptLimit` differs per generation, and sending a wrong ID to an SMU
  can hang the platform.
- The driver would also need a dependency expression so it runs *after*
  AGESA SMU init, and the DXE volume is nearly full.

So a single driver "for any CPU" is not realistic, and it cannot be
validated without the mule and serial access. Injecting an untested
mailbox poke into a flash image is the kind of change that bricks a boot
without giving any evidence it capped power.

### What a driver would actually hook into

There is a clean SMU services layer in the image (so a driver would not
have to poke raw mailbox registers):

- PEI installs `gAmdNbioSmuServicesPpiGuid` (`0xD62914`:
  "gAmdNbioSmuServicesPpiGuid is installed"), with `InstallSmuV9Ppi`
  (family 15h, @0xD82840) and `InstallSmuV10Ppi` (Zen, @0xD855AC).
- DXE consumers `Locate SmuServices Protocol` (@0x140390, @0x146A88 in
  the nested DXE volume) and route through `NbioSmuServiceRequestV9/V10`.

That is the right interface, but the protocol structure layout and the
`SetPptLimit` service ID are not documented in the image and would have
to be recovered by disassembling the V9/V10 request handlers - then
validated on hardware.

Disassembly progress (`AmdNbioSmuV10` DXE module, PE32+ EFI driver,
`a334e8c1-f49f-49aa-9f82-9210205fc1fb`):

- The protocol GUID is **`669ED5B1-49A3-4C59-9D2D-0432AD6CDB61`**
  (`.data` VA 0xB198; it appears in ~48 DXE modules, i.e. it is the
  shared SmuServices protocol).
- The service request is function 0 of the protocol interface
  (`call *(%rax)` after `gBS->LocateProtocol`, and `LocateProtocol` is at
  `EFI_BOOT_SERVICES` offset 0x140 on x86-64, confirmed in the code).
- The handler writes SMN mailbox registers (`0x3B10564`, `0x3B10998`…)
  through a read/write helper; the message ID is supplied by the AGESA
  caller, so the ID enum is not visible in this module.

Recovering the exact `SetPptLimit` ID needs more disassembly across the
AGESA callers, and any recovered value still has to be validated on the
mule (a wrong ID can hang the SMU). The driver is therefore scaffolded,
not flashed.

## v7 scaffold (built, statically validated)

`roms/m715q-agesa-transplant-v7.rom` (sha256
`16d8d22ec0b23eb21a080ecc998da03230e6f6eb460919c47d59ef86707566c4`) is
`v4` plus `drivers/smu-power-cap`, a fail-safe DXE driver:

- FFS `A72E5C10-2B7D-4E63-9D41-5F0C8B1A6E42`, sections DXE_DEPEX
  (`PUSH 669ED5B1-... END`), PE32, UI.
- It locates the SmuServices protocol and then does nothing:
  `SMU_PPT_MSG_ID` is 0 until the message ID is verified on the mule.
- Validation: the nested DXE FV has 440 files (v4 had 439); the only
  added file is the driver; all 439 shared files are byte-identical to
  v4; its PE32 equals the compiled binary and its depex is correct; the
  outer FV header checksum is valid and everything before the BIOS FV is
  identical to v4. (fv-validate.py still reports the same pre-existing
  per-file checksum errors that untouched v4 has.)

Flashing v7 on the mule is a safe test of the injection/LZMA-growth
pipeline (the driver is a no-op), not a power cap.

## APCB token check

The donor APCB `TOKN` group was decoded with the published APCB v3 token
layout (boolean/u8/u16/u32 records keyed by a 32-bit UID). Its values are
memory/voltage timings - no PPT/TDP token, and no 35000/65000/88000 value.
The Lenovo APCB has no `TOKN` group at all. So APCB is not a route to the
power limit either.

## P-state limit is not writable

The ID-free fallback (cap via MSR `0xC0010061`) does not work. Per the AMD
BKDG (coreboot `src/include/cpu/amd/msr.h`, CoreFreq issue #87):

- `PstateMaxVal` = bits 6:4, read-only ("Error-on-write")
- `CurPstateLimit` = bits 2:0, read-only ("Error-on-write")

A `wrmsr` to `0xC0010061` raises #GP, i.e. it would fault the driver at
boot instead of capping the CPU. The P-state *definition* MSRs
(`0xC0010064+i`) are writable with a kernel module, but rewriting P0's
FID/VID is far riskier than the original problem.

## Decision status

The options, and where things stand:

1. **Runtime cap** (`tools/power-cap.sh`) - safe and testable; use it on the
   bench. Re-applied after each boot.
2. **Larger power adapter** - removes the brownout risk entirely and is the
   simplest fix; no firmware work needed.
3. **cTDP via the CBS setup page** - the preferred firmware route
   (`docs/ctdp.md`): AGESA already programs the SMU from the variable, so no
   SMU message ID has to be recovered. Needs the mule to verify the menu is
   reachable and that a 35 W value is accepted.
4. **Experimental DXE driver** - scaffolded and statically validated (`v7`),
   but untested; it would stay a no-op until the mule with serial is
   available.

See [`status.md`](status.md) for the current choice and blockers.

## See also

- [`ctdp.md`](ctdp.md) - the cTDP/PPT/TDC/EDC CBS questions and their
  form/varstore trace in the Lenovo image.
- [`eco-mode.md`](eco-mode.md) - how AMD's AOD Eco Mode preset programs the
  same PPT/TDC/EDC knobs.
- [`status.md`](status.md) - current state and next actions.

## Runtime cap for the mule

`tools/power-cap.sh` detects the CPU family and applies the right cap:

```
sudo tools/power-cap.sh            # 35000 mW
sudo tools/power-cap.sh 30000      # different limit
tools/power-cap.sh --dry-run       # show what it would do
```

- **Zen (family 17h/19h, e.g. 3600/5600G):** `ryzenadj` sets
  STAPM/PPT-fast/PPT-slow to the limit - a real socket power cap.
- **Family 15h (Bristol Ridge A8-9600):** there is no SMU PPT mailbox, so
  it derates the top P-state instead (`cpupower frequency-set --max
  2.4GHz`), which is the only software lever. That reduces power but is
  not a calibrated wattage cap.
- It must be re-applied after every reboot.
- Dispatch logic is covered by `tools/tests/test-power-cap.sh` (no
  hardware needed).

The 3600/5600G default PPT is ~88 W, so the Zen cap is what actually keeps
a 65 W brick alive under load. A larger brick removes the brownout risk
without derating the CPU - and is the only thing that helps the 65 W
A8-9600 at full load.
