# Stock BIOS dump — M715q (Type 10VH, MT 10VHS08Q00), Ryzen 5 PRO 2400GE

Read 2026-12-12 via CH341A + SOIC clip from the soldered U42/XU3 chip
(MX25U12873F, 16 MiB, 1.8 V), machine fully unplugged. flashrom v1.8.0,
programmer `ch341a_spi`.

| file | sha256 | role |
| --- | --- | --- |
| `m1xkt41a-stock.rom` | `bb82a3f3…933fd9b` | **canonical dump — use this one** |
| `m1xkt41a-stock-verify.rom` | `78323885…343ad40df` | 2nd read; corroborates everything below 0xe92aeb; its top ~1.4 MB is a read artifact (see below) — **do not flash from it** |
| `IMAGEM1X.rom` | `633ab495…d52122ae2` | official Lenovo M1XKT41A image, extracted from `m1xjt41usa.zip` (USB package) and `m1xjy41usa.exe` — both packages byte-identical |
| `SHA256SUMS` | — | includes Lenovo package hashes (`m1xjt41usa.zip`, `m1xjy41usa.exe`) |

## Verification story

- Two independent chip reads agree **byte-for-byte below 0xe92aeb**; all
  disagreement is confined to the top ~1.4 MB.
- Official Lenovo 41A capsule (downloaded over HTTPS from
  `download.lenovo.com/pccbbs/thinkcentre_bios/`, zip CRC verified,
  exe vs zip cross-checked) matches the canonical dump **89.99%, with all
  static content identical**. No published webpage checksum exists anymore
  for the 41A-era files (Lenovo's API only carries 63A/62A), so the
  content-level match is the integrity proof.

### Dump vs Lenovo capsule — the 10 differing regions, all explained

| region | content | why it differs |
| --- | --- | --- |
| 0x20043 (2 B) | flag/counter | runtime-written |
| 0x3708f–0x3b08c, 0x3d08c–0x5aedc, 0x5cedc–0x740ff, 0x76c80–0x77000 | `NVAR` records + authenticated-var store (FVs #0/#1, 2×128 KiB at 0x37000–0x77000) | AMI NVRAM variable area — machine-accumulated UEFI variables; factory image ships it empty |
| 0x258000–0x26158c | `APOB` | AGESA PSP Output Block — rewritten by PSP at every boot (memory training) |
| 0x5e8008 (5.3 KB) | counter-like | boot counter area |
| 0xe92aeb–0x1000000 (~1.45 MB) | dense high-entropy data where capsule is empty FF | PSP non-volatile data (fTPM-era encrypted NV) — per-machine, written at runtime, never shipped by Lenovo |

Main DXE FV (0x607000–0xd00000, 7.3 MB) and the nested FV at 0x617f88 are
**byte-identical to the official image — not a single differing byte**.

### The verify-read artifact

`m1xkt41a-stock-verify.rom`'s top ~1.4 MB reads as pure FF (matching the
factory capsule by coincidence): the clip contact died mid-read and the
floating MISO line clocked in FFs, which flashrom cannot detect. The
canonical dump's top region contains dense coherent high-entropy data —
bus noise produces stuck patterns, never 1.45 MB of entropy, so the
canonical read is the genuine one. Lesson recorded for the mule dump:
confirm dual-read equality across the FULL image, and re-probe before
trusting any read.

## Notes for reuse

- Base image for Matisse/Cezanne modding: `m1xkt41a-stock.rom`.
- Per-machine regions (NVRAM vars, PSP NV, APOB) will be rebuilt by the
  mule's own PSP after its first boot — no need to transplant them.
- `AmdSpiRomProtectPei` GUID found raw at 0xe23018 (PEI FV is
  uncompressed); the DXE/SMM siblings sit inside LZMA sections and only
  surface after decompression — see `tools/rom-check.py` and
  `tools/fvmap.py`.
