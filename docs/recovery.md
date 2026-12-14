# Brick recovery runbook

For a mule that no longer POSTs after a bad flash, or for verifying that a
flash actually worked. The guiding rule: **you can always recover from a
software brick if you have a verified pristine dump and working external
programming.** Never start experiments without both.

Related: dump/flash basics in [`hardware-bringup.md`](hardware-bringup.md),
image validation in [`tools.md`](tools.md).

## 0. Before you need this

- Keep a **verified pristine dump of that exact machine** in three places
  (machine, USB stick, another PC). Verify it with `sha256sum` and
  `python3 tools/rom-check.py`.
- Keep a **spare 16 MiB chip** and, ideally, a soldered SOIC8 socket.
- Know your power brick and keep the stock one.

## 1. Electrical warning: the flash is 1.8 V

The M715q's SPI NOR chip is a **1.8 V** part (the stock unit's is an
MX25U12873F). A bare CH341A drives 3.3 V (some clones 5 V) on its SPI pins;
connecting it directly can damage the chip or give unreliable reads.
Use a **1.8 V adapter/level shifter** (or a programmer with a 1.8 V mode),
and confirm the chip's voltage marking before clipping. This also explains
why marginal reads happen: the top region is the first to go bad.

## 2. Diagnose: is it really bricked?

Try, in order:

1. Power off, unplug, wait, clear CMOS (if accessible), retry.
2. Boot with the **rescue CPU** (Bristol Ridge A8-9600 or Athlon 200GE),
   which is supported by more image generations than the 3600/5600G.
3. Watch serial/beeps/NIC/USB as described in
   [`hardware-bringup.md`](hardware-bringup.md) §4. No serial, no beep, no
   NIC link, no USB = firmware is not reaching PEI; treat as bricked.
4. If an OS still boots, you are not bricked: re-flash in-OS (only works on
   an image that stripped `AmdSpiRomProtect`).

## 3. External recovery (works for every brick)

1. **Unplug power** and any battery. Remove the CPU? Not necessary, but the
   board must be unpowered.
2. Attach the 1.8 V-capable programmer with a SOIC8 clip (or pull the
   socketed chip). If the clip is unreliable, desolder.
3. **Read** the chip and save `bad.rom` (do not erase yet):
   ```sh
   flashrom --programmer ch341a_spi -r bad.rom
   ```
   Confirm it is 16 MiB and not all `0xFF`/all zeros.
4. **Write the pristine dump** for that machine (or the official capsule if
   this is a bring-up image, per the documented policy):
   ```sh
   flashrom --programmer ch341a_spi -w pristine.rom
   ```
5. **Verify by read-back**, not by trusting the write:
   ```sh
   flashrom --programmer ch341a_spi -v pristine.rom
   ```
   A read-back mismatch means a bad clip/contact or a failing chip; retry
   or replace it.
6. Reboot with the rescue CPU first, then the target CPU.

## 4. If the chip is damaged

Fit a new 16 MiB SOIC8 part (pin-compatible; check the voltage), program the
pristine image externally, and keep the old chip as a backup. A socket makes
this a 20-second swap.

## 5. Do / don't

- **Do** flash whole 16 MiB images only.
- **Do** verify every write by read-back and hash.
- **Do** keep the previous working image, not just the pristine one.
- **Don't** flash the top per-machine region (NVRAM/PSP NV/DMI) from another
  unit's dump; it can carry that unit's data or an inconsistent state.
- **Don't** run a 3.3 V programmer on the 1.8 V chip.
- **Don't** experiment on the working daily M715q.
- **Don't** assume a failed POST means a bad flash: it may be a genuine
  firmware/AGESA mismatch. Re-flashing the pristine image tells you which.
