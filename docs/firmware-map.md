# M715q firmware map (M1XKT41A, 16 MiB)

Source: `donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom` (verified against
Lenovo's official M1XKT41A capsule `IMAGEM1X.rom`; all static content
byte-identical). Tools: UEFIExtract NE alpha 75, pspTool 3.8.

**AGESA: `AGESA!V9 RavenPI-FP5-AM4 1.1.0.2`** (FET 0x20000) — Zen1/Zen+
family. Platform-variant PEI modules present: **RV** (Raven/Ryzen 2000 APU),
**ZP** (Zeppelin/Zen1 desktop), **CZ** (Carrizo), **SM** (Stoney), **BR**
(Bristol). **No Matisse (MTS) or Cezanne modules.**

> The 8 MiB Gen 1 image is mapped separately in
> [`firmware-map-gen1.md`](firmware-map-gen1.md). It is an AGESA V1 image,
> not a smaller version of this one.

## Top-level flash layout

| Range | Size | Content | Notes |
| --- | --- | --- | --- |
| 0x000000–0x037000 | 220 KiB | Padding (all FF) | free space before NVRAM |
| 0x037000–0x057000 | 128 KiB | FV `FA4974FC-…` #0 | AMI NVAR store #1 |
| 0x057000–0x077000 | 128 KiB | FV `FA4974FC-…` #1 | AMI NVAR store #2 |
| 0x077000–0x0A8000 | 196 KiB | Padding | up to PSP directory |
| 0x0A8000–0x167FFF | PSP secure region | PSP dir 0/1 + keys, recovery BL, SMU FW, ABLs, SEC gasket | see PSP tables |
| 0x168000–0x187FFF | $BHD BIOS directory | public key, APCB, BIOS RTM, PMU, L2 ptr | |
| 0x188000–0x267FFF | PSP dir 3 + SMU FW + ABL0–6 | secondary PSP chain | |
| 0x268000–0x2F6FFF | PSP bootloader, trusted OS, SMU FWs, AGESA resume FW, S3 NV | dir 0 payloads | |
| 0x2F7000–0x347FFF | Padding | | |
| 0x348000–0x477FFF | $PL2 (PSP dir 2) + trusted OS, SMU, trustlets, ABL0–6 | | |
| 0x478000–0x497FFF | $BL2 (BIOS dir L2) + APCB×2, APCB_COPY×2, microcode×4, PMU, MCE data | | |
| 0x498000–0x5F8BFF | $PL2 (PSP dir 4) + BL, OS, SMU, ABL0–6, driver entries | | |
| 0x5F8C00–0x5FA57F | 2 × microcode patch (0xC80 each, spaced) | not referenced by directory |
| 0x5FA580–0x607000 | Padding | |
| 0x607000–0xCFA000 | **Main DXE FV** `4F1C52D3-D824-4D2A-A2F0-EC40C23C5916` | 7.3 MB, contains nested FV `5C60F367-…` with all DXE/SMM drivers |
| 0xCFA000–0xD00000 | Padding | |
| 0xD00000–0x1000000 | **PEI FV** `61C0F511-A691-4F54-974F-B9A42172CE53` | 3 MB; PEI modules; 0xFFF000 BIOS RTM firmware; tail holds PSP/fTPM NV |

`$BHD` entry 6 declares `BIOS @ 0xD00000, size 0x300000, dest 0x9D00000,
reset image, copy image` → the PEI FV is the reset image the PSP copies
to DRAM.

## PSP directories (pspTool 3.8)

Directory 0 @ `0x0A8000` (generation None): AMD pubkey @0xA9000,
PSP recovery BL @0xAA000, BIOS pubkey @0xB0000, PSP bootloader @0x268000,
PSP trusted OS @0x284000, SMU offchip FW @0x270000/0x2A2000/0x2BE000/
0x2E9000, AGESA resume FW @0x2B6000, BIOS RTM firmware @0xFFF000,
PSP NV data @0x87000 (erased), S3 NV @0x2F6000.

Directory 1 @ `0x0B8000` (Zen 1, secondary $PL2 @0x348000): PSP BL
0.9.0.55 @0x348400, recovery BL @0xB8700, **SMU offchip FW 0.19.53.0**
@0xC5F00, OEM PSP pubkey @0xE3500, wrapped iKek, **ABL0–6 18.1.25.30**
@0xE3A00–0x12BE00, SEC gasket 12.2.0.9 @0x12BE00.

Directory 2 @ `0x348000` ($PL2): PSP BL, trusted OS 0.9.0.55
@0x355C00, SMU FW @0x397F00, OEM/SEC keys, boot-time trustlets
@0x3B5D00, SMU FW2 @0x3DB400, DEBUG_UNLOCK @0x3DDD00, TOKEN_UNLOCK
@0x3E0000 (erased), SEC gasket @0x3E1000, ABL0–6 @0x3E1D00–0x41F300.

