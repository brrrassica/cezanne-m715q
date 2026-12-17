# M715q Gen 1 firmware map (M11KT53A, 8 MiB)

Source: local pristine dump `dumps/m715q-10m2-mule/10m2-mule-1.bin`
(gitignored), SHA-256
`a6571025ba89e24617f16f9bc1f878e9096f264c9343dbef9f0e6b22fbe158c1`.
Six independent reads match byte-for-byte: three with flashrom and three
with YAFFlasher. The SPI part is a **Winbond W25Q64FW** (`W25Q64FWSIQ`
marking; flashrom reports `W25Q64.W`), **8 MiB and 1.8 V** (1.65–1.95 V),
on an M715q Gen 1 (MT `10M2`). UEFI version: **`M11KT53A`**, boot block
`1.53`, dated 2021-11-05.

Tools: UEFIExtract NE alpha 75 for the UEFI volumes, `tools/fvmap.py` for
volume boundaries, and `tools/psp-dir.py` for the AMD PSP region.
Offsets are hexadecimal and relative to the dump.

This is the Gen 1 counterpart to [`firmware-map.md`](firmware-map.md),
which maps the 16 MiB Gen 2 `M1XKT41A` image. The two machines are not the
same firmware generation: Gen 2 already runs AGESA V9 (`RavenPI-FP5-AM4`),
while Gen 1 runs the older monolithic AGESA V1.

## Top-level layout

| Range | Size | Content | Notes |
| --- | --- | --- | --- |
| `0x000000–0x037000` | 220 KiB | Pre-NVAR data | UEFIExtract calls it padding, but 32.7 % is non-`FF`; Lenovo-specific high-entropy blobs at `0x021ECE–0x0334B4` |
| `0x037000–0x057000` | 128 KiB | FV `FA4974FC-…` #0 | AMI NVAR store #1 |
| `0x057000–0x077000` | 128 KiB | FV `FA4974FC-…` #1 | AMI NVAR store #2 |
| `0x077000–0x087000` | 64 KiB | Unclassified | Non-blank, high entropy, no ASCII signatures |
| `0x087000–0x097000` | 64 KiB | PSP NVRAM | PSP directory entry type `0x04`, payload starts `NVSx` |
| `0x097000–0x098000` | 4 KiB | PSP directory | `$PSP` header + 20 valid entries |
| `0x098000–0x187000` | 0xF0000 | PSP payloads | Signed/encrypted blobs, scattered with `FF` gaps |
| `0x187000–0x680000` | 4.97 MiB | **Main FV** `4F1C52D3-…` | Contains the compressed DXE FV and a small second FV |
| `0x680000–0x800000` | 1.5 MiB | **PEI FV** `61C0F511-…` | PEI modules, AP startup pad, free space, PSP/fTPM NV tail |

The PSP region is effectively `0x087000–0x187000` (1 MiB). The
`$PSP` directory stores addresses in the SPI MMIO window, which for an
8 MiB image is based at `0xFF800000`; subtracting that base gives the
flash offsets in the PSP table below.

## Space utilization

Whole-flash byte statistics:

| Metric | Bytes | Share of 8 MiB |
| --- | ---: | ---: |
| Total flash | 8,388,608 | 100.00 % |
| Non-`FF` bytes (programmed content) | 4,685,223 | **55.85 %** |
| `FF` bytes (erased) | 3,703,385 | **44.15 %** |
| UEFI FV area (2 NVAR + main + PEI) | 7,049,216 | 84.03 % |
| Free space inside those FVs | 2,806,566 | **33.46 %** |
| PSP directory payload | 666,416 | 7.94 % |

So the image is just over half programmed. A third of the whole flash is
explicit free space inside UEFI volumes, and another ~0.9 MiB of `FF` is
inter-volume padding or gaps in the PSP region.

Per-region `FF` content:

