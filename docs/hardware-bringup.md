# Hardware bring-up guide (M715q)

How to prepare a ThinkCentre M715q for firmware modding, from barebone to
safe test platform. These steps apply to any M715q unit, stock or barebone.

## 1. Confirm the unit

Boot any CPU (or use the bundled one) and check, from Linux:

```sh
dmidecode -t baseboard   # expect: Product Name "3130", Version SDK0J40697
dmidecode -t bios        # expect ROM Size: 16 MB
cat /proc/cpuinfo        # cpu family 23 = Zen
```

The same PCB (`3130`) shipped with Bristol Ridge A10 CPUs and Ryzen PRO
2400GE. Either unit is fine; A10-bundled units are usually cheaper.

## 2. Update to the latest stock BIOS first

Use Lenovo's official update package for the M715q **before** any modding.
This gives a known-good baseline and the newest OEM board code.

## 3. Dump the SPI flash — the single most important step

```sh
# Identify chip
flashrom --programmer ch341a_spi

# Dump twice and verify
flashrom --programmer ch341a_spi -r dump1.rom
flashrom --programmer ch341a_spi -r dump2.rom
sha256sum dump*.rom       # hashes must match
```

Rules:

- The dump of **that specific machine** is the base for its mods. Never mod
  another unit's dump.
- Keep 3 copies of the pristine dump (machine, USB stick, another PC).
- Ideally desolder the chip and fit a SOIC8 socket; a second chip preloaded
  with the pristine dump makes recovery a 20-second swap. Clipping repeatedly
  on a dense 1L board eventually lifts pads.

## 3b. In-OS SPI access is locked (read this before trying flashrom over SSH)

Lenovo's BIOS enables AGESA `AmdSpiRomProtect`, which clears two clear-once
bits in the FCH SPI controller on every boot. Verified on a Promontory rev
0x61 M715q:

```
SPI_Cntrl0 = 0x4f0c2105 → SpiAccessMacRomEn=0, SpiHostAccessRomEn=0
ERROR: State of SpiAccessMacRomEn or SpiHostAccessRomEn prohibits full access
```

- This is a hardware lock re-armed by signed PSP/ABL code at every reset;
  no flashrom version works around it. Lenovo's own flash tool works only
  because it goes through signed SMM/capsule paths.
- Consequence: the first dump of any unit **must** come from the SOIC clip,
  and all early flashing is external (clip/socketed chip).
- Escape hatch: removing the protection modules from our own images restores
  in-OS flashrom access for all later iterations. The first modded build
  should therefore strip:
  - `C178E415-6E49-469A-B73D-F6C5EB4101EB` — DXE driver `AmdSpiRomProtectDxe`
  - `F2A29BBB-12D0-402B-90EC-4064A0C3DE5A` — SMM module `AmdSpiRomProtect`
  - `9D5FD24C-53DF-44AC-A336-B4879CDB29D9` — PEI module `AmdSpiRomProtectPei`
  (Prior art: Win-Raid forum, confirmed working on ASRock DeskMini X300 by
  removing the DXE driver.)

## 4. Headless boot verification (no iGPU CPUs like the 3600)

The M715q has no PCIe slot, so POST cards are not an option. Use:

1. A piezo buzzer on the internal speaker header → beep codes classify
   failures (no beep + no NIC link = very early failure, etc.)
2. NIC link LED — if it links, DXE ran far enough to init the PHY
3. USB enumeration — keyboard NumLock toggling = USB stack alive
4. A NVMe/SATA OS configured with auto-SSH; a `ping`/`ssh` answer 2–3 min
   after power-on is the definitive pass signal
5. Check the board for an unpopulated serial header; a USB-serial adapter
   gives real AMI debug output

## 5. Flashing workflow

- **First-ever flash of a unit: external only.** The stock BIOS locks SPI
  access from the OS (see §3b), so the initial dump and the first modded
  image both go through the SOIC clip / socketed chip.
- **After the first modded image** (which strips the `AmdSpiRomProtect`
  modules, see §3b): boot the stock OS (or known-good mod) and flash over
  SSH with `flashrom -w build.rom`, reboot. This is the fast iteration loop.
- Lenovo capsule signing only protects Lenovo's own update tool; raw images
  flash fine via flashrom/FPT/AfuEfix.
- Every flash test happens with the pristine dump one clip/socket-swap away.
  With verified dumps, software bricks are always recoverable.

## 6. Power target

Final configuration runs a 35 W envelope (PPT/cTDP), set via AGESA policy or
hidden setup menus. Both a 3600 and a 5600G deliver ~75–80 % of stock
multi-core performance at 35 W. Watch VRM thermals on first boots despite the
low cap.