Directory 3 @ `0x188000` (Zen 1, secondary $PL2 @0x498000): recovery BL
0.8.0.37 @0x188700, SMU FW @0x195000, SMU FW2 @0x1B5000, ABL0–6
18.1.30.20 @0x1BB000–0x1F3F00.

Directory 4 @ `0x498000` ($PL2): PSP BL, AMD pubkey @0x4A4D00,
trusted OS 0.8.0.37 @0x4A5000, SMU FW @0x4B4300, trustlets @0x4D4700,
SMU FW2 @0x4E7500, DEBUG_UNLOCK @0x4EBB00, DRIVER_ENTRIES @0x4EF000,
ABL0–6 @0x503800–0x53C700.

## BIOS directories

$BHD @ `0x168000` (L2 @0x478000): BIOS pubkey 5925 @0x168400,
**APCB** @0x169000 and @0x16D000 (instances 0/1), **APCB_COPY**
@0x171000 and @0x175000, APOB dest 0x4000000, BIOS reset image
(0xD00000), **PMU_CODE** @0x179000/0x17D100, PMU_DATA @0x17CD00/
0x181800.

$BL2 @ `0x478000`: BIOS pubkey, APCB @0x479000/0x47D000, APCB_COPY
@0x481000/0x485000, **APOB_NV_COPY** @0x258000, **MICROCODE_PATCH ×4**
@0x489000/0x489D00/0x48AA00/0x48B700, PMU_CODE/DATA, CORE_MCE_DATA
@0x495000.

## Microcode patches

| Offset | Patch level | Date |
| --- | --- | --- |
| 0x489000 | 0x8001213 | 2017-12-05 |
| 0x489D00 | 0x8001136 | 2018-01-18 |
| 0x48AA00 | 0x800100C | 2017-01-31 |
| 0x48B700 | 0x800002A | 2016-10-06 |
| 0x5F8C00 | (same family, unreferenced copy) | |
| 0x5F9900 | (same family, unreferenced copy) | |

All are Zen1/Zen+ era (patch levels `0x08xxxxxx` = family 17h, dates
2016–2018); none is a Matisse or Cezanne patch. The donor image carries
21 patches including family 19h (`0x0Axxxxxx`) series.

## Key modules

**Graphics / display** (headless question):
- PEI: `AmdNbioGfxRVPei` @0xDA4C08, `AmdCpmDisplayFeaturePeim` @0xE602E8
- DXE: `AmdNbioGfxRVDxe`, `AmdiGpuVgaControlDxe`, `AmdCpmDisplayFeatureDxe`,
  `GraphicsConsole`, `CsmVideo`
- SMM: `AmdCpmDisplayFeatureSmm`
- BDS hooks: `ConnectVgaConOut`, `AmiGopPolicyProtocolInsatll`,
  `FastbootConsoleCheck`
- Setup HII options: *Primary Video Device*, *Enable Integrate Graphics
  Controller*, *IGD Video*, *IGD - AmdGop Output Priority*, *Remote Display
  Feature*

**Flash / update / security**: `FlashDriver`, `FlashDriverSmm`,
`SmiFlash`, `SmiFlashDxe`, `SmiFlash`, `ReFlash`, `ReFlashSmm`,
`SecFlashUpdDXE`, `SecSMIFlash`, `EcSecureFlashPei`, `EcSecureFlashSmm`,
`CapsuleRuntimeDxe`, `CapsuleSmi`, `CapsulePei`, `CapsuleX64`,
`AmiCapsuleUpdateOnEsp`, `SecureBootDXE`.

**SPI protection**: `AmdSpiRomProtectDxe` (`C178E415-6E49-469A-B73D-F6C5EB4101EB`),
`AmdSpiRomProtectPei` (`9D5FD24C-53DF-44AC-A336-B4879CDB29D9`, @0xE23018).
The SMM variant `F2A29BBB-…` is **not present** in this image.

**Lenovo**: `LenovoEDU`, `LenovoSpecialSwSmi`, `LenovoAssetIDBloc6/7`.

**Platform variants** in PEI: RV (Raven), ZP (Zeppelin), CZ (Carrizo),
SM (Stoney), BR (Bristol) for CCX, NBIO, FCH, memory, PCIe, SMU, and
CBS setup (`CbsBasePeiRV`, `CbsBasePeiZP`).

## NVAR regions

FV #0/#1 (0x37000–0x77000) are AMI NVAR variable stores: Setup,
SecureBoot db/dbx/KEK/PK, boot order, DMI arrays, TPM state, memory
training info (`APOB_NV_COPY` @0x258000). These are per-machine and are
the regions that differ from the factory capsule.