| Region | Size | `FF` | Programmed |
| --- | ---: | ---: | ---: |
| `0x000000–0x037000` | 220 KiB | 67.27 % | 32.73 % |
| NVAR #1 | 128 KiB | 64.71 % | 35.29 % |
| NVAR #2 | 128 KiB | 2.96 % | 97.04 % |
| `0x077000–0x187000` | 1088 KiB | 46.27 % | 53.73 % |
| Main FV | 5092 KiB | 40.80 % | 59.20 % |
| PEI FV | 1536 KiB | 52.15 % | 47.85 % |
| **Whole flash** | **8192 KiB** | **44.15 %** | **55.85 %** |

Free space by volume:

| Volume | Free bytes | Note |
| --- | ---: | --- |
| Main FV `4F1C52D3` | 1,943,768 | 1.85 MiB, at `0x4A5728–0x680000` |
| PEI FV `61C0F511` | 776,480 | 0.74 MiB, at `0x7406E0` |
| NVAR #1 | 83,740 | |
| NVAR #2 | 2,578 | store nearly full |
| **Total** | **2,806,566** | **2.68 MiB** |

The PEI FV also contains a 780,400-byte `Startup AP data padding file`.
The 776,480-byte free-space entry is nested inside it, so the two are not
additive: the pad contributes ~3.9 KiB of overhead plus the free region.

## PSP directory

`$PSP` header at `0x097000`; 20 valid entries plus one erased sentinel.
Entry addresses are `0xFF800000 + flash offset`. Payload total:
**`0xA2B30` = 651 KiB** (plus the 4 KiB directory itself).

| Type | Size | Flash offset | End | Note |
| ---: | ---: | ---: | ---: | --- |
| `0x000` | `0x240` | `0x098000` | `0x098240` | |
| `0x001` | `0x79B4` | `0x0F3000` | `0x0FA9B4` | PSP heap strings in payload |
| `0x008` | `0x132DD` | `0x0FB000` | `0x10E2DD` | largest executable blob |
| `0x003` | `0x5B4C` | `0x099000` | `0x09EB4C` | PSP heap strings in payload |
| `0x002` | `0x1E020` | `0x10F000` | `0x12D020` | |
| `0x108` | `0x13015` | `0x12E000` | `0x141015` | |
| `0x005` | `0x340` | `0x09F000` | `0x09F340` | |
| `0x009` | `0x340` | `0x0A0000` | `0x0A0340` | |
| `0x007` | `0x100` | `0x142000` | `0x142100` | |
| `0x00B` | erased | — | — | address field `1`, excluded from the total |
| `0x00C` | `0x15A48` | `0x143000` | `0x158A48` | |
| `0x00D` | `0x340` | `0x0A1000` | `0x0A1340` | |
| `0x010` | `0x68DE` | `0x159000` | `0x15F8DE` | |
| `0x012` | `0x4FC7` | `0x160000` | `0x164FC7` | |
| `0x014` | `0x14BF7` | `0x165000` | `0x179BF7` | |
| `0x112` | `0x4E72` | `0x17A000` | `0x17EE72` | |
| `0x05F` | `0xC00` | `0x17F000` | `0x17FC00` | |
| `0x15F` | `0xC00` | `0x180000` | `0x180C00` | |
| `0x004` | `0x10000` | `0x087000` | `0x097000` | NVRAM (`NVSx` payload) |
| `0x01A` | `0x3000` | `0x184000` | `0x187000` | contains network-boot strings |
| `0x006` | `0x10C8` | `0x7FEF38` | `0x800000` | last bytes of the PEI FV |

Without pspTool on this image, only entries with a payload signature are
named (type `0x04` = NVRAM). The other labels above are raw type IDs, not
guesses.

## BIOS volumes

### Main FV `4F1C52D3-D824-4D2A-A2F0-EC40C23C5916`

`0x187000–0x680000`, 5,214,208 bytes; used 3,270,440; free 1,943,768.

