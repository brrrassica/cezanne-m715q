# Memory training in the M715q firmware

How the UEFI image brings up DRAM: SPD decode, DIMM detection, frequency and
`VDDIO` selection, address mapping, PHY/PMU training, S3 save/restore, and
the APOB handoff. Plus how to compare that between two M715q images.

This describes **the firmware's algorithm and configuration**. The actual
trained timings are produced at boot and written to the APOB; they are not
constants in the ROM.

Source for the module table: the Gen-2 reference dump
`donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom` (M1XKT41A, Type 10VH).
Offsets are from `info.txt`; DXE offsets are relative to the nested LZMA DXE
volume, PEI offsets to the PEI FV at `0xD00000`.

## The pipeline, as named in the image

The core is `AmdMemCzPei` (`6E67A6B5-84EF-4F26-902F-E508D8F3F1AF`). Its
strings read like a phase list, in order:

| Phase | Evidence strings |
| --- | --- |
| SPD read | `AgesaReadSpd Entry`, `PlatformDimmSpdRead Exit`, `SPD Socket %d Channel %d Dimm %d`, `SPD Checksum Failed` |
| DIMM detection | `DimmPresence Detection`, `DDR4 Detected`, `SODIMM Module found.`, `Ecc Capable`, `Ranks : %d`, `Quad Rank Detected`, `Dimms Found.` |
| Frequency limits | `Determine Max Frequency based on highest tCKmin from SPD.`, `Platform MemoryBusFrequencyLimit`, `Limiting MemClkFreq to DdrMaxRate`, `Lowest supported MemClkFreq for all channels` |
| VDDIO selection | `Determine VDDIO`, `Searching for VDDIO that can maximize frequency:`, `Node%d: 1.5V -> %dMHz, 1.35V -> %dMHz, 1.25V -> %dMHz`, `VDDIO leveraged to %s`, `Maximize Performance` / `Maximize Battery Life` |
| Timing programming | `Program SPD Timings`, `CAS Latency = %d`, `TCK = %d pS @ %dMHz`, `Trfc4 %05d`, `Program Platform Specific Values` |
| Address map / interleave | `Configure DCTs and Set Addr Map`, `Map Chip selects`, `Bank Interleave`, `Node %d Dct %d exclude CS %d`; `AmdMemFeatPei` has `Undo CS Interleave`, `CS %d Base Addr` |
| PHY / ODT / CAD bus | `Init Phy Mode`, `Program DDR Phy`, `Predriver Init`, `CAD Data Bus Config`, `Rttnom: %x Rttwr: %x RttPark: %x DQStr: %x DQSStr %x ODTStr: %x`, `DQS Routing Type: %s` |
| PMU training | `Allocate the PMU SRAM Message Block buffer`, `Loading PMU Data Image %d to DMEM`, `Loading PMU Code Image %d to IMEM`, `PMU firmware revision %x is loaded successfully!`, `Begin PMU Based DRAM Init and Training`, `Wait for PMU Complete on all channels`, `PMU Training Failure. CSTestFail[CS7:CS0] = %x` |
| Training modes | `PMU 1D Training`, `PMU 1D and 2D read Training`, `PMU 1D and 2D Training`, `PMU Train auto`, `Start MaxRdLat training`, `First Passing MRL: %03x`, `Final MaxRdLat: %03x` |
| Retrain / Vref | `Attempting PMU retraining...`, `Update MRS 6 Buffer with trained VrefDQ`, `MxMr6(M%d) = %x` |
| Post-training | `Mission Mode Config`, `Additional DRAM PHY Power Savings`, `HT Mem Map`, `Mem Typing`, `UMA Allocation`, `OnDIMM Thermal`, `S3 Save`, `De-allocate PMU SRAM Message Block buffer` |
| S3 restore | `Start Mem Restore`, `Mem Restore Succeeds!` / `Mem Restore Fails!`, `Save memory S3 data in heap`, `MemRestoreCtl: %d` |

The PMU is the on-die microcontroller that runs the training microcode. The
image embeds four PMU code images, labelled `!!!PMU0Carrizo`,
`!!!PMU1Carrizo`, `!!!PMU2Carrizo`, `!!!PMU3Carrizo`. "Carrizo" here is the
code family name, not evidence that a Carrizo CPU is installed - see the
naming note in [`glossary.md`](glossary.md).

## Gen-2 memory module inventory

