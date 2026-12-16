# Super I/O access in the M715q firmware

Where the UEFI image talks to the board's LPC Super I/O (SIO), what the
keyboard/serial/GPIO paths are, and how to compare that between two M715q
images (for example the Gen-2 reference and the older Gen-1 mule).

This describes **what the firmware does**. The SIO chip, its pin mux, which
physical connectors exist, and which sensors are wired to it are board facts
that need board inspection.

Source for the module table: the Gen-2 reference dump
`donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom` (M1XKT41A, Type 10VH).
Offsets are from the UEFIExtract tree's `info.txt`; DXE offsets are relative
to the nested LZMA DXE volume, PEI offsets to the PEI FV at `0xD00000`.

## What "Super I/O" covers here

The board uses an **ITE IT8738** LPC Super I/O. The firmware touches it from
several layers, not one driver:

| Layer | Modules | Role |
| --- | --- | --- |
| PEI early init | `IT8738PeiInit` | First configuration of the SIO during PEI |
| DXE driver | `SioDxeInit`, `GenericSio` | Installs the SIO protocol, enumerates logical devices |
| SMM | `SmmGenericSio`, `UltraFunctionSwSmi`, `UltraFunctionTable` | SMI-time SIO access (NVRAM/straps, vendor functions) |
| Keyboard | `KbcEmul`, `KbcEmulDxe`, `Ps2Main` | PS/2 keyboard controller emulation and PS/2 drivers |
| ACPI | four SSDTs (below) | Runtime AML methods that poke the SIO index/data ports |
| Setup UI | `Setup` | "IT8738 Super IO Configuration", serial ports, hardware monitor |
| Board GPIO | `AmdCpmGpioInitPeim`, `AmdCpmGpioInitDxe`, `AmdCpmGpioInitSmm` | Board GPIO tables used by the power/SIO sequence |
| Chassis | `ChassisIntrusionS3`, `ClearChassisIntrusion`, `DisableChassisIntrusion` | Chassis-intrusion handling |

## Gen-2 SIO module inventory

| Module | File GUID | Tree offset | Layer | Evidence |
| --- | --- | --- | --- | --- |
| `IT8738PeiInit` | `9029F23E-E1EE-40D1-9382-36DD61A63EAA` | `0x151F58` | PEI | module name; body contains 0x2E and 0x4E |
| `SioDxeInit` | `4E82091E-32A1-4689-8A00-CDE41ED63CDD` | `0x2C5EB8` | DXE | `$SIOINIT`, `$SIOINIT3` |
| `GenericSio` | `8EEF9AD2-463E-425F-A4FE-2F6783D6F97E` | `0x42AF48` | DXE | `AMI Generic LPC Super I/O Driver`, `SIO_DEV_STATUS_VAR` |
| `SmmGenericSio` | `2486829B-D3F3-47EC-827A-FC104907FC5C` | `0x716DE8` | SMM | `$SIOINIT`, `$SIOINIT3` |
| `KbcEmul` | `3B24F79D-91A0-46FF-BE29-458AE211FAC5` | `0x723238` | SMM | `KbcEmul` |
| `KbcEmulDxe` | `81A4F912-E72F-44ED-8931-16A9FE9650E0` | `0x308C00` | DXE | `KbcEmulDxe`, `UsbSupport` |
| `Ps2Main` | `5FECEF6B-5FA4-4570-8163-0CF72A9C04C5` | `0x44CD48` | DXE | `AMI PS/2 Driver`, `Generic PS/2 Keyboard/Mouse` |
| `AmdCpmGpioInitPeim` | `DE3E049C-A218-4891-7469-4FC0AE853298` | `0x1607A8` | PEI | GPIO tables |
| `AmdCpmGpioInitDxe` | `71032D4B-4B91-4EC1-AD53-81827FB43108` | `0x206868` | DXE | GPIO tables |
| `AmdCpmGpioInitSmm` | `CD1C556B-62BF-4EEC-8E73-7731F8E847B2` | `0x6FBB50` | SMM | GPIO tables |
| `UltraFunctionTable` | `EB098808-8FC1-4FB1-AB66-26784633B745` | `0x3DA170` | DXE | AMI vendor function table |
| `UltraFunctionSwSmi` | `5D1C5BFF-3B25-4983-9A33-D4691BB3E9A3` | `0x7A9F28` | SMM | `UltraFunctionSwSmi`, `Sub1LastRun` |
| `ChassisIntrusionS3` | `E378875C-3282-48A0-A9A8-B1E4E16BD513` | `0x144998` | PEI/DXE | chassis intrusion resume path |
| `ClearChassisIntrusion` | `DA97681C-A9E3-4209-A9D5-F9E98152F39A` | `0x3CD380` | DXE | clears intrusion latch |
| `DisableChassisIntrusion` | `E12929EF-F08C-4E26-8290-281740D874DE` | `0x3CE438` | DXE | disables intrusion detection |
| `Setup` | `899407D7-99FE-43D8-9A21-79EC328CAC21` | `0x20F368` | DXE | `IT8738 Super IO Configuration`, `Hardware Monitor`, `Serial Port 1..6 Configuration (COMA..COMF)` |

