# M715q porting plan: excision and insertion points

Target: Lenovo M715q (B350-class, 16 MiB, PSP Zen1 generation, AGESA
`RavenPI-FP5-AM4 1.1.0.2`) adapted to Matisse (Ryzen 3600, headless) and
Cezanne (5600G) using donor firmware. All offsets refer to
`m1xkt41a-stock.rom`; see `docs/firmware-map.md` for the full map.

## 1. Excision targets

| Target | GUID / location | Evidence | Purpose | Risk |
| --- | --- | --- | --- | --- |
| `AmdSpiRomProtectDxe` | `C178E415-6E49-469A-B73D-F6C5EB4101EB`, main DXE FV | named in report/guids.csv | unlocks SPI writes from OS (SPI_Cntrl0) | low; ASRock X300 precedent |
| `AmdSpiRomProtectPei` | `9D5FD24C-53DF-44AC-A336-B4879CDB29D9` @0xE23018 | raw GUID in PEI FV | same, earlier phase | low |
| `AmdSpiRomProtect` (SMM) | `F2A29BBB-…` | **not present** in this image | n/a | none |
| Secure-flash chain | `SecFlashUpdDXE`, `EcSecureFlashPei/Smm`, `SecSMIFlash`, `SmiFlash(Dxe)`, `ReFlash(Smm)`, `FlashDriver(Smm)`, `CapsuleRuntimeDxe`, `CapsuleSmi`, `CapsulePei`, `CapsuleX64`, `AmiCapsuleUpdateOnEsp` | module inventory; see §1b | would reject unsigned capsule updates | medium: not needed while flashing externally; disable checks, do not remove SPI driver |
| Lenovo modules | `LenovoEDU`, `LenovoSpecialSwSmi`, `LenovoAssetIDBloc6/7` | module inventory + `LEM*` NVARs | vendor hooks, possibly update/EDU gating | low–medium |

### 1b. Where the signature verification actually is

- `SecFlashUpdDXE` (GUID `AD3D267D-50E1-4B94-95D3-1025EF5B8391`) contains
  **no crypto code**: no SHA-256/SHA-1/SM3 constants, no PKCS#1 digest
  info, no RSA exponent fingerprint. Strings are only `AmiFlashUpd` and
  `CapsuleUpdateData`. It stages the capsule and delegates.
- Its FFS dependency section is a single PUSH expression on
  `13A3F0F6-264A-3EF0-F2E0-DEC512342F34` (UEFI dependency parser output),
  a protocol present in most DXE modules (AMI common infrastructure, not
  a crypto protocol).
- `SecurityStubDxe` is the UEFI image-authentication consumer: it
  references `EFI_SECURITY_ARCH_PROTOCOL` (`A46423E3-4617-49F1-B9FF-D1BFA9115839`)
  and `EFI_SECURITY2_ARCH_PROTOCOL` (`94AB2F58-1438-4EF1-9152-18941A3A0E68`).
- Crypto fingerprints were found in `CryptoSMM` (SHA-256 K constants and
  RSA exponent 0x10001) and `ReFlash` (RSA exponent 0x10001). So the
  cryptographic verification involved in the secure-flash path lives in
  the SMM chain, not in `SecFlashUpdDXE`.
- Lenovo's own signing of BIOS update packages is also enforced
  Windows-side: the official package ships `wflash2.exe` and Lenovo's
  `LeCrud64.sys` update driver.
- Practical consequence: external clip programming bypasses all of this.
  For in-OS updates after the first modded image, the excision set is
  `SmiFlash` / `SecSMIFlash` / `ReFlash(Smm)` / `CapsuleSmi` / the
  `CryptoSMM` verification call sites, not `AmdSpiRomProtect` alone.

## 2. Insertion targets for the new AGESA packages

The donor (`AB35HDV10.50`, Zen 3 PSP generation, Cezanne-capable) carries
a newer AGESA with Matisse and Cezanne support. Layering, least to most
risky:

**Layer A — BIOS region only (do first):**
1. **APCB / APCB_COPY** in the BIOS L2 directory ($BL2 @0x478000):
   @0x479000, 0x47D000, 0x481000, 0x485000. Memory configuration
   (DRAM timings, topology). Must match the donor AGESA version.
