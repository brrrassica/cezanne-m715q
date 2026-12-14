# Hardware bring-up guide (M715q)

How to prepare a ThinkCentre M715q for firmware modding, from barebone to
safe test platform. These steps apply to any M715q unit, stock or barebone.

## 0. What you need

Minimum to dump and recover safely:

- An M715q (the **mule**; never the working daily machine).
- A **CH341A** (or better, a Raspberry Pi/Pico) SPI programmer and a
  **SOIC8 clip**; a **SOIC8 socket** and a spare 16 MiB chip are strongly
  recommended once you start reflashing.
- A second machine to run the programmer and keep the pristine dump.
- Thermal paste and a screwdriver for CPU swaps.

To boot and test:

- A CPU supported by the stock BIOS (Bristol Ridge A-series such as the
  A8-9600, or an Athlon 200GE is the universal rescue choice), plus the
  target 3600/5600G.
- DDR4 SO-DIMMs (start with one JEDEC stick for first POSTs).
- The stock power brick; a larger one removes brownout risk during
  experiments (`docs/power-limit.md`).
- A piezo buzzer for the internal speaker header, and a USB-serial adapter
  if the board has the serial header.
- A **wall power meter** for any power-cap claim.
- An NVMe/SATA disk with an OS configured for auto-SSH for the definitive
  pass signal.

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

**Voltage check first:** the M715q flash is a **1.8 V** part (MX25U12873F on
the known unit). A bare CH341A drives 3.3 V (or 5 V on some clones); use a
1.8 V adapter/level shifter or a programmer with a 1.8 V mode. See
[`recovery.md`](recovery.md) §1.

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
  should therefore strip the protection modules present in the image:
  - `C178E415-6E49-469A-B73D-F6C5EB4101EB` — DXE driver `AmdSpiRomProtectDxe`
  - `9D5FD24C-53DF-44AC-A336-B4879CDB29D9` — PEI module `AmdSpiRomProtectPei`
    (raw GUID in the uncompressed PEI FV at `0xE23018`)
  - `F2A29BBB-12D0-402B-90EC-4064A0C3DE5A` — SMM module `AmdSpiRomProtect`:
    **not present in the M1XKT41A image** (`docs/firmware-map.md`); check a
    different dump before assuming it is absent there.

  Always verify presence per image after decompressing the DXE/SMM volume
  (`tools/rom-check.py` can only grep the uncompressed PEI one). Prior art:
  Win-Raid forum, confirmed working on ASRock DeskMini X300 by removing the
  DXE driver.

## 4. Headless boot verification (no iGPU CPUs like the 3600)

The M715q has no PCIe slot, so POST cards are not an option. Use, in order
of how early they can report:

1. **Serial console** (best): if the board has the unpopulated serial
   header, wire a USB-serial adapter (AMI debug is typically 115200 8N1;
   verify the pinout on your board revision). This gives real PEI/DXE
   messages instead of guesses.
2. **Piezo buzzer** on the internal speaker header: beep codes classify
   failures.
3. **NIC link LED**: if it links, DXE ran far enough to initialize the PHY.
4. **USB enumeration**: keyboard NumLock toggling means the USB stack is
   alive.
5. **Auto-SSH OS**: a `ping`/`ssh` answer 2–3 minutes after power-on is the
   definitive pass signal.

Interpreting the combination (hypotheses, not certainties):

| Serial | Beep | NIC link | USB | Likely stage / cause |
| --- | --- | --- | --- | --- |
| none | none | no | no | very early: PSP/ABL fails, memory training, or PEI hang before USB |
| none | some | no | no | PEI hang (memory/IOH/GFX path) |
| some | some | yes | maybe | DXE hang: driver dependency, SIO/SMC, graphics console |
| some | some | yes | yes | BDS/OS boot problem, not firmware POST |
| some | some | yes | yes | pass if SSH answers |

No single signal is proof of a stage; record all of them per attempt.

## 5. Flashing workflow

- **First-ever flash of a unit: external only.** The stock BIOS locks SPI
  access from the OS (see §3b), so the initial dump and the first modded
  image both go through the SOIC clip / socketed chip.
- **After flashing a modded image that strips the `AmdSpiRomProtect`
  modules** (see §3b; none of the current `roms/` images does this yet):
  boot the stock OS (or known-good mod) and flash over SSH with
  `flashrom -w build.rom`, reboot. This is the fast iteration loop.
- Lenovo capsule signing only protects Lenovo's own update tool; raw images
  flash fine via flashrom/FPT/AfuEfix.
- Every flash test happens with the pristine dump one clip/socket-swap away.
  With verified dumps, software bricks are always recoverable.

## 6. Power target

The target configuration runs a 35 W envelope (PPT/cTDP), set via AGESA
policy or hidden setup menus. Both a 3600 and a 5600G are expected to
deliver ~75–80 % of stock multi-core performance at 35 W, but **no firmware
cap is enforced yet** (see `docs/status.md` and `docs/power-limit.md`). Until
then use the runtime cap (`tools/power-cap.sh`) and measure at the wall.
Watch VRM thermals on first boots.