## How the SIO is actually accessed

The ACPI tables are the most readable evidence. Four SSDTs contain ITE
index/data access:

| ACPI table | Tree offset |
| --- | --- |
| `7FD41B4B-42AE-47BA-BA77-87D3BD829E86` | `0x7C0C38` |
| `3642B53D-2697-4909-AEA2-796546B2ABAE` | `0x7CE598` |
| `89D41B4B-42AE-47BA-BA77-87D3BD829E86` | `0x7D9E18` |
| `C118F50D-391D-45F4-B3D3-11BC931AA56D` | `0x7F48D8` |

Their AML shows the classic ITE sequence:

- **Index/data ports**: `0x2E`/`0x2F` and `0x4E`/`0x4F`. The AML names the
  base `SP1O` (set to `0x2E`) and declares an `IOID` device with `INDX` at
  the base and `DATA` at base+1.
- **Unlock key**: write `0x87`, `0x01`, `0x55`, then `0x55` on port `0x2E`
  (or `0xAA` on port `0x4E`), then write the logical-device number to
  register `0x07`. The AML contains `INDXphLDN_` ("put LDN") and an `EXFG`
  ("exit config") method that writes `0x02` to the index port.
- **Logical devices** are named in a field over `INDX`/`DATA`: `SCF1`..`SCF6`
  (serial/config functions), `CKCF`, `CR2D`, `ACTR` and others.
- Other AML names: `HWMI`/`HWMD` (hardware-monitor index/data),
  `\_SB.GPIO`, `Serial Port1 Address`, `Wake from Serial Port Ring`.

The `Setup` HII page exposes the same chip as **IT8738 Super IO
Configuration** with a **Hardware Monitor** page, six serial-port pages
(COMA-COMF), and SATA SGPIO controls. The DXE drivers `GenericSio` and
`SioDxeInit` implement the access protocol; `SmmGenericSio` does the same
from SMM.

## What this proves and does not prove

It proves that the image targets an ITE IT8738-class LPC SIO, which index
ports and logical devices it uses, and which firmware modules implement the
access.

It does **not** prove which SIO part is soldered on a given board, how its
pins are muxed, which UARTs are exposed on headers, or what the hardware
monitor inputs measure. Those are board facts.

One such board fact, from the Gen 1 mule (MT `10M2`, BIOS `M11KT53A`): its
BIOS setup **exposes none of the serial menus** — no
`IT8738 Super IO Configuration` page, no `Serial Port 1..6 Configuration`,
no console redirection — although all of those strings are present in the
`Setup` module and the HII code. The pages are compiled out or gated on a
board/config flag in this build, so the `COM1` header's UART cannot be
enabled from the setup UI. Enabling it needs either a hidden-page toggle
(e.g. an AMI setup question not shown) or firmware surgery; meanwhile the
`serial-breadcrumb` driver (`docs/tools.md`) drives the 16550 directly and
only needs the hardware muxed to the header.

## Comparing with the Gen 1 mule UEFI

The Gen 1 mule dump exists locally (`dumps/m715q-10m2-mule/10m2-mule-1.bin`,
gitignored; mapped in `docs/firmware-map-gen1.md`), so the comparison is
runnable:

```sh
python3 tools/sio-mem-compare.py <gen2-dump> <mule-dump> --domain sio
```

The script reports, per SIO module (`=`/`~`/`!`/`+`/`-`), the differing
evidence strings and the ITE access signature (ports and unlock bytes).

How to read it:

- A **different SIO module set** or a **different ITE signature** is
  meaningful: it suggests the two images target different SIO configurations.
- The same IT8738 signature on both sides suggests the same SIO family and
  access method, even if the ACPI tables or Setup pages differ.
- A module that differs only in body bytes (`!`) is a same-strings code
  change; a module with different strings (`~`) is a configuration change.
- Unlike memory training, SIO differences are **not** explained by the
  bundled CPU family - the SIO is board logic. But a BIOS version change can
  still rewrite the tables, so compare the BIOS version first.

## Related

- [`power-delivery.md`](power-delivery.md) - the board power sequencing and
  GPIO modules overlap with the SIO path.
- [`memory-training.md`](memory-training.md) - the DRAM side, and the
  companion comparison script.
- [`tools.md`](tools.md) - `sio-mem-compare.py`.
- [`firmware-map.md`](firmware-map.md) - full image layout.