2. **Microcode patches**: 4 slots in $BL2 (@0x489000–0x48B700) plus the 2
   unreferenced copies @0x5F8C00/0x5F9900. Insert Matisse
   (0x800820B/…) and Cezanne (0xA00F00/…) patches; drop unused Zen1 ones
   only if space is tight.
3. **AGESA PEI modules** in the PEI FV (0xD00000–0x1000000): replace the
   RV-specific set (`AmdCcxZenRvPei`, `AmdNbioBaseRVPei`, `AmdNbioPcieRVPei`,
   `AmdNbioGfxRVPei`, `AmdFabricRvPei`, `AmdSocAm4RvPei`, `CbsBasePeiRV`,
   `AmdCpmOemRvInitPeim`, `SbSocRavenPei`, `AmdMemSmbiosV2RvPei`, …) with
   the donor's equivalents (donor carries RV, ZP, RN, SSP, CZN, MTS
   variants). Keep Lenovo's FCH/SIO/fan modules (`FchTaishan*`,
   `IT8738PeiInit`, `OemUsbPortMapPei`, `OemPei`). Note: in this image
   `CZ` = Carrizo and `ZP` = Zeppelin; the donor's `Czn` = Cezanne and
   `Mts` = Matisse.
4. **AGESA DXE modules** in the main DXE FV: `AmdCcxZenRvDxe`,
   `AmdNbioBaseRVDxe`, `AmdNbioGfxRVDxe`, `AmdFabricRvDxe`,
   `AmdMemS3CzDxe`, `AmdMemSmbiosV2RvDxe`, `GnbRavenRouting`, … → donor
   ZP variants. `GnbBristolRouting`/`GnbSummitRouting` are for other
   SoCs and can stay.
5. **PMU_CODE / PMU_DATA** ($BHD and $BL2) and **CORE_MCE_DATA**
   @0x495000 from donor.
