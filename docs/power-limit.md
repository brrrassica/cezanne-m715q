# 35 W power cap: what is possible and what is not

Goal: stop the mule from browning out on a 65 W brick by capping the
socket to 35 W, ideally as firmware image `v7` based on `v4`.

## What the firmware actually contains

Searched the stock image, `v4` and the AB350M HDMI donor (raw image plus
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
- The setup defaults live in HII varstore data that the firmware builds at
  runtime; I could not locate an IFR `DEFAULT` opcode for the PPT question
  in the image. Even if a default were patched, it only takes effect after
  NVRAM is cleared, and it cannot be verified without the mule.

## Conclusion

A hard 35 W cap cannot be implemented as a reliable blind firmware patch
in this image, and it cannot be verified without hardware. **`v7` was not
built** rather than shipping an unverifiable change that looks like a cap
but may do nothing (or, worse, misconfigure the SMU).

If the goal is protection on the bench, use the runtime cap below. If a
firmware cap is still wanted later, the honest path is a small DXE driver
that sends the SMU `SetPptLimit`/STAPM messages at boot, developed and
tested on the mule with serial access - not a data patch.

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
