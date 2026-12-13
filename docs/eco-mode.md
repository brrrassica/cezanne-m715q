# AMD "Eco Mode" - how it is actually implemented

Research from the ASRock AB350M-HDV 10.50 image
(`donors/asrock-ab350m-hdv-10.50/AB35HDV10.50`). All offsets below are into
`.../AodSetupDxe/2 PE32 image section/body.bin` or the AOD ACPI SSDT unless
noted.

## Short answer

Eco Mode is **not** a separate power-management engine. It is a preset in
AMD's **AOD** ("AMD OverDrive") firmware that programs the three SMU socket
limits - **PPT** (package power), **TDC** (sustained/thermal current) and
**EDC** (peak/electrical current) - from a per-CPU-power-group table. The
manual "PBO Limits" fields, cTDP and Eco Mode all end up writing the same
knobs; Eco Mode is just a one-click shortcut with pre-baked values.

## 1. The menu and where the value is stored

The Setup screen is built by `AodSetupDxe` (three copies, one per AGESA
family). The HII formset is

- Formset GUID `E39AC631-48ED-445E-9042-55B34F405843`
- Form `AOD_PBO`
- Varstore (IFR opcode `0x24` at `0x10765`):
  GUID `C05DD1C0-5EEF-ED61-4191-516014C4CC63`, name **`AOD_SETUP`**,
  size `0x3FC`.

The question is `PcdVfrOneof_AodEcoMode`. Its compiled options (IFR
one-of-option records, string id -> value) are:

```
0x12ee3  'Eco-Mode (65W)'   value=2
0x12f1c  'Eco-Mode (45W)'   value=1
```

(0 = default/off.) The neighbouring `PBO Limits` oneof encodes
`Disable=0, Motherboard=1, Manual=2`, which is the same class of control.

## 2. What the preset actually sets

The help text for `AodEcoMode` is literal:

> `ECO Mode:65W Matisse is Group B: TDC=60A/EDC=90A/PPT=87.8W;`
> `45W Matisse is Group H: TDC=45A/EDC=65A/PPT=60.8W`

| preset | CPU group | PPT | TDC | EDC |
|--------|-----------|-----|-----|-----|
| 65 W   | B         | 87.8 W | 60 A | 90 A |
| 45 W   | H         | 60.8 W | 45 A | 65 A |

Important: PPT is the power limit, TDC/EDC are current limits. The SMU
enforces all three, so the power the socket can actually draw is roughly
`min(PPT, TDC*V, EDC*V)` - that is why "setting TDC and EDC" also bounds
PPT. Also note that the *65 W Eco* preset is an **87.8 W PPT** preset: Eco
Mode is not TDP, and PPT is normally ~1.35x TDP.

## 3. Runtime path: ACPI -> SMI

The donor has an AOD ACPI SSDT (FFS `8E1C914F-82F6-4AD6-BAE2-C1A33B19B9B1`).
It defines an OperationRegion **`MBVS`** (a shared memory buffer) with
fields

```
ECOG ECOS PPTS TDCS EDCS SCAS DMIS GAMS GAMG NPSS NPSG COPS
IVDG OGFV OGFX OTDC OEDC ...
```

and small AML methods that store a value into `MBVS.<field>` and then call
`MBCBASMI(<dword>, <subfunction>)` - an APMC/PSMI SMI. For the power fields:

```
ECOS -> dword 0x0010000a, SMI cmd 0x9d
PPTS -> dword 0x0010000b, SMI cmd 0x9d
TDCS -> dword 0x0010000c, SMI cmd 0x9d
EDCS -> dword 0x0010000d, SMI cmd 0x9d
SCAS -> dword 0x0010000e, SMI cmd 0x9d
voltages (VDIO/VMTT/VMPP) -> SMI cmd 0x9e
```

So an OS utility or the boot flow writes "PPT/TDC/EDC = value" into the
shared buffer and traps into SMM, where `AodSmm*` (`AodSmmRv`, `AodSmmSsp`,
`AodSmmZp`) applies it and persists it in the `AOD_SETUP` varstore.

## 4. Boot path

- `AodPei` runs in PEI and reads the `AOD_SETUP` variable (the GUID above
  appears in `AodPei`'s TE image).
- AGESA platform code hands the limits to the SMU service modules:
  `AmdNbioSmuV9Dxe` (family 15h), `AmdNbioSmuV10Dxe` (Zen2, Matisse),
  `SmuV12Dxe`/`SmuV12DxeCZN` (Zen3/Cezanne). These write the MP1 mailbox
  `MSG 0x3B10528`, args `0x3B10998..0x3B109AC`, response `0x3B10564`
  (confirmed by disassembling the modules in the donor).
- `AodDxe` only handles core topology; `AodSmm*` handles the runtime SMI.

## 5. Relation to PBO / cTDP

- `PBO Limits`: `Disable` (0) / `Motherboard` (1) / `Manual` (2). `Manual`
  reveals PPT Limit [W], TDC Limit [A], EDC Limit [A], SOC TDC, SOC EDC.
- `Eco Mode` is the same knobs selected by a group table instead of by hand.
- `cTDP` (AMD CBS / SMU Common Options) is again the same limits.

## 6. Is it in the Lenovo M715q image?

No. `strings` on `m1xkt41a-stock.rom` finds no `Eco-Mode`, `AOD_SETUP`,
`AodSetupDxe` or PPT/TDC/EDC menu text. This is an ASRock/AMD AOD feature,
not part of the Lenovo OEM firmware.

## 7. Reproduction

```sh
uefiextract donors/asrock-ab350m-hdv-10.50/AB35HDV10.50 all
# menu text (UTF-16) and option/value records
strings -e l -n 6 .../333\ AodSetupDxe/2\ PE32\ image\ section/body.bin \
  | grep -Ei 'eco|ppt|tdc|edc'
# ACPI/SMM bridge
strings -n 3 .../332\ 8E1C914F-.../0\ Raw\ section/body.bin \
  | grep -xE '[A-Z]{4}' | tr '\n' ' '
```

## 8. Relevance to the 35 W mule

The smallest Eco preset is 45 W = **60.8 W PPT** for Matisse, so Eco Mode
alone cannot protect a 65 W-brick mule. But the mechanism is exactly what
`drivers/smu-power-cap` is meant to do (set PPT/TDC/EDC through the SMU), and
the A8-9600 rescue CPU uses the family-15h `SmuV9` path. It also confirms
that a firmware-side cap is a normal, supported operation on this platform.