| Offset | Size | Content | Note |
| --- | ---: | --- | --- |
| `0x187078` | `0x70` | Padding file | |
| `0x1870E8` | `0x27` | Raw `86E3F707-…` | |
| `0x187110` | `0x102C` | Freeform `414D94AD-…` | PE32 |
| `0x188140` | `0x7114` | Freeform `522A3FBC-…` | PE32 |
| `0x18F258` | `0x8D14` | Freeform `ECFBC2B4-…` | PE32 |
| `0x197F70` | `0x212E4` | Freeform `410F5895-…` | PE32 |
| `0x1B9258` | `0x20018` | AMI ROM hole | |
| `0x1D9270` | `0x1350` | Freeform `6C9013D0-…` | compressed section `0x601BC` |
| `0x1DA5C0` | `0x116` | Freeform `7BB28B99-…` | compressed section `0x64004` |
| `0x1DA6D8` | `0xCDA` | Freeform `DF4E14F2-…` | compressed section `0xBAC2` |
| `0x1DB3B8` | `0x2B4777` | Volume image `9E21FD93-…` | **nested DXE FV**, `0x8FC000` (8.98 MiB) uncompressed |
| `0x48FB48` | `0xABE` | Raw `A4E64D1B-…` | |
| `0x490FE8` | `0x1018` | Raw `05CA01FE-…` | AMI ROM hole |
| `0x492FE8` | `0x4018` | Raw `05CA0202-…` | AMI ROM hole |
| `0x497FE8` | `0x2018` | Raw `05CA0201-…` | AMI ROM hole |
| `0x49AFE8` | `0x1018` | Raw `05CA01FD-…` | AMI ROM hole |
| `0x49C000` | `0x9725` | Volume image `5C3DB34C-…` | small second FV |
| `0x4A5728` | `0x1DA8D8` | Free space | to `0x680000` |

The nested DXE FV `5C60F367-A505-419A-859E-2A4FF6CA6FE5` is the bulk of
the firmware: **2,836,343 bytes compressed on flash, expanding to
9,420,800 bytes**. That explains why the sum of leaf module sizes is
larger than the physical flash.

### PEI FV `61C0F511-A691-4F54-974F-B9A42172CE53`

`0x680000–0x800000`, 1,572,864 bytes.

- 73 PEI modules (764,500 bytes) plus `PeiCore` (20,686 bytes).
- `Startup AP data padding file`: 780,400 bytes, containing the
  776,480-byte free-space region (not additive).
- Volume Top File / SEC core: 4,296 bytes at `0x7FEF38` (also PSP entry
  type `0x06`).

Largest PEI modules:

| Size | Module |
| ---: | --- |
| 400,898 | `AmdProcessorInitPeim` |
| 53,906 | `TrEEPei` |
| 20,757 | `CryptoPPI` |
| 20,686 | `PeiCore` |
| 19,410 | `TcgPei` |
| 14,246 | `CapsuleX64` |
| 13,434 | `DxeIpl` |
| 12,510 | `UsbPei` |
| 12,410 | `AmdCpmInitPeim` |
| 11,930 | `StatusCodePei` |
| 10,542 | `CpuPei` |
| 8,974 | `AmiTpm20PlatformPei` |
| 8,961 | `FsRecovery` |
| 8,034 | `FchPei` |
| 7,858 | `AmdCpmOemInitPeim` |

### NVAR stores

Both are 128 KiB `FA4974FC-AF1D-4E5D-BDC5-DACD6D27BAEC` volumes. They hold
the usual AMI variables: `Setup`, boot entries and `BootOrder`, Secure Boot
`PK`/`KEK`/`db`/`dbx`, DMI data, Lenovo `LEM*`/EDU variables, and
`AMITSESetup`. The second store is 97 % programmed while the first is 65 %
empty.

## Microcode

Two AMD microcode patches are nested inside `AmdProcessorInitPeim`:

| CPU signature | Revision | Date | Size |
| --- | --- | --- | ---: |
| `0x00006600` | `0x06006012` | 2014-10-14 | 21,400 |
| `0x00006601` | `0x0600611A` | 2018-01-26 | 17,992 |

Both are family 15h (`0x06xxxxxx`) parts. There is **no Zen microcode** in
this image (the stock image therefore cannot patch Matisse/Cezanne).