6. **Setup HII defaults** (NVAR StdDefaults/MfgDefaults): set primary
   video to *PEG*/*Auto*, disable *Integrate Graphics Controller*, and
   raise any CPU-support cap.

Status: layers A1–A4 are built as `roms/m715q-agesa-transplant-v3.rom`
(AGESA volumes) and A1/A2 as `v4`–`v6` ($BL2 microcode, optional APCB);
see `docs/transplant-log.md`. Nothing is boot-tested.

**Layer B — PSP directory blobs (test only on the mule):**
7. **SMU offchip firmware** (dirs 1/2/3/4) and **ABL0–6**: these are the
   Zen1-generation ABLs (18.1.25.30 / 18.1.30.20). The donor's Zen3-generation
   ABL/SMU are structurally different (different PSP ID, different
   directory layout).
8. **PSP trusted OS / boot time trustlets**: only if Layer B boots.

### 2b. Module correspondence (Lenovo M1XKT41A ↔ ASRock AB350M-HDV 10.50)

Regenerate with `tools/module-compare.py <lenovo-dump> <donor-dump>`.
93 AGESA modules match by name **and GUID** (same module slot → replaceable
in place). Representative rows (sizes in hex bytes):

| Module | GUID (both) | Lenovo | Donor | Action |
| --- | --- | --- | --- | --- |
| `AmdCcxZenRvPei` | `D3A6CF7C-…` | 3C4E | 3526 | replace RV→ZP/CZN content |
| `AmdNbioGfxRVPei` | `D0FF5E04-…` | 609E | 457E | headless-critical |
| `AmdNbioBaseRVPei` | `F95754C4-…` | 71DE | 5AC2 | replace |
| `AmdNbioPcieRVPei` | `2B9E5A05-…` | B7BE | B656 | replace |
| `AmdFabricRvPei` | `09DF88E2-…` | 68C2 | 4156 | replace |
| `CbsBasePeiRV` | `045E78D8-…` | 215A | 2D22 | replace |
| `CbsSetupDxeRV` | `3E7788CA-…` | 1A27E | 1E7F2 | replace |
| `AmdCpmDisplayFeaturePeim` | `DE3E049C-…` | 4BA | 57A | headless-critical |

Donor-only modules (must be **inserted**; Lenovo has nothing equivalent):

| Module | GUID | Size | Role |
| --- | --- | --- | --- |
| `AmdSocAm4CznPei` / `Dxe` | `F0F1C259-…` / `947B9E77-…` | 830A / 2626 | Cezanne SoC init |
| `AmdSocAm4MtsPei` / `Dxe` | `D952A0C4-…` / `CB9B43DD-…` | 92DA / 25E6 | Matisse SoC init |
| `AmdCcxZen3CznPei` / `Dxe` | `52978AFB-…` / `56AA1233-…` | 496A / D91E | Cezanne CCX |
| `AmdCcxZen3Pei` / `Dxe` / `Smm` | `E947CBDB-…` / `B342BEBB-…` / `61631080-…` | 4962 / DB56 / 26CE | Zen3 CCX |
| `AmdGfxInitPei` / `AmdGopDriver` | `E847BD26-…` / `F922DD8D-…` | 215E / 5EF5 | graphics init/GOP (headless relevance) |
| `AmdNbioBaseSspPei` | `A67A75D2-…` | 754E | Zen2/3 NBIO |
| `AmdPspDxeV2Zp` | `ED8FD9DC-…` | 9276 | PSP DXE |

Lenovo-only modules (candidates to **remove** to free space, except where
they are board glue):

| Module | GUID | Size | Note |
| --- | --- | --- | --- |
| `AmdSpiRomProtectDxe` / `Pei` | `C178E415-…` / `9D5FD24C-…` | 1262 / 3A6 | remove (SPI unlock) |
| `AmdMemCzPei`, `AmdMemS3CzDxe`, `AmdNbioBaseCZ*` | various | | Carrizo (CZ) leftovers |
| `AmdPspDxeV1`, `AmdPspPeiV1`, `AmdPspSmmV1`, `AmdPspP2CmboxV1` | various | | Zen1 PSP drivers |
| `AmdCcxXv*`, `AmdUnbXv*`, `AmdSsdtPpcvOverride`, `AmdiGpuVgaControlDxe` | various | | Zen1-specific/display |

## 3. Headless (no iGPU) plan

With a Ryzen 3600 there is no display engine at all and the M715q's
DP/HDMI outputs are wired to the APU socket, so headless is the only
mode. The places that would refuse to POST without an iGPU:

| Stage | Module | Offset | Why it can halt |
| --- | --- | --- | --- |
| PEI | `AmdNbioGfxRVPei` | @0xDA4C08 | runs `GfxIntegratedEnumerateAllConnectors` / `GfxIntInfoTableInitRV` unconditionally on the Raven path; a Matisse CPU has no GFX DDI to enumerate |
| PEI | `AmdCpmDisplayFeaturePeim` | @0xE602E8 | display feature init |
| DXE | `AmdNbioGfxRVDxe`, `AmdiGpuVgaControlDxe`, `AmdCpmDisplayFeatureDxe` | main FV | VBIOS/GOP publishing for the APU |
| DXE | `GraphicsConsole` + BDS `ConnectVgaConOut`, `AmiGopPolicyProtocolInsatll`, `FastbootConsoleCheck` | main FV | no GOP → no ConOut device |
| Setup | *Primary Video Device*, *Enable Integrate Graphics Controller*, *IGD Video*, *IGD - AmdGop Output Priority* | Setup HII | default may force IGD |

Plan: replace the RV graphics PEI/DXE set with the donor's ZP handling
(which on a B350 board must POST a 3600 with no iGPU), force primary
video to PEG/Auto, and enable a fallback console (serial or the
*Remote Display Feature* COM port) so a missing GOP cannot stop POST.
The M715q has an optional serial header; wire it on the mule for
evidence collection.

## 4. CPU support gating (located evidence)

- **Microcode table** ($BL2 entries 8–11 @0x489000/0x489D00/0x48AA00/0x48B700
  plus unreferenced copies @0x5F8C00/0x5F9900): 6 AMD patches, all patch
  levels `0x08xxxxxx` (family 17h, Zen1/Zen+) with dates 2016–2018. None
  for Matisse (17h/71h) or Cezanne (19h/50h).
- **Donor cross-check** (`AB35HDV10.50`, 21 patch blobs): includes
  `0x0Axxxxxx` series (`0x0a500014`, `0x0a201213`, … = family 19h) and
  newer `0x08xxxxxx` series, consistent with a Cezanne-capable package.
- **AGESA identity**: `AmdVersionPei` contains only
  `RavenPI-FP5-AM4 1.1.0.2`. PEI FV has RV/ZP/CZ/SM/BR variants, none for
  MTS/CZN.
- **Setup**: the CPU page is the Raven build (`Module Version: RavenCpu
  %s`, UTF-16 at offset 0x1C388 in the Setup PE32). CPU-related items are
  informational (*CPU Type*, *CPU Core Count*, *CPU Brand String*, *CPU
  Speed*) plus *Core Performance Boost*; **no supported-CPU list or
  downcore/blacklist control** exists. `SetupCpuFeatures` NVAR is a
  7-byte feature bitfield (`00 00 00 01 01 00 01`), not a CPU list.
- **CpuPei** (PEI FV): topology code with family 15h/17h branches; its only
  `hlt` (TE offset 0x1A84) parks APs based on the APIC BSP bit
  (`MSR 0x1B` bit 8), not a CPU blacklist.
- **Peripheral gating**: no blacklist found either. Setup exposes only
  normal controls (*Pcie Port Control*, *PCIe Speed Power Policy*,
  *NB PCIe Slot Video*, GEN1/GEN2, *Onboard PCIE LAN PXE ROM*); port
  configuration comes from APCB and the RV PCIe modules
  (`AmdNbioPcieRVPei`) plus Lenovo's `OemUsbPortMapPei`.
- **Conclusion**: there is no Lenovo CPU blacklist to excise. The gate is
  capability: AGESA package version + microcode + PSP ABL/SMU. Porting =
  inserting the donor's AGESA/microcode (Layer A) rather than removing
  checks.

## 5. Headless-POST halt points (status)

Verified by inspection:
- `AmdNbioGfxRVPei` (@0xDA4C08) runs `GfxIntegratedEnumerateAllConnectors`
  with **no CPUID gate** in its disassembly (no `cpuid` instruction; only
  display-path enumeration strings).
- BDS calls `ConnectVgaConOut` / `AmiGopPolicyProtocolInsatll` /
  `FastbootConsoleCheck`, i.e. console setup depends on a GOP.

Unproven hypothesis: a hang when the Raven GFX path finds no display
engine on a Matisse CPU. It can only be confirmed on the mule (serial
header / beep codes). Mitigation is unchanged: donor ZP graphics modules,
PEG/Auto primary video, serial fallback console.

## 6. Risks

- **PSP secure boot**: PSP directories 1–4 are verified (AMD/OEM keys,
  `verified(1BB9/2793)`). The Lenovo OEM PSP key differs from the donor's
  OEM key unless both use the same AMD-issued key. A swapped ABL/SMU that
  fails verification gives a no-boot PSP. Layer A (BIOS region) is not
  PSP-verified as a whole but the BIOS RTM firmware @0xFFF000 is.
- **AGESA/APCB coupling**: APCB must match the AGESA version; mismatched
  pairs give hangs in memory init.
- **Microcode/CPU ID table**: Matisse/Cezanne must be listed in the donor
  AGESA's CPU tables; the M715q's CpuPei/SetupCpuFeatures must not filter.
- **Flash capacity**: main DXE FV is 7.3 MB in a 16 MiB ROM; adding larger
  AGESA modules may require removing modules (e.g., unused SoC variants
  CZ/SM/BR).

## 7. Verification sequence (mule only)

1. Dump mule stock, verify against official capsule (`tools/rom-check.py`).
2. Layer A image → external clip flash → POST with a Bristol Ridge rescue
   CPU (A8-9600) first (proves image integrity), then 3600 headless.
3. Serial/beep evidence at each stage; `psptool` on the image to confirm
   directory integrity after edits.
4. Only after Layer A boots: Layer B ABL/SMU experiments.
