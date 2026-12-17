# 8 MiB port plan: making the Zen 3 image fit

Goal: before swapping in a 16 MiB SPI flash, determine whether a
Cezanne/Matisse-capable image can be squeezed into the mule's 8 MiB
`W25Q64FW`, and plan that attempt in detail.

This is a plan, not a result. Every byte count below comes from the two
images in this repo (the 8 MiB Gen 1 dump and the 16 MiB AB350M-HDV donor)
and is reproducible with `tools/size-budget.py`, `tools/psp-dir.py` and
`tools/fvmap.py`. Estimates are labelled as such.

## 1. Target feature set

The smallest image that is still worth booting:

- M715q Gen 1 board support: FCH, IT8738 Super I/O, SPI protection.
- Matisse (Ryzen 5 3600), headless.
- Cezanne (Ryzen 5 5600G / 5700G), iGPU optional.
- Memory training from SPD.
- The CBS setup page, so cTDP can be set without a guessed SMU message.
- USB, SATA/NVMe, serial console, external SPI recovery.

Explicitly droppable: Raven/Summit/Pinnacle/Threadripper CPU support,
network boot, RAID, TPM/Secure Boot, fingerprint and HDD security, OEM
badging, legacy CSM, the second PSP recovery directory.

## 2. Measured baseline

### 2.1 Gen 1 8 MiB image

| Metric | Value |
| --- | ---: |
| Whole flash | 8,388,608 B |
| Non-`FF` (programmed) | 4,685,223 B (55.85 %) |
| `FF` (erased) | 3,703,385 B (44.15 %) |
| Free inside UEFI FVs | 2,806,566 B (2.68 MiB) |
| Free in the PSP region | 378,064 B (0.36 MiB) |
| **Free on flash** | **3,184,630 B (3.04 MiB)** |
| Unique PEI/DXE/SMM modules | 384, 6.96 MiB total |
| … of which PEI | 785,186 B (0.75 MiB) |
| … of which DXE/SMM | 6,516,883 B (6.21 MiB) |

The PEI FV is uncompressed: 0.75 MiB of PEI modules against 0.76 MiB of
used PEI FV space. The nested DXE FV is LZMA-compressed:
2,836,343 B on flash expands to 9,420,800 B, a **3.32:1** ratio.

### 2.2 Donor 16 MiB image

| Metric | Value |
| --- | ---: |
| Whole flash | 16,777,216 B |
| Non-`FF` (programmed) | 12,721,148 B (75.82 %) |
| `FF` (erased) | 4,056,068 B (24.18 %) |
| Free inside FVs | 3,720,705 B (3.55 MiB) |
| Unique PEI/DXE/SMM modules | 515, 11.52 MiB total |
| … of which PEI | 1,684,106 B (1.61 MiB) |
| … of which DXE/SMM | 10,396,056 B (9.91 MiB) |
| Microcode files | 19, 70,272 B (68.6 KiB) |
| PSP directory 0 / 1 payload | 1,115 / 1,350 KiB |

The donor has 192 LZMA-compressed sections. Individual ratios vary
widely (median 1.17 overall, because many sections are tiny); the large
DXE volume section measures 42,035 B on flash for 94,224 B decompressed,
**2.24:1**. Plan with 2.2 and measure each build.

### 2.3 The budget model (this corrects the earlier verdict)

The earlier comparison put ~3 MiB of uncompressed AGESA modules against
~3 MiB of on-flash free space. That is pessimistic for the DXE half:
DXE modules live in a compressed volume, so their flash cost is roughly
their size divided by 2.2–3.3. The PEI half is the opposite: in the Gen 1
image it is stored uncompressed, so 1 byte saved there is 1 byte on
flash.

| Rule | Consequence |
| --- | --- |
| DXE/SMM savings ≈ nominal / 2.2–3.3 | deleting 1 MiB of DXE buys ~0.3–0.45 MiB of flash |
| PEI savings = nominal | deleting 1 MiB of PEI buys 1 MiB of flash |
| PSP payloads are signed blobs | pruning them is not a size exercise, it is a signing question |
| NVAR is raw | 128 KiB per store, 1:1 |