| Module | File GUID | Tree offset | Layer | Role |
| --- | --- | --- | --- | --- |
| `MemDetect` | `15CF24A9-F9AB-46D0-8DCF-83664C632FD8` | `0xF8C0` | PEI | early DRAM presence |
| `CpuSetAgesaPcd` | `4DF75915-6C88-4EF4-995D-834D866DBD20` | `0xDE08` | PEI | injects AGESA PCD values |
| `AmdMemAm4Pei` | `9FF8B817-D14C-4A43-9314-123DA3960AD6` | `0x51C10` | PEI | `ApobInfoPtr %x Supported %x ApobAddr %x ApobSize %x` (APOB consumer) |
| `AmdMemChanXLatZpPei` | `F19071B5-B2F6-4A9C-B2E2-FBF56DA5B229` | `0x53208` | PEI | channel address translation |
| `AmdMemCzPei` | `6E67A6B5-84EF-4F26-902F-E508D8F3F1AF` | `0x53580` | PEI | **core DRAM init and PMU training** |
| `AmdMemFeatPei` | `520C3847-71A0-40E7-A895-8C8997C33455` | `0x9C5B0` | PEI | feature install: interleave, ECC, ODT (`ODTSEn`) |
| `AmdMemoryHobInfoPeim` | `5EAD1D32-C38A-4508-8DCF-0B9918957A4C` | `0x9DF58` | PEI | memory HOB |
| `AmdMemoryHobInfoPeim` | `46233426-744E-4763-958D-44B1200B320A` | `0x9EFF8` | PEI | memory HOB (second instance) |
| `AmdMemRestorePei` | `4B6E1294-08D2-4131-83E4-14BE9FCD42C1` | `0xA0098` | PEI | S3 memory context restore |
| `AmdMemSmbiosV2RvPei` | `F6663081-02D1-4F52-B57C-FDAD224941D4` | `0xA0658` | PEI | SMBIOS memory types (Raven) |
| `AmdMemSmbiosV2ZpPei` | `A490D6C3-A8DF-4235-B756-3A2ECF32BC24` | `0xA2930` | PEI | SMBIOS memory types (Zeppelin) |
| `AmiAgesaPei` | `586032E3-1386-4ECC-B547-EB285E21066D` | `0x1182F0` | PEI | AMI AGESA glue, `SpdBypassData`, `SpdBypassSerial` |
| `AmdMemAm4Dxe` | `9FF8B917-D14C-4A43-9314-123DA3960AD6` | `0xF3C20` | DXE | DRAM DXE path |
| `AmdMemRestoreDxe` | `95DE95F8-A215-48C3-814A-40F07B925D24` | `0xF3F98` | DXE | restore after S3 |
| `AmdMemS3CzDxe` | `E41BE5F9-EC41-454E-B125-A50EE117CA02` | `0xF4EF8` | DXE | `VDDIO = 1.%dV`, VDDIO restore on resume |
| `AmdMemSmbiosDxe` | `B02F63AF-96D2-4040-A15B-CBB8ADF81933` | `0x10F8D0` | DXE | SMBIOS memory device |
| `AmdMemSmbiosV2RvDxe` | `EA7BF2CC-F154-4CC4-A725-6382C701FBFE` | `0x110F48` | DXE | SMBIOS v2 (Raven) |
| `AmiAgesaDxe` | `1DFB7BFA-BF8E-4D11-9766-2FB0D0442310` | `0x1B7A90` | DXE | AMI AGESA glue |
| `LEMPhyPresenceSet` | `868A660F-47F8-4088-A4C0-C55FF8DB0C96` | `0x33B678` | DXE | PHY presence policy |

There are both `MemCz` (Raven/Carrizo-derived) and `MemAm4` (AM4/Matisse)
modules in the same image. Which one actually trains the DRAM depends on the
installed CPU family; the presence of both is not evidence of two memory
controllers.

## Platform tuning knobs

`AmdMemCzPei` is table-driven. Its platform-override strings show the values
a board can supply:

- Address timing, ODC control, slew rate, max memory speed per channel.
- ODT pattern (`RODTCSHigh/Low`, `WODTCSHigh/Low`), `Rttnom`/`Rttwr`/`RttPark`,
  drive strengths.
- `MR0[CL]`, `MR0[WR]`, `MR10[OperatingSpeed]`, `2D Training` enable.
- `Slow Access Mode`, `LRDIMM IBT`.

The setup side is `CbsSetupDxeRV` (`3E7788CA-...`) / `CbsSetupDxeZP`
(`A5E369C8-...`) and `AmdPbsSetupDxe` (`BBB77CB9-...`), which expose memory
timing, `CLDO_VDDP`, and `VDDIO`/`VTT` trims. See
[`power-delivery.md`](power-delivery.md) for the rail-control side.

## What this proves and does not prove

It proves which training algorithm and which rails the image knows about,
and it lets you detect when two images carry a different memory-init code
path or a different platform-override set.

It does **not** prove the trained result. Timings, margins and the final
frequency are computed at boot and handed off through the APOB. To compare
those you need to boot each board and read the APOB or `dmidecode`.

## Comparing with the older mule UEFI

Prerequisite: the mule's UEFI image. It is not in this repo and not on this
machine, so the comparison is pending until the Gen-1 dump is available.

```sh
python3 tools/sio-mem-compare.py <gen2-dump> <mule-dump> --domain mem
```

The script reports, per memory module (`=`/`~`/`!`/`+`/`-`), the differing
evidence strings; `!` means the strings match but the body bytes differ.

How to read it:

- A **different module set** (`MemCz` vs `MemAm4`, `SmuV9` vs `SmuV10` in the
  power doc) usually reflects the **bundled CPU family**, not a different
  board. The mule shipped with Bristol Ridge, the reference with Raven
  Ridge.
- A **different PMU code image set** is expected across CPU families: the
  PMU microcode is part of AGESA for that family.
- If both sides run the same CPU family, differences in the platform-override
  strings or in `AmdMemCzPei` body are meaningful board/BIOS differences.
- `!` on a module with identical strings means the same interface with
  changed constants - the most interesting case for a BIOS-version diff.

## Related

- [`power-delivery.md`](power-delivery.md) - `VDDIO`/`VDDP`/`VTT` rail
  control and the VRM modules.
- [`superio.md`](superio.md) - the Super I/O side.
- [`tools.md`](tools.md) - `sio-mem-compare.py`.
- [`firmware-map.md`](firmware-map.md) - full image layout.
- [`../tools/mem-bandwidth.md`](../tools/mem-bandwidth.md) - the STREAM
  benchmark and the DDR4-2666 reporting artifact.
