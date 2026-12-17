# cTDP and the CBS power knobs in the Lenovo M715q image

> **Gen 1 8 MiB status (2026-12-17):** the controls below are in the Gen 2
> donor `CbsSetupDxeZP`. The current Gen 1 M715q 8 MiB DXE payload contains
> no `CbsSetupDxe` and no `cTDP`/`PPT`/`TDC`/`EDC` strings, so a 45 W cTDP
> default cannot be applied there; it would need a V9 CBS DXE transplant or
> a verified SMU path (deferred).

Findings from
`donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom`
(ThinkCentre M715q, 2400GE), cross-checked against the ASRock AB350M-HDV
10.50 donor. All offsets are into
`16 4F1C52D3-.../78 CbsSetupDxeZP/1 PE32 image section/body.bin` unless noted.

## Short answer

cTDP is a normal **AMD CBS** option that is already compiled into the Lenovo
firmware: the HII questions, the varstore, and the AGESA consumer are all
present. Unlike the SMU PPT mailbox (`0x3B10528`), there is **no message ID
to guess** - AGESA reads the CBS variable and programs the SMU itself. A
35 W cap via cTDP is therefore a configuration change, not a new SMU
interface.

## Where it lives

- Module: `78 CbsSetupDxeZP` (PE32 image section).
- HII forms package at `0x8a34` (length `0x4378`); string package at
  `0xce14` (length `0xdf6d`, `en-US`, string ids `1..0x35e`).
- IFR root: `FORM_SET @0x8a38` (title token `0x35e3`) ->
  `FORM @0xb751` (title token `0x7004`).
- Varstore: **NBIO Common Options**, id `0x5000`. The form contents
  (NBIO RAS, PCIe, SATA, XHCI, I2C, UART, fan, PPT/TDC/EDC, cTDP) identify
  the page; its title tokens do not resolve in this string package, so the
  menu label cannot be read directly from the IFR.

## The questions (parsed IFR, 2-byte headers `OpCode + Len:7/Scope:1`)

| prompt | opcode | address | question id | varstore | offset |
|---|---|---|---|---|---|
| `cTDP Control` | `ONE_OF` | `0xb879` | `0x95` | `0x5000` | `0xdb` |
| `cTDP` | `NUMERIC` | `0xb8a6` | `0x96` | `0x5000` | `0xdc` |
| `PPT Control` | `ONE_OF` | `0xbcd5` | `0xaf` | `0x5000` | `0xf9` |
| `PPT Limit` | `NUMERIC` | `0xbd02` | `0xb0` | `0x5000` | `0xfa` |
| `TDC Control` | `ONE_OF` | `0xbd29` | - | `0x5000` | - |
| `TDC limit` | `NUMERIC` | `0xbd56` | - | `0x5000` | `0xff` |
| `EDC Control` | `ONE_OF` | `0xbd7d` | - | `0x5000` | - |
| `EDC limit` | `NUMERIC` | `0xbdaa` | - | `0x5000` | `0x104` |

`cTDP Control` options (compiled `ONE_OF_OPTION` records):

```
Auto   = 0   "Auto = Use the fused cTDP"
Manual = 1   "Manual = User can set customized cTDP"
```

`cTDP` is a numeric wattage field (`"cTDP [W] 0 = Invalid value."`) and is
guarded by a `SUPPRESS_IF` containing `EQ_ID_VAL(qid=0x95, value=1)` under a
`NOT` - i.e. it is only shown when `cTDP Control == Manual`.

`PPT Control`, `TDC Control`, `EDC Control` and their limit fields, plus
`FIT Control`/`FIT Limit Scalar` and `cHTC Control`/`cHTC`, are in the same
form. `Custom Pstates / Throttling` also has its own varstore.

## Visibility

The IFR scope path to `cTDP Control` is

```
FORM_SET @0x8a38
  FORM @0xb751
    ONE_OF @0xb879  cTDP Control
```

with **no `SUPPRESS_IF` or `GRAY_OUT_IF`** in the path. So the question is not
conditionally hidden; the only suppression nearby is the expected
`cTDP [W]`-unless-`Manual` rule. Whether the setup browser actually shows
the page depends on the top-level menu policy, which the mule confirms.

## AGESA side

The image also contains the AGESA consumer: ASCII debug strings
`uCTDP_Enable`, `Original TDP: %d`, `Target TDP: %d`
(`47 AmdNbioBaseCZDxe`) and `cTDP: %d`. This is the code that turns the CBS
value into SMU programming - the part we do not have to write.

## ASRock donor comparison

`122 CbsSetupDxeZP` in the AB350M-HDV 10.50 dump exposes the same
`cTDP Control` / `cTDP` strings (`Auto = Use the fused cTDP`,
`Manual = User can set customized cTDP`, `cTDP [W] 0 = Invalid value.`).
This is a standard AMD CBS feature, not an ASRock/ODM extra.

## Why this beats the Eco Mode / PPT route

- AGESA owns the programming; no SMU message ID has to be recovered.
- The value lives in an NVRAM variable, so it can be changed in setup or by
  writing the CBS variable directly.
- `drivers/smu-power-cap` stays useful only as a fallback / for limits CBS
  does not expose.

## Caveats

- cTDP is a **socket** power budget, not wall power. A 35 W cTDP plus
  platform overhead is still the number to check against the brick.
- Which `CbsSetupDxe*` variant runs depends on the CPU family and the AGESA
  transplant: `ZP` (Zen), `RV` (Raven Ridge APU), and the 3600 is Zen2;
  the A8-9600 is family 15h with a different AGESA entirely. Verify on the
  mule which module is active.
- The question offsets above are for `CbsSetupDxeZP` in the 2400GE image;
  a transplant can change them.

## Reproduction

```sh
uefiextract donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom all
f='.../78 CbsSetupDxeZP/1 PE32 image section/body.bin'
strings -e l -n 4 "$f" | grep -iE 'cTDP|PPT|TDC|EDC'
# the IFR is a 2-byte-header opcode stream: search for the prompt id
# (e.g. 0x211 = cTDP Control) preceded by ONE_OF (05) and its length.
```