So the capacity question is much more favourable than the earlier
uncompressed comparison suggested. The binding constraints are the PEI
half, the PSP region, and compatibility.

## 3. Base strategy

### S1: prune the donor V9 image down to 8 MiB

Start from the Cezanne-capable AB350M-HDV image, delete unused CPU
families and features, repack the FVs to their used size, and add M715q
board support.

- Pro: the AGESA generation already matches the target CPUs.
- Con: no M715q board support; the donor is an ASRock board with a
  different SIO, FCH wiring and power design. The unclassified dense
  region below `0x940000` must be understood first.

### S2: keep the Gen 1 skeleton and insert the V9 AGESA closure

Keep the 8 MiB M715q image (PEI/DXE framework, FCH, IT8738, Lenovo glue,
NVAR, compressed DXE FV) and replace the AGESA V1 stack with the V9
modules needed for Matisse/Cezanne.

- Pro: it already fits the board, fits 8 MiB, has 3.04 MiB free, and its
  DXE FV is compressed (so inserted DXE modules cost ~⅓).
- Pro: the board-specific drivers stay.
- Con: the Gen 1 PEI/DXE framework must satisfy the V9 modules'
  PPI/protocol dependencies. This is the architectural risk — and it
  materialised: transplant-log tests 12–13 (V9 replacing V1, and V9
  inserted alongside V1) do not POST, and the depex cross-reference
  (transplant-log "PEI insert header audit") shows the Gen 1 PEI
  *satisfies* the inserted modules' dependencies — 8 of 11 inserts,
  including the 299 KB `AmdMemCzPei`, are dispatchable on the Gen 1
  skeleton. The risk is not missing dependencies but **unwanted
  dispatch**: V9 code running on top of the V1 stack. The
  `8m-v1net-s2dinert` control (depex-neutralised inserts) tests this.

### Decision

**Do S2 first.** It is the only strategy whose size budget is already
positive and whose board support is already present. Use the donor as a
module source. Keep S1 as the fallback, and keep the 16 MiB chip swap as
the clean way to run a full V9 image.

## 4. Avenue catalogue

Each avenue lists its estimated flash saving, confidence, risk, and how
it is verified. "DXE" savings are nominal module bytes; the flash saving
is that divided by the measured compression ratio.

### Tier 0: measure first

| ID | Avenue | Effect | Confidence | Verify |
| --- | --- | --- | --- | --- |
| M0 | Classify the donor region `0x2bc000–0x940000` (~6.5 MiB dense content, 92 `MZ` headers, `$PSP` strings) | decides whether S1 can repack at all | high need | strings, entropy, decompression attempts, compare with PSP payloads |
| M1 | Determine which `CbsSetupDxe*` / family modules actually run for Matisse and Cezanne | prevents deleting shared code | medium | runtime log or module dependency analysis |
| M2 | Record the real on-flash delta of every build | replaces estimates | high | `fvmap.py` + free-space diff |

### Tier 1: deletions that cost no target function