### Embedded loader layout (TE offsets inside `AmdProcessorInitPeim`)

`AmdProcessorInitPeim` is FFS file GUID `DE3E049C-A218-4891-8658-5FC0FA7D4C78`
at `0x6ca548`; its TE image starts at `0x6ca58c` (file + `0x44`, after the
PEI depex and TE section headers). Runtime address = flash offset +
`0xFF800000`.

| Field | TE offset | Stock value | Meaning |
| --- | ---: | --- | --- |
| patch pointer table | `0x2a304` | `[0xfff27cc4, 0xfff26f74, 0]` | pointers to patch `0x6601`, patch `0x6600` |
| entry count byte | `0x2b314` | `2` | copied to `*arg2` by callback at TE `0x51108` |
| callback table immediate | `0x5111a` | `90 48 ef ff` (`0xffef4890`) | `movl $table,(%eax)` |
| patch loader | `0x3b8ab` | — | walks `count` entries, calls selector and writer |
| selector | `0x3b702` | — | compares header word `[patch+0x18]` with CPUID-derived signature |
| writer | `0x3b873` | — | writes patch address to MSR `0xc0010020`, verifies patch level via MSR `0x8b` against `[patch+4]` |

The selector is CPU/header driven: Matisse CPUID `0x00870F10` maps to header
word `0x8710`, which is present in the AB350M donor's Matisse patch.
`tools/inject-microcode.py` adds entries by placing a new pointer table and
patch bodies in free PEI FV space (in the trailing pad) and patching the
count byte and table immediate only; the stock 15h patches stay.

Donor microcode found in AB350M-HDV 10.50 (raw bodies): Matisse `0x00870F10`
rev `0x08701035` (3200 B, sha256 `61636f89…97586aa5`) at flash `0x603200`,
and Cezanne `0x00A50F00` rev `0x0A500014` (5568 B) at `0x8FFF00`. The donor
also carries its microcode load path in DXE (`AmdCcx*Dxe` references MSR
`0xc0010020`), whereas its PEI AGESA V9 stack has no monolithic
`AmdProcessorInitPeim`.

## AGESA and platform identity

The only embedded AGESA version string is **`AGESAStoneyPI V1.3.0.C`**.
This is the legacy AGESA V1 architecture, centred on two monolithic
components:

| Size | Module | Role |
| ---: | --- | --- |
| 400,898 | `AmdProcessorInitPeim` | PEI CPU/memory init, microcode container |
| 287,566 | `AmdAgesaDxeDriver` | DXE AGESA services |
| 9,250 | `AmiAgesaDxe` | AMI wrapper |
| 378 | `AmdInitPostPeim` | PEI wrapper |

The image contains Carrizo and Stoney platform code (`PMU0Carrizo`,
`SCSCarrizo`, `AGESAStoneyPI`) plus the IT8738 Super I/O, matching the
7th-generation A-series M715q.

### Key modules

| Category | Modules (size in bytes) |
| --- | --- |
| AGESA / CPU / memory | `AmdProcessorInitPeim` (400,898), `AmdAgesaDxeDriver` (287,566), `AmiAgesaDxe` (9,250), `MemDetect` (5,914), `MemSpd` (5,230) |
| SPI / flash | `AmdSpiRomProtectDxe` (5,890), `AmdSpiRomProtectPei` (470), `SmiFlash` (46,310), `SecSMIFlash` (18,906), `SecFlashUpdDXE` (4,902), `LEMSetFlashProtectedRange` (6,894) |
| Super I/O / FCH | `FchSmmInit` (283,202), `FchDxe` (277,818), `GenericSio` (29,478), `SioDxeInit` (8,894), `FchPei` (8,034), `IT8738PeiInit` (1,954) |
| Lenovo | `LenovoSpecialSwSmi` (8,818), `LenovoEDU` (5,962), `LEMHddSecurityEndProtocolHook` (34,766), `LEMDeviceGuardOEMPorting` (3,518) |
| Security / TPM | `Tcg2Dxe` (63,558), `CryptoSMM` (58,878), `SecurityStubDxe` (19,718), `SecureBootDXE` (12,418), `TrEEPei` (53,906) |

