# Glossary

Terms as they are used in this repository. CPU-generation names are the
confusing part: the same silicon has a marketing name, a code name and a
family/model number, and AMD's firmware modules use yet another spelling.

## Platform and firmware

| Term | Meaning |
| --- | --- |
| **AGESA** | AMD Generic Encapsulated Software Architecture — AMD's reference CPU/chipset initialization package embedded in the BIOS. The Lenovo image carries `AGESA!V9 RavenPI-FP5-AM4 1.1.0.2`. |
| **PI** | AGESA "Platform Initialization" version. `ComboAM4v1` is the PI 1.0.0.x family (Zen/Zen+/Zen2/Picasso); `ComboAM4v2` is PI 1.2.0.x (Zen3/Cezanne). |
| **PSP** | Platform Security Processor — the ARM coprocessor inside the CPU package that runs first, verifies and loads firmware, and trains memory via the ABL. |
| **ABL** | AGESA Boot Loader — runs on the PSP, initializes memory/SoC, then releases x86. |
| **SMU** | System Management Unit — microcontroller in the CPU package that enforces power/thermal/clock limits. Its firmware is signed and loaded through the PSP chain. |
| **PMU** | Power Management Unit firmware/data loaded alongside the SMU. |
| **APCB** | AGESA PSP Configuration Block — board-specific memory topology, voltages and timings. Must match the AGESA version. |
| **APOB** | AGESA PSP Output Block — memory-training results written each boot. |
| **PSP directory / BIOS directory** | Tables in the flash describing signed firmware entries. The BIOS directory is often called `$BHD`/`$BL2`; secondary PSP directory copies are `$PL2`. |
| **RTM** | Run-Time Module / BIOS reset image firmware that the PSP copies into DRAM. |
| **fTPM** | Firmware TPM implemented by the PSP. |
| **BHD / BL2 / PL2** | Shorthand for the BIOS directory header (`$BHD`), its level-2 copy (`$BL2`), and the PSP level-2 directory (`$PL2`). |
| **SPI** | Serial Peripheral Interface flash bus. On this machine the BIOS chip is a 16 MiB SOIC8 SPI NOR flash. |
| **SOIC8** | 8-pin surface-mount package of the flash chip; a clip or socket attaches here. |
| **CH341A** | Common USB SPI programmer used with a SOIC8 clip. |
| **flashrom** | Open-source SPI flashing utility used for dumps and in-OS writes. |
| **Promontory** | AMD B350-class chipset/PCH in this machine (FCH, PCI ID 1022:790e). |
| **FCH** | Fusion Controller Hub — the chipset block containing the SPI controller. |
| **SMN** | System Management Network — AMD's internal register bus, addressed as `0x3B1_xxxx` style registers. |
| **MSR** | Model-Specific Register, accessed with `rdmsr`/`wrmsr`. |
| **SMM** | System Management Mode, the privileged x86 mode used for platform services. |
| **PSMI / APMC** | The SMI invocation mechanisms used by firmware/ACPI to call SMM. |

## UEFI image structures

| Term | Meaning |
| --- | --- |
| **FV** | Firmware Volume — a container of UEFI firmware files. |
| **FFS** | Firmware File System file — one module (driver, PEIM, …) inside an FV, made of sections. |
| **PEIM / DXE / SMM** | PEI-phase module / DXE-phase driver / SMM driver. |
| **PE32 / TE** | Executable image formats used inside FFS sections. |
| **DXE_DEPEX** | Dependency expression controlling when a DXE driver is dispatched. |
| **GUID-defined section** | A section whose type is a GUID; here, the LZMA-compressed wrapper around the nested DXE FV. |
| **LZMA** | Compression used for the nested DXE volume. |
| **NVAR / NVRAM** | The variable store (Setup settings, boot order, Secure Boot keys, DMI). Per-machine. |
| **HII** | Human Interface Infrastructure — the UEFI setup menu machinery. |
| **IFR** | Internal Forms Representation — the bytecode describing setup pages and questions. |
| **Varstore** | The named NVRAM blob a setup question is stored in (e.g. `NBIO Common Options`, id `0x5000`). |
| **ONE_OF / NUMERIC / SUPPRESS_IF** | IFR opcodes: multiple-choice question, numeric question, and a conditional-hide rule. |
| **BDS** | Boot Device Selection phase, which sets up consoles and boots the OS. |
| **ConOut** | UEFI console output protocol. Without a GOP, there may be no ConOut device. |
| **GOP / VBIOS** | Graphics Output Protocol / the video BIOS blob behind it. |
| **UEFITool / UEFIExtract** | Tools for browsing and extracting UEFI images. This repo uses the NE A58 branch. |
| **pspTool / PSPTool** | Tool for parsing PSP/BIOS directories and AMD firmware blobs. |