| ID | Drop | Nominal | Flash est. | Confidence | Risk |
| --- | --- | ---: | ---: | --- | --- |
| D1 | Fingerprint stack (`VfsFingerPrintDevice`, `UpekFingerPrintDevice`, …) | 707 KiB (Gen 1) | 0.21 MiB | high | none for headless |
| D2 | Network boot (`Ip4`, `Ip6`, `Tcp`, `UefiPxe`, `HttpBoot`, `CrbPxe`, Realtek UEFI) | ~1.2 MiB (donor) | 0.55 MiB | high | no PXE/HTTP boot |
| D3 | TPM/TCG/crypto (`Tcg2Dxe`, `Tpm20PlatformDxe`, `CryptoSMM`, `CryptoDXE`, `TrEEPei`) | ~0.35 MiB | 0.16 MiB | high | no Secure Boot/TPM |
| D4 | RAID and CSM (`UefiRaid`, `CsmDxe`, video option ROMs) | ~0.4 MiB | 0.18 MiB | high | UEFI-only boot |
| D5 | OEM extras (`LEMHddSecurity*`, `HddSecurity`, `*Badging*`, `LenovoEDU`) | ~0.1 MiB | 0.03 MiB | high | none |
| D6 | Microcode for non-target families | 68.6 KiB total donor; keep MTS+CZN | ≤0.03 MiB | medium | none if the subset is right |
| D7 | Non-target CPU family stacks (SSP/ZP/RV/RN/Summit/Raven/Renoir) | 1.18 MiB (PEI 0.27, DXE 0.92) | 0.27 + 0.42 = 0.69 MiB | medium | shared code must be verified (M1) |
| D8 | The second PSP directory (recovery copy) | 1.35 MiB | 1.35 MiB | high | loses PSP recovery; external programmer remains |
| D9 | One of the two 128 KiB NVAR stores | 128 KiB | 128 KiB | medium | needs a single-store layout |

Measured with the actual trees: dropping 29 non-essential Gen 1 modules
(fingerprint, network, TPM, CSM, RAID) removes 1.43 MiB nominal
(PEI 0.08, DXE 1.35), about 0.4 MiB on flash. Big nominal numbers in a
compressed volume are not big flash numbers.

### Tier 2: structural

| ID | Avenue | Saving | Confidence | Risk |
| --- | --- | --- | --- | --- |
| S1 | Repack FVs to used size instead of fixed 4.9/2 MiB (donor has 3.55 MiB internal free) | up to 3.55 MiB | high | medium: FV addresses change |
| S2 | Menu pruning: `Setup`, `AMITSE`, `HiiDatabase`, unused `CbsSetupDxe*`, `AodSetupDxe` | 0.3–0.6 MiB flash | medium | loses setup pages; keep CBS/cTDP |
| S3 | Drop the iGPU/GOP path when headless-only | small (GOP ~24 KiB PEI + VBIOS) | medium | no 5000G iGPU output |
| S4 | Deduplicate identical modules stored in more than one FV | unknown, 0–0.3 MiB | medium | must keep per-phase copies |
| S5 | Strip UI/version pad sections and align modules to 4 KiB only where required | 0.05–0.15 MiB | medium | tooling must preserve checksums |
| S6 | Reclaim the PEI `Startup AP data padding file` (780,400 B, of which 776,480 B is free) | up to 0.74 MiB | low | high: AP startup data may be reserved |
| S7 | Prune PSP payloads (unused family firmware) | up to 0.3 MiB | low | very high: signed/verified blobs |

### Tier 3: last resort

| ID | Avenue | Saving | Cost |
| --- | --- | --- | --- |
| L1 | Support one CPU family only (Matisse **or** Cezanne) | ~0.3–0.5 MiB | halves the project's value |
| L2 | Remove SMM (`FchSmmInit` 283 KiB, `UsbRtSmm` 187 KiB, `NvramSmm`, `SmiFlash`, …) | ~1.5 MiB nominal, ~0.5 MiB flash | loses SPI locking and runtime services; likely unbootable |
| L3 | Remove `Setup` entirely, ship fixed CMOS defaults | ~0.5 MiB nominal | no cTDP page, no user configuration |
| L4 | Drop all network/USB/TPM and boot from SATA only | ~0.5 MiB | minimal BDS |

### On `-Os` and compiler flags

`-Os` does not apply to the AGESA blobs: they are prebuilt PE32 binaries
shipped by AMD/Lenovo, and this repo contains no AGESA source to rebuild.
The applicable equivalents are selection (drop modules), compression
(keep the DXE FV compressed), and section stripping (S5). If the project
ever moves to coreboot or an open AGESA source tree, `-Os`, LTO and
section GC become real levers; that is a different project.

## 5. Budget roll-up

### S2, conservative