DXE/SMM module totals in the decompressed tree: 223 DXE drivers
(5,189,007 bytes), 87 SMM modules (1,281,370 bytes). The largest DXE
drivers are fingerprint/HDD-security and setup code
(`VfsFingerPrintDevice`, `Setup`, `UpekFingerPrintDevice`, `AMITSE`), not
AGESA.

## Can AGESA be transplanted into 8 MiB?

### The generation gap

This is not the same situation as the Gen 2 port. Gen 2 already runs an
AGESA V9 stack (`RavenPI-FP5-AM4 1.1.0.2`) with separate
`AmdSocAm4RvPei`, `AmdCcxZenRvPei`, `CbsSetupDxeRV`, `AmdPspPeiV1`, and
so on; the port plan swaps RV modules for ZP/CZN/MTS modules. Gen 1 runs
AGESA V1 with a single `AmdProcessorInitPeim` and `AmdAgesaDxeDriver`, and
no Zen modules at all.

A UEFIExtract inventory comparison against the Cezanne-capable ASRock
AB350M-HDV 10.50 donor (16 MiB, AGESA V9) shows:

| Metric | Gen 1 8 MiB | Donor 16 MiB |
| --- | ---: | ---: |
| Unique AGESA/AMD-named modules | 33 | 181 |
| Total unique size | 837,126 B (0.80 MiB) | 3,912,548 B (3.73 MiB) |
| Names in common | 16 (mostly `AmdCpm*` glue) | |
| Donor-only modules | — | 165, 3,735,004 B (3.56 MiB) |

Even the 16 shared names are not all the same slot: for example
`AmdCpmOemInitPeim` and `AmdSmmControl` have different GUIDs in the two
images, and `AmiAgesaDxe` shrinks from 9,250 to 2,446 bytes. The donor's
CPU, memory, CCX, NBIO, PSP and setup functions are separate modules
(`AmdSocAm4CznPei`, `AmdCcxZen3CznDxe`, `AmdMemAm4*`, `CbsSetupDxe*`,
`AodSetupDxe`, `AmdPspDxeV2*`) with no Gen 1 counterpart.

### Size budget

Free space available:

| Pool | MiB |
| --- | ---: |
| UEFI FVs (main + PEI + NVAR) | 2.68 |
| PSP region (`0x087000–0x187000` minus payload and directory) | 0.36 |

Donor AGESA subsets (unique modules, uncompressed). These are filters over
module names, so they are **lower bounds**, not a verified dependency
closure:

| Donor subset | Modules | Total | Net vs Gen 1's 0.80 MiB |
| --- | ---: | ---: | ---: |
| AM4 / Cezanne / Matisse / Zen3 core | 27 | 0.48 MiB | −0.32 MiB |
| + CBS / AOD setup | 48 | 1.27 MiB | +0.47 MiB |
| + PSP drivers | 74 | 1.68 MiB | +0.88 MiB |
| + memory / SMU / NBIO / fabric | 145 | 3.03 MiB | +2.23 MiB |

PSP payloads:

| Image | Directory payload |
| --- | ---: |
| Gen 1 | 651 KiB |
| Donor directory 0 | 1,115 KiB |
| Donor directory 1 (recovery copy) | 1,350 KiB |
| Donor union of both | 2,337 KiB |

### Verdict

**Answer: no, not as an AGESA transplant.** A pruned rebuild is
theoretically possible, but it is a different project from the Gen 2 port.

**Raw capacity is tight but not the decisive blocker.** A single-directory
Cezanne-class PSP is only ~0.46 MiB larger than the Gen 1 PSP, and the
broad AM4/Zen3 AGESA subset is ~2.2 MiB larger uncompressed. The DXE half is
LZMA-compressed on flash, so even the pessimistic uncompressed total
(≈2.7 MiB) is close to the 3.04 MiB combined free pool. With pruning it can
fit; a two-directory PSP plus the full donor stack cannot.