## Power and performance

| Term | Meaning |
| --- | --- |
| **TDP** | Thermal Design Power — the nominal CPU power class (e.g. 65 W). |
| **cTDP** | Configurable TDP — a socket power budget the firmware or user can set. Not wall power. |
| **PPT** | Package Power Tracking — the SMU's peak package power limit (roughly 1.35× TDP by default). |
| **TDC** | Thermal Design Current — sustained current limit. |
| **EDC** | Electrical Design Current — peak/transient current limit. |
| **STAPM** | Slow package power tracking used for sustained skin-temperature limits (especially mobile). |
| **PBO** | Precision Boost Overdrive — AMD's automatic OC/limit relaxation feature. |
| **Eco Mode** | An AOD preset that programs PPT/TDC/EDC from a per-CPU-group table. Not a separate power engine. |
| **AOD** | AMD OverDrive — the firmware menu/ACPI/SMM subsystem that exposes PBO, Eco Mode and voltages. |
| **CBS** | AMD "Custom BIOS Settings" — the AGESA setup pages (cTHD, PPT/TDC/EDC, memory, NBIO …). |
| **MP1 mailbox** | The SMU message registers, e.g. message `0x3B10528`, arguments `0x3B10998…`, response `0x3B10564`. |
| **SmuServices protocol** | DXE protocol `669ED5B1-49A3-4C59-9D2D-0432AD6CDB61` through which drivers request SMU services. |
| **ryzenadj** | Userspace utility that sets SMU power limits on Zen systems. |
| **P-state** | A CPU frequency/voltage operating point, described by MSRs `0xC0010064+i`; `0xC0010061` holds the (read-only) P-state limits. |

## CPU names used in this repo

| Marketing name | Code name | Family/model | Notes |
| --- | --- | --- | --- |
| Bristol Ridge A-series (A8-9600) | BR | family 15h, model 70h | Gen-1 M715q bundled CPU; rescue CPU; no SMU PPT mailbox |
| Raven Ridge (2200GE/2400GE) | RV | family 17h, model 11h | Gen-2 M715q bundled APU; the stock image's native target |
| Picasso (4000G) | CZ/RN | family 17h | Same ComboAM4v1 family |
| Matisse (Ryzen 3600) | MTS | family 17h, model 71h | Zen 2, no iGPU → headless only |
| Cezanne (5600G) | CZN | family 19h, model 50h | Zen 3 APU, ComboAM4v2 |
| Zeppelin | ZP | family 17h | Zen 1 desktop; `ZP` in module names means this |
| Carrizo | CZ | family 15h | Old APU; `CZ` in the Lenovo image means Carrizo, *not* Cezanne |
| Stoney Ridge | SM | family 15h | Another legacy variant present in the image |
| **mule** | — | — | The sacrificial test M715q used for experiments; the working daily M715q is never modded. |

**Naming trap:** in the Lenovo image `CZ` = Carrizo and `ZP` = Zeppelin,
while in the donor `Czn` = Cezanne and `Mts` = Matisse. Always check the
full module name, not the two-letter suffix.