| Line | MiB |
| --- | ---: |
| Free today (UEFI + PSP) | 3.04 |
| + D1–D5 deletions (flash effect) | 0.49 |
| + remove AGESA V1 (PEI 0.38 + DXE 0.09) | 0.47 |
| **Available for V9** | **4.00** |
| − V9 PEI closure (broad subset) | 0.90 |
| − V9 DXE closure ((2.13 − 0.38) / 2.2) | 0.84 |
| **Margin** | **2.26** |

Even if the real closure is twice the estimate (~3.5 MiB), the image
still fits. If it is three times, reclaim S6 or L3.

### S2, aggressive

Adds S2 menus (0.45), S6 AP pad (0.74) and D7 family stacks (0.69):
margin ≈ 4.1 MiB. This is more than enough, which is why size should not
be the reason the 8 MiB attempt fails.

### S1, repack

| Line | MiB |
| --- | ---: |
| Donor main FV used | 4.78 |
| Donor PEI FV used | 0.84 |
| NVAR (one store) | 0.13 |
| One PSP directory | 1.12 |
| Microcode | 0.07 |
| **Total** | **6.94** |
| Slack in 8 MiB | **1.06** |

This fits only if the unclassified region (M0) is not required. With the
second PSP directory it is 8.29 MiB and does not fit.

## 6. Execution phases and gates

Every phase ends with a build, a static check, and where possible a mule
boot. Do not start a phase until the previous gate passes.

| Phase | Work | Gate (evidence) |
| --- | --- | --- |
| 0 | M0–M2: classify the donor region, determine the active family modules, record baselines | written table of every region and module set |
| 1 | Pure-deletion Gen 1 image (D1–D5 only), stock AGESA | image built: `roms/m715q-8m-v1.rom`. Boot gate (supported 35 W CPU, external reflash) not yet met |
| 2 | V9 PEI closure assembled statically (no boot) | image built: `roms/m715q-8m-v2.rom`. PEI FV fits (898,504 B pad/free region), no duplicate module GUIDs, DXE unchanged from v1 |
| 3 | V9 PEI swap, DXE still V1 | POST or a documented halt with serial/beep evidence |
| 4 | V9 DXE swap | reaches BDS |
| 5 | 3600 headless, then Cezanne | OS boot, power cap settable |
| 6 | Only if 5 fails on 8 MiB | 16 MiB chip swap (`firmware-map-gen1.md` §Fitting a 16 MiB SPI flash) |

Phase 1 is the cheapest useful experiment: it proves the build, flash,
and recovery loop and gives a measured baseline for every later delta.

## 7. Risks and stop conditions

| Risk | Mitigation |
| --- | --- |
| Brick the only 8 MiB mule | External 1.8 V programmer, stock dump verified six times, never flash the daily unit |
| No POST diagnosis | Piezo speaker, serial header, NIC LED, USB enumeration |
| V9 modules need PPIs the Gen 1 framework lacks | Phase 3 isolates PEI; keep V1 DXE until PEI proves out |
| PSP rejects a modified layout | Do not modify PSP payloads; keep the directory intact |
| Estimate optimism | Every phase measures the real image, not the model |

Stop and reassess if: the unclassified donor region turns out to be
required for S1, the PEI FV cannot hold the V9 PEI closure even after
S6, or the PSP rejects the image at Phase 3.

## Appendix: reproduce the numbers

```sh
python3 tools/size-budget.py dumps/m715q-10m2-mule/10m2-mule-1.bin.dump
python3 tools/size-budget.py donors/asrock-ab350m-hdv-10.50/AB35HDV10.50.dump
python3 tools/size-budget.py donors/asrock-ab350m-hdv-10.50/AB35HDV10.50.dump \
  --drop 'SSP|ZP|RV|RN|Summit|Raven|Renoir'
python3 tools/psp-dir.py dumps/m715q-10m2-mule/10m2-mule-1.bin
python3 tools/psp-dir.py donors/asrock-ab350m-hdv-10.50/AB35HDV10.50
python3 tools/fvmap.py donors/asrock-ab350m-hdv-10.50/AB35HDV10.50
```

The donor tree is regenerated with
`uefiextract donors/asrock-ab350m-hdv-10.50/AB35HDV10.50 all`.