**The decisive blocker is the architecture, not the byte count.** Fitting
AGESA V9 into this image means replacing the entire AGESA core, the CBS/AOD
setup stack, the PSP drivers, the CPU/memory init path and their consumers.
That is a firmware rebuild, not a transplant, and it invalidates the
excision/insertion workflow in [`modding-plan.md`](modding-plan.md), which
is written for the Gen 2 AGESA V9 image. It also has to be done without
bricking the only 8 MiB unit.

Practical conclusion:

1. Treat the Gen 1 8 MiB unit as a **hardware, flashing and recovery
   mule**, not as the port target.
2. Keep the Cezanne/Matisse port on the **16 MiB Gen 2** image, where the
   AGESA generation already matches the donor.
3. If an 8 MiB port is ever attempted, start from the donor's V9 image and
   prune it to 8 MiB with M715q board support, rather than grafting V9 into
   this Gen 1 image.
4. If the mule must run 16 MiB test images, the realistic route is a
   pin-compatible **16 MiB 1.8 V** SPI part, not squeezing the image. See
   [Fitting a 16 MiB SPI flash](#fitting-a-16-mib-spi-flash-w25q128fw).

## Fitting a 16 MiB SPI flash (W25Q128FW)

The 8 MiB limit is a chip, not a platform, limit. The stock part is
`W25Q64FWSIQ` in 8-pin SOIC-8 208-mil. Its 16 MiB sibling
`W25Q128FWSIQ` (top marking `25Q128FWSQ`) is the same family, the same
1.65–1.95 V supply, the same pinout and the same package:

| | Stock | Replacement |
| --- | --- | --- |
| Part | `W25Q64FWSIQ` | `W25Q128FWSIQ` |
| Density | 64 Mbit / 8 MiB | 128 Mbit / 16 MiB |
| Supply | 1.65–1.95 V | 1.65–1.95 V |
| Package | SOIC-8 208-mil | SOIC-8 208-mil |
| Pinout | standard SPI | identical |

Both are 1.8 V. A 3.3 V part (e.g. `MX25L128`) must not be substituted.

### What it does and does not change

It removes the capacity blocker: the mule can then hold the 16 MiB
`M1XKT41A` image or any 16 MiB candidate, and recovery by clip works the
same. It does **not** make AGESA V9 fit the Gen 1 architecture, and it does
not by itself make a Gen 2 image boot on a Gen 1 board. Capacity was never
the decisive blocker ([Verdict](#verdict)).

### Two layouts to test

**Layout A: the existing 8 MiB image in the top half.** AMD SPI is mapped
top-aligned at the end of the 4 GiB address space. On the 8 MiB part the
window is `0xFF800000–0xFFFFFFFF`; on a 16 MiB part it is
`0xFF000000–0xFFFFFFFF`. Writing the 8 MiB image at offset `0x800000` (and
leaving the low 8 MiB erased) puts every byte at exactly the MMIO address
it had before. Absolute addresses inside the image, such as PSP directory
entries, still resolve. This isolates "does the larger chip work?" from
"does a different image work?".

Whether it boots unchanged depends on how the PSP locates its directory:
top-relative offsets still work, while any logic that assumes the flash
starts at `0xFF000000` will not. That is what this layout measures.

**Layout B: a native 16 MiB image.** A full 16 MiB `M1XKT41A` image, or a
rebuilt Gen 1 image, with the SPI base at `0xFF000000`. Everything
size-dependent must agree: PSP directory addresses, the embedded firmware
structure, NVRAM placement and the flash descriptor.

### Procedure

1. Re-read the stock chip and verify SHA-256
   `a6571025…58c1` before touching it.
2. Program `W25Q128FWSIQ` in a socket/adapter at **1.8 V**, not on the board.
3. Read it back and compare; write Layout A first (`0x800000` onward, low
   half `FF`).
4. Swap the chip with hot air, keeping the original labelled and intact.
5. Boot and observe. If Layout A fails but the chip reads, try Layout B.

This is mule work only. Do not touch the working daily M715q.
