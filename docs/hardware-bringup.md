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

- Happy path: boot the stock OS (or known-good mod), flash over SSH with
  `flashrom -w build.rom`, reboot.
- Lenovo capsule signing only protects Lenovo's own update tool; raw images
  flash fine via flashrom/FPT/AfuEfix.
- Every flash test happens with the pristine dump one clip/socket-swap away.
  With verified dumps, software bricks are always recoverable.

## 6. Power target

Final configuration runs a 35 W envelope (PPT/cTDP), set via AGESA policy or
hidden setup menus. Both a 3600 and a 5600G deliver ~75–80 % of stock
multi-core performance at 35 W. Watch VRM thermals on first boots despite the
low cap.
